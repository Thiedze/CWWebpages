<?php
// Regular jobs, ZIP files, the yearly archive.
defined('IMAGES') || exit;

const ZIP_DOWNLOADS = 2;       // at the same time; every download occupies one of the few PHP processes

function state(string $name, ?string $value = null): string
{
    if ($value !== null) {
        q('INSERT INTO state VALUES (?,?) ON DUPLICATE KEY UPDATE value=VALUES(value)', [$name, $value]);
        return $value;
    }
    return (string) (val('SELECT value FROM state WHERE name=?', [$name]) ?: '');
}

/** True once per period. */
function due(string $job, int $seconds): bool
{
    if ((int) state("job_$job") > time() - $seconds) {
        return false;
    }
    state("job_$job", (string) time());
    return true;
}

/** Called by cron or after a page view. A database lock makes sure that only one process works. */
function run_jobs(): array
{
    if (!val("SELECT GET_LOCK('images_jobs', 0)")) {
        return [];
    }
    $done = [];
    try {
        set_time_limit(300);
        if (access_open() && due('sync', 900) && sync_tickets(60)) {
            $done[] = 'sync';
        }
        if (due('cleanup', 21600)) {
            q('DELETE FROM sessions WHERE expires_at<?', [now()]);
            q('DELETE FROM invites WHERE expires_at<?', [now()]);
            q('DELETE FROM attempts WHERE created_at<?', [now(-86400)]);
            q("DELETE FROM state WHERE name LIKE 'eventfrog\\_%' AND name<>?", ['eventfrog_' . date('Ymd')]);
            if (date('Y-m-d') > date('Y-m-d', strtotime(cfg('season_end') . ' +30 days'))) {
                foreach (q("SELECT id FROM photos WHERE status='rejected'")->fetchAll(PDO::FETCH_COLUMN) as $id) {
                    delete_photo($id);
                }
            }
            $done[] = 'cleanup';
        }
        if (due('zip', zip_info('gallery') ? 3600 : 300) && build_zip('gallery')) {
            $done[] = 'zip';
        }
    } finally {
        val("SELECT RELEASE_LOCK('images_jobs')");
    }
    return $done;
}

/** Without cron: do the work after the page has been sent, so nobody waits for it. */
function jobs_after_response(): void
{
    if ((int) state('job_any') > time() - 300) {
        return;
    }
    state('job_any', (string) time());
    register_shutdown_function(function () {
        if (function_exists('fastcgi_finish_request')) {
            fastcgi_finish_request();
        }
        ignore_user_abort(true);
        try {
            run_jobs();
        } catch (Throwable $x) {
            error_log('images: jobs ' . $x->getMessage());
        }
    });
}

function delete_photo(string $id): void
{
    q('DELETE FROM reports WHERE photo_id=?', [$id]);
    q('DELETE FROM photos WHERE id=?', [$id]);
    delete_files($id);
}

// ---------------------------------------------------------------- ZIP

function approved(): array
{
    return q("SELECT id, best, created_at FROM photos WHERE status='approved' ORDER BY created_at, id")->fetchAll();
}

function zip_info(string $kind): ?array
{
    $f = data_dir('zip') . "/$kind.json";
    $i = is_file($f) ? json_decode(file_get_contents($f), true) : null;
    return $i && is_file(data_dir('zip') . '/' . $i['file']) ? $i : null;
}

/** A ZIP is only handed out while every photo in it is still approved. New photos may be missing. */
function zip_valid(?array $info): bool
{
    return $info && !array_diff($info['ids'], array_column(approved(), 'id'));
}

