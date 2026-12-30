<?php
// Sessions, roles, login with ticket or password, protection against guessing.
defined('IMAGES') || exit;

const COOKIE = 'images';

function secure(): bool
{
    return cfg('https', true);
}

function cookie(string $name): string
{
    $v = $_COOKIE[$name] ?? '';
    return is_string($v) ? $v : '';
}

function set_cookie(string $name, string $value, int $expires): void
{
    setcookie($name, $value, ['expires' => $expires, 'path' => url('/'), 'secure' => secure(), 'httponly' => true, 'samesite' => 'Lax']);
    $_COOKIE[$name] = $value;
}

/** The logged in person: role, owner, session token hash. Null when nobody is logged in. */
function me(bool $reset = false): ?array
{
    static $me = false;
    if ($reset || $me === false) {
        $token = cookie(COOKIE);
        $me = null;
        if (preg_match('/^[0-9a-f]{64}$/', $token)) {
            $s = row('SELECT * FROM sessions WHERE token_hash=? AND expires_at>?', [hash('sha256', $token), now()]);
            if ($s && still_allowed($s)) {
                $me = $s + ['token' => $token];
            }
        }
    }
    return $me;
}

/** Blocked, cancelled or removed people are out at once, not only at the next login. */
function still_allowed(array $s): bool
{
    [$kind, $id] = explode(':', $s['owner'], 2);
    return match ($s['role']) {
        'ticket' => access_open() && (bool) val('SELECT 1 FROM tickets WHERE id=? AND cancelled=0 AND blocked=0', [$id]),
        'team' => (bool) val('SELECT 1 FROM team WHERE id=? AND expires_at>?', [$id, now()]),
        'admin' => isset(admins()[$id]),
    };
}

function access_open(): bool
{
    return date('Y-m-d') <= cfg('access_until');
}

function start_session(string $role, string $owner): void
{
    $token = bin2hex(random_bytes(32));
    $until = $role === 'ticket' ? strtotime(cfg('access_until') . ' 23:59:59') : time() + 12 * 3600;
    q('INSERT INTO sessions VALUES (?,?,?,?)', [hash('sha256', $token), $role, $owner, date('Y-m-d H:i:s', $until)]);
    set_cookie(COOKIE, $token, $until);
    me(true);
}

function end_session(): void
{
    if ($m = me()) {
        q('DELETE FROM sessions WHERE token_hash=?', [$m['token_hash']]);
    }
    set_cookie(COOKIE, '', 1);
    me(true);
}

function need(string ...$roles): array
{
    $m = me();
    if (!$m) {
        wants_json() ? stop(401) : redirect('/login');
    }
    if ($roles && !in_array($m['role'], $roles, true)) {
        stop(403);
    }
    return $m;
}

function is_team(): bool
{
    return in_array(me()['role'] ?? '', ['team', 'admin'], true);
}

function csrf(): string
{
    return hash_hmac('sha256', 'csrf', me()['token'] ?? cookie('pre'));
}

/** Before the login there is no session yet, so forms are tied to a random cookie. */
function prepare_csrf(): void
{
    if (!me() && !preg_match('/^[0-9a-f]{32}$/', cookie('pre'))) {
        set_cookie('pre', bin2hex(random_bytes(16)), 0);
    }
}

function check_csrf(): void
{
    $sent = $_SERVER['HTTP_X_CSRF'] ?? $_POST['csrf'] ?? '';
    if (!is_string($sent) || (!me() && cookie('pre') === '') || !hash_equals(csrf(), $sent)) {
        stop(400, 'form_expired');
    }
}

// ---------------------------------------------------------------- guessing

function client(): string
{
    $ip = $_SERVER['REMOTE_ADDR'] ?? '';
    if (str_contains($ip, ':')) {          // one IPv6 customer owns a whole /64
        $ip = bin2hex(substr(inet_pton($ip), 0, 8));
    }
    return $ip;
}

/**
 * Password logins get more tries and ignore the global limit, so nobody can lock the team out from elsewhere.
 * There is no sleep(): waiting requests would occupy the few PHP processes of the hosting.
 */
function too_many(bool $password = false): bool
{
    $since = now(-15 * 60);
    // Everybody on the campus Wi-Fi has the same address: every successful login from there allows more mistakes.
    $good = val('SELECT COUNT(*) FROM attempts WHERE who=? AND created_at>?', [mac('good' . client()), now(-86400)]);
    $limit = in_array($_SERVER['REMOTE_ADDR'] ?? '', cfg('campus_ips', []), true) ? 60 : min(60, ($password ? 20 : 10) + 5 * $good);
    return val('SELECT COUNT(*) FROM attempts WHERE who=? AND created_at>?', [mac(($password ? 'pw' : 'ip') . client()), $since]) >= $limit
        || !$password && val('SELECT COUNT(*) FROM attempts WHERE who=? AND created_at>?', [mac('all'), $since]) >= 300;
}

function failed(bool $password = false): void
{
    q('INSERT INTO attempts (who, created_at) VALUES (?,?)', [mac(($password ? 'pw' : 'ip') . client()), now()]);
    if (!$password) {
        q('INSERT INTO attempts (who, created_at) VALUES (?,?)', [mac('all'), now()]);
    }
    q('DELETE FROM attempts WHERE created_at<?', [now(-86400)]);
}

