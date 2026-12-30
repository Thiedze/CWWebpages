<?php
// Team members, one-time QR codes, help for ticket holders. Names come live from Eventfrog and are not stored.
defined('IMAGES') || exit;

const TEAM_PASSWORD = 12;

/** First names of all tickets, live from Eventfrog: ticket id => [name, buyer]. Null when Eventfrog cannot be reached. */
function live_names(): ?array
{
    $ids = q('SELECT number_hash, id FROM tickets')->fetchAll(PDO::FETCH_KEY_PAIR);
    $out = [];
    for ($page = 1; $page <= 50; $page++) {
        $d = eventfrog("/tickettransactions?perPage=100&page=$page");
        if (!isset($d['data'])) {
            return null;
        }
        foreach ($d['data'] as $order) {
            foreach ($order['tickets'] as $t) {
                if ($id = $ids[mac(clean_number($t['id']))] ?? null) {
                    $own = field($t, NAME_FIELD);
                    $out[$id] = [$own ?: trim($order['customer']['firstname'] ?? ''), !$own];
                }
            }
        }
        if (count($d['data']) < 100) {
            break;
        }
    }
    return $out;
}

/** Search by ticket number or by the beginning of the first name. */
function find_tickets(string $search): ?array
{
    $t = row('SELECT * FROM tickets WHERE number_hash=?', [mac(clean_number($search))]);
    if ($t) {
        $n = first_name((int) $t['id']);
        return [$t + ['first' => $n['name'] ?? '', 'buyer' => $n['buyer'] ?? false]];
    }
    if (mb_strlen($search) < 2) {
        return [];
    }
    $names = live_names();
    if ($names === null) {
        return null;
    }
    $hits = array_filter($names, fn($n) => str_starts_with(mb_strtolower($n[0]), mb_strtolower($search)));
    return array_map(fn($id) => row('SELECT * FROM tickets WHERE id=?', [$id]) + ['first' => $names[$id][0], 'buyer' => $names[$id][1]], array_slice(array_keys($hits), 0, 30));
}

function invite(string $kind, string $name, ?int $ticket): string
{
    $token = bin2hex(random_bytes(16));
    q('DELETE FROM invites WHERE expires_at<?', [now()]);
    q('INSERT INTO invites (token_hash, kind, name, ticket_id, expires_at) VALUES (?,?,?,?,?)',
        [hash('sha256', $token), $kind, $name, $ticket, now($kind === 'team' ? 1800 : 600)]);
    audit("invite_$kind", $ticket ? "ticket:$ticket" : $name);
    return $token;
}

function open_invite(string $token): ?array
{
    return row('SELECT * FROM invites WHERE token_hash=? AND used=0 AND expires_at>?', [hash('sha256', $token), now()]);
}

/** A login name nobody has yet: Lena, Lena2, Lena3 ... */
function free_name(string $name): string
{
    $name = clean_name($name) ?: 'Team';
    for ($i = 1, $n = $name; isset(admins()[$n]) || val('SELECT 1 FROM team WHERE name=?', [$n]); $n = $name . ++$i);
    return $n;
}

/** Use a one-time code. Returns null on success, otherwise the key of the message. */
function accept_invite(string $token, string $password): ?string
{
    $i = open_invite($token);
    if (!$i) {
        return 'invite_gone';
    }
    if ($i['kind'] === 'team' && mb_strlen($password) < TEAM_PASSWORD) {
        return 'password_short';
    }
    if ($i['kind'] === 'login' && (!access_open() || !val('SELECT 1 FROM tickets WHERE id=? AND cancelled=0 AND blocked=0', [$i['ticket_id']]))) {
        return 'invite_gone';
    }
    if (!q('UPDATE invites SET used=1 WHERE token_hash=? AND used=0', [$i['token_hash']])->rowCount()) {
        return 'invite_gone';              // somebody was faster
    }
    if (me()) {
        end_session();
    }
    if ($i['kind'] === 'login') {
        q('UPDATE tickets SET wrong_years=0, locked_until=NULL WHERE id=?', [$i['ticket_id']]);
        start_session('ticket', 'ticket:' . $i['ticket_id']);
        return null;
    }
    $name = free_name($i['name']);
    q('INSERT INTO team (name, ticket_id, password_hash, expires_at) VALUES (?,?,?,?)',
        [$name, $i['ticket_id'], password_hash($password, PASSWORD_DEFAULT), cfg('access_until') . ' 23:59:59']);
    start_session('team', 'team:' . db()->lastInsertId());
    audit('joined', $name);
    return null;
}

/** Changes to a ticket by the team or the admin. */
function change_ticket(int $id, string $action): bool
{
    $sql = [
        'unlock' => 'wrong_years=0, locked_until=NULL', 'report_off' => 'reporting_disabled=1', 'report_on' => 'reporting_disabled=0',
        'block' => 'blocked=1', 'unblock' => 'blocked=0',
    ][$action] ?? null;
    if (!$sql || (str_ends_with($action, 'block') && me()['role'] !== 'admin') || !val('SELECT 1 FROM tickets WHERE id=?', [$id])) {
        return false;
    }
    q("UPDATE tickets SET $sql WHERE id=?", [$id]);
    audit($action, "ticket:$id");
    return true;
}