/** Build the ZIP if something changed. "gallery" is sorted by day; "archive" also has the best photos and a list. */
function build_zip(string $kind): bool
{
    $photos = approved();
    $old = zip_info($kind);
    $print = hash('sha256', json_encode($photos));
    if ($old && $old['print'] === $print) {
        return false;
    }
    $dir = data_dir('zip');
    $file = $kind . '-' . bin2hex(random_bytes(8)) . '.zip';
    $ids = [];
    if ($photos) {
        $zip = new ZipArchive();
        if ($zip->open("$dir/$file", ZipArchive::CREATE | ZipArchive::EXCL) !== true) {
            throw new RuntimeException('ZIP cannot be created');
        }
        $csv = "file;day;best\n";
        $n = [];
        foreach ($photos as $p) {
            $day = substr($p['created_at'], 0, 10);
            $n[$day] = ($n[$day] ?? 0) + 1;
            $name = sprintf('%s/%03d-%s.jpg', $day, $n[$day], substr($p['id'], 0, 8));
            foreach ($kind === 'archive' && $p['best'] ? [$name, 'best/' . basename($name)] : [$name] as $target) {
                $zip->addFile(photo_file($p['id'], 'l'), $target);
                $zip->setCompressionName($target, ZipArchive::CM_STORE);      // JPEG does not get smaller
            }
            $csv .= "$name;$day;" . ($p['best'] ? 'yes' : 'no') . "\n";
            $ids[] = $p['id'];
        }
        if ($kind === 'archive') {
            $zip->addFromString('photos.csv', $csv);
        }
        if (!$zip->close()) {
            throw new RuntimeException('ZIP cannot be written');
        }
        file_put_contents("$dir/$kind.json.tmp", json_encode(['file' => $file, 'ids' => $ids, 'print' => $print, 'built' => now()]));
        rename("$dir/$kind.json.tmp", "$dir/$kind.json");
    } else {
        @unlink("$dir/$kind.json");
    }
    foreach (glob("$dir/$kind-*.zip") as $f) {
        if (basename($f) !== $file) {
            @unlink($f);
        }
    }
    return true;
}

function send_zip(string $kind): never
{
    if (!zip_valid($i = zip_info($kind))) {
        state('job_zip', '0');
        state('job_any', '0');
        jobs_after_response();
        stop(503, 'zip_soon');
    }
    $slot = 0;
    for ($n = 1; $n <= ZIP_DOWNLOADS && !$slot; $n++) {
        $slot = val("SELECT GET_LOCK('images_zip_$n', 0)") ? $n : 0;
    }
    if (!$slot && $kind === 'gallery') {
        header('Retry-After: 120');
        stop(503, 'zip_busy');
    }
    set_time_limit(0);
    $f = data_dir('zip') . '/' . $i['file'];
    header('Content-Type: application/zip');
    header('Content-Length: ' . filesize($f));
    header('Content-Disposition: attachment; filename="campuswoche-' . cfg('season') . ($kind === 'archive' ? '-archive' : '') . '.zip"');
    while (ob_get_level()) {
        ob_end_clean();
    }
    $h = fopen($f, 'rb');
    $sent = 0;
    while (!feof($h) && !connection_aborted()) {
        $part = fread($h, 1 << 20);
        echo $part;
        flush();
        $sent += strlen($part);
    }
    if ($kind === 'archive' && $sent === filesize($f) && !connection_aborted()) {
        state('archive_sent', $i['print']);
        audit('archive_sent');
    }
    exit;
}

// ---------------------------------------------------------------- end of the year

function year_over(): bool
{
    return !access_open() && (bool) val('SELECT (SELECT COUNT(*) FROM photos) + (SELECT COUNT(*) FROM tickets)');
}

/** The complete archive of exactly these photos has been downloaded. */
function archive_downloaded(): bool
{
    $i = zip_info('archive');
    return !approved() || ($i && $i['print'] === hash('sha256', json_encode(approved())) && state('archive_sent') === $i['print']);
}

/** Delete everything personal. The admins stay. Returns the key of an error message or null. */
function wipe(string $typed): ?string
{
    if (!year_over()) {
        return 'wipe_too_early';
    }
    if (!archive_downloaded()) {
        return 'wipe_no_archive';
    }
    if ($typed !== 'DELETE ' . cfg('season')) {
        return 'wipe_typed';
    }
    foreach (['reports', 'photos', 'people', 'tickets', 'team', 'invites', 'attempts', 'log', 'state'] as $t) {
        db()->exec("DELETE FROM $t");
    }
    q("DELETE FROM sessions WHERE role<>'admin'");
    foreach (['photos', 'zip'] as $d) {
        foreach (glob(data_dir($d) . '/*') as $f) {
            unlink($f);
        }
    }
    audit('wiped', (string) cfg('season'));
    return null;
}