// ---------------------------------------------------------------- login

function clean_number(string $n): string
{
    return preg_replace('/[^A-Z0-9]/', '', strtoupper($n));
}

/** Returns null on success, otherwise the key of the message. The message never tells whether a ticket exists. */
function login_ticket(string $number, string $year): ?string
{
    if (!access_open()) {
        return 'login_closed';
    }
    if (too_many()) {
        return 'login_wait';
    }
    $number = clean_number($number);
    if (strlen($number) < 6 || strlen($number) > 40 || !preg_match('/^(19|20)\d\d$/', $year)) {
        return 'login_wrong';
    }
    $find = fn() => row('SELECT * FROM tickets WHERE number_hash=?', [mac($number)]);
    $ticket = $find();
    if (!$ticket && eventfrog_used() < 900 && sync_tickets(60)) {
        $ticket = $find();
    }
    if (!$ticket || $ticket['cancelled'] || $ticket['blocked'] || $ticket['year_hash'] === null) {
        failed();
        return 'login_wrong';
    }
    // Count first, compare then: otherwise many requests at the same moment would get more than three tries.
    q('UPDATE tickets SET wrong_years=0, locked_until=NULL WHERE id=? AND locked_until<=?', [$ticket['id'], now()]);
    $try = q('UPDATE tickets SET wrong_years=wrong_years+1 WHERE id=? AND wrong_years<3 AND locked_until IS NULL', [$ticket['id']])->rowCount();
    if (!$try || !hash_equals($ticket['year_hash'], mac("$number|$year"))) {
        failed();
        q('UPDATE tickets SET locked_until=? WHERE id=? AND wrong_years>=3 AND locked_until IS NULL', [now(3600), $ticket['id']]);
        return 'login_wrong';
    }
    q('UPDATE tickets SET wrong_years=0, locked_until=NULL WHERE id=?', [$ticket['id']]);
    q('INSERT INTO attempts (who, created_at) VALUES (?,?)', [mac('good' . client()), now()]);
    start_session('ticket', 'ticket:' . $ticket['id']);
    return null;
}

/** Admins live in a file on the server, so they work with an empty database table and without Eventfrog. */
function admins(): array
{
    $f = data_dir() . '/admins.json';
    $all = is_file($f) ? (json_decode(file_get_contents($f), true)['admins'] ?? []) : [];
    return array_map(fn($a) => is_string($a) ? ['hash' => $a] : $a, $all);      // older files had only the password
}

/** Change the admin file under a lock, so two requests cannot overwrite each other. */
function change_admins(callable $change, ?string $used = null): void
{
    $f = data_dir() . '/admins.json';
    $lock = fopen("$f.lock", 'c');
    flock($lock, LOCK_EX);
    $old = is_file($f) ? json_decode(file_get_contents($f), true) : [];
    $new = ['admins' => $change(admins()), 'used' => $used ?? $old['used'] ?? ''];
    file_put_contents("$f.tmp", json_encode($new));
    chmod("$f.tmp", 0600);
    rename("$f.tmp", $f);
    flock($lock, LOCK_UN);
}

function login_password(string $name, string $password): ?string
{
    if (too_many(true)) {
        return 'login_wait';
    }
    $hash = admins()[$name]['hash'] ?? null;
    $role = 'admin';
    $owner = "admin:$name";
    if (!$hash && ($t = row('SELECT * FROM team WHERE name=? AND expires_at>?', [$name, now()]))) {
        [$hash, $role, $owner] = [$t['password_hash'], 'team', 'team:' . $t['id']];
    }
    $ok = password_verify($password, $hash ?? '$2y$12$' . str_repeat('x', 53));
    if (!$ok || !$hash) {
        failed(true);
        return 'login_wrong_password';
    }
    if ($role === 'admin' && has_second($name)) {
        start_step($name);
        redirect('/team/code');
    }
    start_session($role, $owner);
    audit('login');
    return null;
}

// ---------------------------------------------------------------- setup

function setup_open(): bool
{
    $key = (string) cfg('setup_key');
    $f = data_dir() . '/admins.json';
    $used = is_file($f) ? (json_decode(file_get_contents($f), true)['used'] ?? '') : '';
    return strlen($key) >= 16 && !hash_equals($used, hash('sha256', $key));
}

function setup(string $key, array $people): ?string
{
    if (!setup_open() || !hash_equals((string) cfg('setup_key'), $key)) {
        return 'setup_wrong_key';
    }
    $admins = [];
    foreach ($people as [$name, $password]) {
        if ($name === '' && $password === '') {
            continue;
        }
        if (!preg_match('/^[\p{L}\p{N}._-]{2,40}$/u', $name) || mb_strlen($password) < 14) {
            return 'setup_invalid';
        }
        $admins[$name] = ['hash' => password_hash($password, PASSWORD_DEFAULT)];      // a new password also resets the second factor
    }
    if (!$admins) {
        return 'setup_invalid';
    }
    try {
        migrate();
    } catch (PDOException $x) {
        error_log('images: setup ' . $x->getMessage());
        return 'setup_tables';
    }
    change_admins(fn($old) => array_replace($old, $admins), hash('sha256', $key));
    q("DELETE FROM sessions WHERE role='admin'");
    return null;
}
