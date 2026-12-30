<?php
// Tickets from the Eventfrog organiser API. Only fingerprints are stored, never names or numbers.
defined('IMAGES') || exit;

const YEAR_FIELD = '/geburtsjahr|birth ?year|year of birth/i';
const NAME_FIELD = '/^vorname|first ?name/i';
const PHOTO_FIELD = '/foto|photo/i';

function eventfrog_used(): int
{
    return (int) val('SELECT value FROM state WHERE name=?', ['eventfrog_' . date('Ymd')]);
}

function eventfrog(string $path): ?array
{
    $c = cfg('eventfrog');
    if (empty($c['token'])) {
        return null;
    }
    // 2000 requests a day are allowed for the whole account. Unknown numbers may cause 900 of our 1500 (see login_ticket),
    // the rest is reserved for the regular sync, so nobody can stop it by trying numbers.
    if (eventfrog_used() >= 1500) {
        return null;
    }
    q('INSERT INTO state VALUES (?,1) ON DUPLICATE KEY UPDATE value=value+1', ['eventfrog_' . date('Ymd')]);
    $h = curl_init(($c['url'] ?? 'https://api.eventfrog.net') . '/organizer/v1/events/' . $c['event'] . $path);
    curl_setopt_array($h, [
        CURLOPT_RETURNTRANSFER => true, CURLOPT_CONNECTTIMEOUT => 4, CURLOPT_TIMEOUT => 12,
        CURLOPT_HTTPHEADER => ['Authorization: Bearer ' . $c['token'], 'Accept: application/json'],
    ]);
    $body = curl_exec($h);
    return curl_getinfo($h, CURLINFO_RESPONSE_CODE) === 200 ? json_decode($body, true) : null;
}

function field(array $ticket, string $pattern): ?string
{
    foreach ($ticket['personalizations'] ?? [] as $p) {
        foreach ($p['localizedInfos'] ?? [] as $i) {
            if (preg_match($pattern, trim($i['title'] ?? ''))) {
                return trim((string) $p['value']);
            }
        }
    }
    return null;
}

/** Fetch all tickets, at most once per $pause seconds. False when nothing was fetched; the stored list then stays valid. */
function sync_tickets(int $pause): bool
{
    q("INSERT IGNORE INTO state VALUES ('sync_started','0')");
    $claimed = q("UPDATE state SET value=? WHERE name='sync_started' AND CAST(value AS UNSIGNED)<=?", [time(), time() - $pause])->rowCount();
    if (!$claimed) {
        return false;
    }
    $names = [];
    foreach (eventfrog('/ticketcategories?perPage=100')['data'] ?? [] as $c) {
        $names[$c['id']] = $c['localizedInfos'][0]['title'] ?? $c['localizedInfo']['title'] ?? $c['title'] ?? '';
    }
    $all = [];
    for ($page = 1; $page <= 50; $page++) {
        $d = eventfrog("/tickettransactions?perPage=100&page=$page");
        if (!isset($d['data'])) {
            return false;                    // incomplete: keep the last known list
        }
        array_push($all, ...$d['data']);
        if (count($d['data']) < 100) {
            break;
        }
    }
    foreach ($all as $order) {
        foreach ($order['tickets'] as $t) {
            $number = clean_number($t['id']);
            $year = field($t, YEAR_FIELD);
            $photo = field($t, PHOTO_FIELD);
            q('INSERT INTO tickets (number_hash, year_hash, order_id, category, cancelled, no_photos) VALUES (?,?,?,?,?,?)
               ON DUPLICATE KEY UPDATE year_hash=VALUES(year_hash), order_id=VALUES(order_id), category=VALUES(category),
               cancelled=VALUES(cancelled), no_photos=VALUES(no_photos)', [
                mac($number), preg_match('/^(19|20)\d\d$/', $year ?? '') ? mac("$number|$year") : null, (string) $order['id'],
                mb_substr((string) ($names[$t['categoryId']] ?? ''), 0, 190), (int) $t['cancelled'],
                (int) ($photo !== null && preg_match('/^(nein|no|false|0)\b/i', $photo)),
            ]);
        }
    }
    q("INSERT INTO state VALUES ('sync_done',?) ON DUPLICATE KEY UPDATE value=VALUES(value)", [now()]);
    return true;
}

/** First name for a ticket, live from Eventfrog. Everything else in the answer is dropped here. */
function first_name(int $ticket_id): ?array
{
    $row = row('SELECT number_hash, order_id FROM tickets WHERE id=?', [$ticket_id]);
    $order = $row && $row['order_id'] !== '' ? eventfrog('/tickettransactions/' . rawurlencode($row['order_id'])) : null;
    foreach ($order['tickets'] ?? [] as $t) {
        if (hash_equals($row['number_hash'], mac(clean_number($t['id'])))) {
            if ($n = field($t, NAME_FIELD)) {
                return ['name' => $n, 'buyer' => false];
            }
            return ($n = trim($order['customer']['firstname'] ?? '')) !== '' ? ['name' => $n, 'buyer' => true] : null;
        }
    }
    return null;
}