function remove_member(int $id): void
{
    if ($name = val('SELECT name FROM team WHERE id=?', [$id])) {
        q('DELETE FROM team WHERE id=?', [$id]);
        q('DELETE FROM sessions WHERE owner=?', ["team:$id"]);
        audit('removed', $name);
    }
}

function full_url(string $path): string
{
    return (secure() ? 'https' : 'http') . '://' . preg_replace('/[^A-Za-z0-9.:-]/', '', $_SERVER['HTTP_HOST'] ?? '') . url($path);
}

/** QR code as SVG. Fixed size (version 5, error correction L), enough for 106 characters. */
function qr_svg(string $text): string
{
    if (strlen($text) > 106) {
        throw new LengthException('text too long for the QR code');
    }
    $bits = '0100' . sprintf('%08b', strlen($text));
    foreach (str_split($text) as $c) {
        $bits .= sprintf('%08b', ord($c));
    }
    $bits .= str_repeat('0', min(4, 864 - strlen($bits)));
    $bits .= str_repeat('0', (8 - strlen($bits) % 8) % 8);
    $data = array_map('bindec', str_split($bits, 8));
    for ($i = 0; count($data) < 108; $i++) {
        $data[] = $i % 2 ? 0x11 : 0xEC;
    }
    // Reed-Solomon, 26 check bytes
    $exp = $log = [];
    for ($x = 1, $i = 0; $i < 255; $i++) {
        $exp[$i] = $x;
        $log[$x] = $i;
        $x <<= 1;
        $x = $x > 255 ? $x ^ 0x11D : $x;
    }
    $mul = fn($a, $b) => $a && $b ? $exp[($log[$a] + $log[$b]) % 255] : 0;
    $gen = [1];
    for ($i = 0; $i < 26; $i++) {
        $next = array_fill(0, count($gen) + 1, 0);
        foreach ($gen as $k => $g) {
            $next[$k] ^= $g;
            $next[$k + 1] ^= $mul($g, $exp[$i]);
        }
        $gen = $next;
    }
    $rest = array_merge($data, array_fill(0, 26, 0));
    for ($i = 0; $i < 108; $i++) {
        if ($f = $rest[$i]) {
            foreach ($gen as $k => $g) {
                $rest[$i + $k] ^= $mul($g, $f);
            }
        }
    }
    $stream = '';
    foreach (array_merge($data, array_slice($rest, 108)) as $b) {
        $stream .= sprintf('%08b', $b);
    }
    // fixed patterns
    $n = 37;
    $m = array_fill(0, $n, array_fill(0, $n, null));
    foreach ([[0, 0], [0, $n - 7], [$n - 7, 0]] as [$r0, $c0]) {
        for ($r = -1; $r <= 7; $r++) {
            for ($c = -1; $c <= 7; $c++) {
                if (isset($m[$r0 + $r]) && $c0 + $c >= 0 && $c0 + $c < $n) {
                    $ring = max(abs($r - 3), abs($c - 3));
                    $m[$r0 + $r][$c0 + $c] = $ring === 3 || $ring <= 1 ? 1 : 0;
                }
            }
        }
    }
    for ($i = 8; $i < $n - 8; $i++) {
        $m[6][$i] = $m[$i][6] = 1 - $i % 2;
    }
    for ($r = -2; $r <= 2; $r++) {
        for ($c = -2; $c <= 2; $c++) {
            $m[30 + $r][30 + $c] = max(abs($r), abs($c)) === 1 ? 0 : 1;
        }
    }
    // format: level L, mask 0
    $format = '111011111000100';
    for ($i = 0; $i < 15; $i++) {
        $v = (int) $format[$i];
        [$r, $c] = [[8, 0], [8, 1], [8, 2], [8, 3], [8, 4], [8, 5], [8, 7], [8, 8], [7, 8], [5, 8], [4, 8], [3, 8], [2, 8], [1, 8], [0, 8]][$i];
        $m[$r][$c] = $v;
        [$r, $c] = $i < 7 ? [$n - 1 - $i, 8] : [8, $n - 15 + $i];
        $m[$r][$c] = $v;
    }
    $m[$n - 8][8] = 1;
    // data in zigzag, mask 0
    $k = 0;
    for ($col = $n - 1, $up = true; $col > 0; $col -= 2, $up = !$up) {
        if ($col === 6) {
            $col--;
        }
        for ($i = 0; $i < $n; $i++) {
            $r = $up ? $n - 1 - $i : $i;
            foreach ([$col, $col - 1] as $c) {
                if ($m[$r][$c] === null) {
                    $m[$r][$c] = (int) ($stream[$k++] ?? 0) ^ (($r + $c) % 2 === 0 ? 1 : 0);
                }
            }
        }
    }
    $path = '';
    foreach ($m as $r => $line) {
        foreach ($line as $c => $v) {
            $path .= $v ? 'M' . ($c + 4) . ' ' . ($r + 4) . 'h1v1h-1z' : '';
        }
    }
    return '<svg class="qr" viewBox="0 0 45 45" role="img" aria-label="QR code" shape-rendering="crispEdges"><path fill="#fff" d="M0 0h45v45H0z"/><path d="' . $path . '"/></svg>';
}
