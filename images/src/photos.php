<?php
// Upload, storage and delivery of photos.
defined('IMAGES') || exit;

const REASONS = ['no_photos', 'quality', 'duplicate', 'content', 'other'];

function photo_file(string $id, string $size): string
{
    return data_dir('photos') . "/$id" . ($size === 's' ? '_s.webp' : '_l.jpg');
}

/** Decode and re-encode, so no metadata and nothing but image data survives. Returns [width, height] or null. */
function store_image(string $tmp, string $id): ?array
{
    $info = @getimagesize($tmp);
    if (!$info || !in_array($info[2], [IMAGETYPE_JPEG, IMAGETYPE_PNG, IMAGETYPE_WEBP], true) || $info[0] * $info[1] > 60_000_000) {
        return null;
    }
    ini_set('memory_limit', '512M');
    $img = @imagecreatefromstring(file_get_contents($tmp));
    if (!$img) {
        return null;
    }
    $o = $info[2] === IMAGETYPE_JPEG ? (@exif_read_data($tmp)['Orientation'] ?? 1) : 1;
    if ($deg = [3 => 180, 4 => 180, 5 => 270, 6 => 270, 7 => 90, 8 => 90][$o] ?? 0) {
        $img = imagerotate($img, $deg, 0);
    }
    if (in_array($o, [2, 4, 5, 7], true)) {
        imageflip($img, IMG_FLIP_HORIZONTAL);
    }
    $scale = function (GdImage $src, int $max): GdImage {
        $f = min(1, $max / max(imagesx($src), imagesy($src)));
        $w = max(1, (int) round(imagesx($src) * $f));
        $h = max(1, (int) round(imagesy($src) * $f));
        $dst = imagecreatetruecolor($w, $h);
        imagefill($dst, 0, 0, imagecolorallocate($dst, 255, 255, 255));
        imagecopyresampled($dst, $src, 0, 0, 0, 0, $w, $h, imagesx($src), imagesy($src));
        return $dst;
    };
    $large = $scale($img, 2560);
    unset($img);
    imageinterlace($large, true);
    if (!imagejpeg($large, photo_file($id, 'l'), 84) || !imagewebp($scale($large, 480), photo_file($id, 's'), 78)) {
        delete_files($id);
        return null;
    }
    return [imagesx($large), imagesy($large)];
}

function delete_files(string $id): void
{
    foreach (['l', 's'] as $size) {
        @unlink(photo_file($id, $size));
    }
}

function upload(string $owner, array $file): array
{
    if (($file['error'] ?? 4) !== UPLOAD_ERR_OK || !is_uploaded_file($file['tmp_name'])) {
        return ['error' => 'upload_failed'];
    }
    $hash = hash_file('sha256', $file['tmp_name']);
    if ($old = row('SELECT id, status FROM photos WHERE owner=? AND upload_hash=?', [$owner, $hash])) {
        return ['id' => $old['id'], 'status' => $old['status']];     // sent again after a lost connection
    }
    if (val('SELECT COUNT(*) FROM photos WHERE owner=? AND created_at>?', [$owner, now(-86400)]) >= cfg('uploads_per_day', 200)) {
        return ['error' => 'upload_limit'];
    }
    $id = bin2hex(random_bytes(16));
    $size = store_image($file['tmp_name'], $id);
    if (!$size) {
        return ['error' => 'upload_not_image'];
    }
    try {
        q('INSERT INTO photos (id, owner, upload_hash, width, height, created_at) VALUES (?,?,?,?,?,?)', [$id, $owner, $hash, ...$size, now()]);
    } catch (Throwable $x) {
        delete_files($id);
        throw $x;
    }
    return ['id' => $id, 'status' => 'waiting'];
}

function send_photo(string $id, string $size, bool $download = false): never
{
    $f = photo_file($id, $size);
    if (!is_file($f)) {
        stop(404);
    }
    header('Content-Type: ' . ($size === 's' ? 'image/webp' : 'image/jpeg'));
    header('Content-Length: ' . filesize($f));
    header('Cache-Control: private, max-age=604800, immutable');
    if ($download) {
        header('Content-Disposition: attachment; filename="campuswoche-' . cfg('season') . '-' . substr($id, 0, 8) . '.jpg"');
    }
    readfile($f);
    exit;
}

/** Name on the monitors: first word only. */
function clean_name(string $n): string
{
    $n = trim(preg_replace('/[^\p{L}\p{M}\'’ -]/u', '', $n) ?? '');
    return mb_substr(preg_split('/\s+/u', $n)[0] ?? '', 0, 24);
}

/**
 * Name for the monitors. It comes from the booking (or the team list) and cannot be typed in or changed.
 * Without a name in the booking the photos are shown without one; the buyer may be somebody else and is not used.
 */
function person(string $owner): array
{
    $p = row('SELECT * FROM people WHERE owner=?', [$owner]);
    if ($p && ($p['display_name'] !== '' || $p['checked_at'] > now(-600))) {
        return $p;
    }
    [$kind, $id] = explode(':', $owner, 2);
    $name = match ($kind) {
        'ticket' => ($n = first_name((int) $id)) && !$n['buyer'] ? $n['name'] : '',
        'team' => (string) val('SELECT name FROM team WHERE id=?', [$id]),
        default => $id,
    };
    q('INSERT INTO people (owner, display_name, checked_at) VALUES (?,?,?) ON DUPLICATE KEY UPDATE display_name=VALUES(display_name), checked_at=VALUES(checked_at)',
        [$owner, clean_name($name), now()]);
    return row('SELECT * FROM people WHERE owner=?', [$owner]);
}

function decide(string $id, string $action, string $reason): bool
{
    $p = row('SELECT * FROM photos WHERE id=?', [$id]);
    if (!$p) {
        return false;
    }
    if ($action === 'best') {
        q('UPDATE photos SET best=1-best WHERE id=?', [$id]);
    } else {
        $status = ['approve' => 'approved', 'reject' => 'rejected', 'undo' => 'waiting', 'hide' => 'hidden'][$action] ?? null;
        if (!$status || ($action === 'reject' && !in_array($reason, REASONS, true))) {
            return false;
        }
        if ($status === 'approved' || $status === 'rejected') {
            close_reports($id, $status === 'approved');
        }
        q('UPDATE photos SET status=?, reason=?, decided_at=? WHERE id=?', [$status, $action === 'reject' ? $reason : '', $status === 'waiting' ? null : now(), $id]);
    }
    audit($action, $id);
    return true;
}
