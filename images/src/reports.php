<?php
// "Report photo": hides a photo until the team has looked at it, with limits against misuse.
defined('IMAGES') || exit;

const REPORT_REASONS = ['me', 'content', 'other'];
const HIDING_REPORTS = 3;      // more open reports of one person are only listed

function reporting_off(string $owner): bool
{
    [$kind, $id] = explode(':', $owner, 2);
    return $kind !== 'ticket' || (bool) val('SELECT reporting_disabled FROM tickets WHERE id=?', [$id]);
}

/** Returns the key of the message for the person. */
function report(string $photo, string $owner, string $reason): ?string
{
    if (reporting_off($owner)) {
        return 'report_off';
    }
    $p = row("SELECT * FROM photos WHERE id=? AND status='approved'", [$photo]);
    if (!$p || !in_array($reason, REPORT_REASONS, true)) {
        return null;
    }
    $open = val("SELECT COUNT(*) FROM reports WHERE owner=? AND result='open' AND hid=1", [$owner]);
    $hide = $open < HIDING_REPORTS && !$p['checked_after_report'];
    $new = q("INSERT IGNORE INTO reports (photo_id, owner, reason, hid, created_at) VALUES (?,?,?,?,?)", [$photo, $owner, $reason, (int) $hide, now()])->rowCount();
    if ($new && $hide) {
        q("UPDATE photos SET status='hidden', decided_at=? WHERE id=? AND status='approved'", [now(), $photo]);
    }
    return $new && $hide ? 'report_hidden' : 'report_listed';
}

/** The team has looked at the photo: every open report about it is answered. */
function close_reports(string $photo, bool $kept): void
{
    $n = q("UPDATE reports SET result=? WHERE photo_id=? AND result='open'", [$kept ? 'kept' : 'removed', $photo])->rowCount();
    if ($n && $kept) {
        q('UPDATE photos SET checked_after_report=1 WHERE id=?', [$photo]);
    }
}

function restore_all(string $owner): int
{
    $ids = q("SELECT photo_id FROM reports WHERE owner=? AND result='open'", [$owner])->fetchAll(PDO::FETCH_COLUMN);
    foreach ($ids as $id) {
        decide($id, 'approve', '');
    }
    return count($ids);
}

/** Open reports, grouped by the person who reported. */
function open_reports(): array
{
    $out = [];
    foreach (q("SELECT r.*, p.status, t.category, t.reporting_disabled FROM reports r JOIN photos p ON p.id=r.photo_id
                LEFT JOIN tickets t ON r.owner=CONCAT('ticket:', t.id) WHERE r.result='open' ORDER BY r.created_at, r.id") as $r) {
        $out[$r['owner']][] = $r;
    }
    foreach (q("SELECT owner, COUNT(*) n, SUM(result='kept') kept FROM reports GROUP BY owner") as $c) {
        if (isset($out[$c['owner']])) {
            $out[$c['owner']][0] += ['total' => $c['n'], 'kept' => $c['kept']];
        }
    }
    return $out;
}

/** What waits for the team: new photos and open reports. */
function pending(): int
{
    return (int) val("SELECT (SELECT COUNT(*) FROM photos WHERE status='waiting') + (SELECT COUNT(DISTINCT photo_id) FROM reports WHERE result='open')");
}
