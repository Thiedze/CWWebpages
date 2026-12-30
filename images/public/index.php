<?php
// Every request that is not a file in public/ ends here.
define('IMAGES', true);
$src = dirname(__DIR__) . '/src';
foreach (['core', 'auth', 'eventfrog', 'photos', 'reports', 'people', 'jobs', 'twofactor'] as $f) {
    require "$src/$f.php";
}
date_default_timezone_set('Europe/Berlin');
ini_set('display_errors', '0');
header("Content-Security-Policy: default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self' blob:; connect-src 'self'; manifest-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'");
header('X-Robots-Tag: noindex, nofollow');
header('X-Content-Type-Options: nosniff');
header('Referrer-Policy: no-referrer');
header('Cache-Control: no-store');
if (secure()) {
    header('Strict-Transport-Security: max-age=15768000');
}

set_exception_handler(function (Throwable $x) {
    $line = date('c ') . $x::class . ' ' . $x->getMessage() . ' in ' . basename($x->getFile()) . ':' . $x->getLine() . "\n";
    $log = data_dir() . '/error.log';          // readable by FTP, there is no other access to the server
    @file_put_contents($log, $line, @filesize($log) < 200000 ? FILE_APPEND : 0);
    error_log('images: ' . $x::class . ' ' . $x->getMessage() . ' in ' . basename($x->getFile()) . ':' . $x->getLine());
    http_response_code(500);
    echo wants_json() ? '{"error":"http_500"}' : 'Something went wrong. Please try again in a minute. / Etwas ist schiefgelaufen. Bitte versuch es gleich noch einmal.';
});

$path = rawurldecode(parse_url($_SERVER['REQUEST_URI'], PHP_URL_PATH) ?: '/');
if (($base = cfg('base', '')) !== '' && str_starts_with($path, $base)) {
    $path = substr($path, strlen($base)) ?: '/';
}
$path = $path === '/' ? '/' : rtrim($path, '/');
$post = $_SERVER['REQUEST_METHOD'] === 'POST';
$in = fn(string $k): string => is_string($_POST[$k] ?? null) ? trim($_POST[$k]) : '';

// ---- monitors: key instead of a login, nothing but photo and first name
if ($path === '/show' || str_starts_with($path, '/show/')) {
    $key = (string) cfg('show_key');
    if (strlen($key) < 16 || !is_string($_GET['key'] ?? null) || !hash_equals($key, $_GET['key'])) {
        stop(403);
    }
    if ($path === '/show') {
        view('show', ['bare' => true, 'key' => $key]);
    }
    if ($path === '/show/feed') {
        $rows = q("SELECT p.id, IF(n.show_name=1, n.display_name, '') AS name FROM photos p LEFT JOIN people n ON n.owner=p.owner
                   WHERE p.status='approved' ORDER BY p.decided_at DESC, p.id")->fetchAll();
        json(['photos' => array_map(fn($r) => ['id' => $r['id'], 'name' => $r['name'] ? t('photo_by', ['name' => $r['name']]) : ''], $rows)]);
    }
    if (preg_match('#^/show/photo/([0-9a-f]{32})$#', $path, $m) && val("SELECT 1 FROM photos WHERE id=? AND status='approved'", [$m[1]])) {
        send_photo($m[1], 'l');
    }
    stop(404);
}

if ($path === '/setup') {
    if (!setup_open()) {
        stop(404);
    }
    prepare_csrf();
    $error = null;
    if ($post) {
        check_csrf();
        $error = setup($in('key'), [[$in('name1'), $_POST['password1'] ?? ''], [$in('name2'), $_POST['password2'] ?? '']]);
        if (!$error) {
            redirect('/team/login');
        }
    }
    view('setup', ['title' => 'Setup', 'error' => $error]);
}

if ($path === '/lang') {
    set_cookie('lang', lang(), time() + 86400 * 365);
    $back = is_string($_GET['back'] ?? null) && preg_match('#^/[a-z/]*$#', $_GET['back']) && !str_starts_with($_GET['back'], '//') ? $_GET['back'] : '/';
    redirect($back);
}

if ($path === '/login' || $path === '/team/login') {
    if (me()) {
        redirect(is_team() ? '/review' : '/');
    }
    prepare_csrf();
    $team = $path !== '/login';
    $error = null;
    if ($post) {
        check_csrf();
        $error = $team ? login_password($in('name'), (string) ($_POST['password'] ?? '')) : login_ticket($in('number'), $in('year'));
        if (!$error) {
            redirect($team ? '/review' : '/');
        }
        http_response_code(422);
    }
    view($team ? 'login_team' : 'login', ['title' => t('login'), 'error' => $error]);
}

if ($path === '/team/code') {
    $name = step_name();
    if (me() || $name === null) {
        redirect(me() ? '/review' : '/team/login');
    }
    prepare_csrf();
    $error = null;
    if ($post) {
        check_csrf();
        if (second_ok($name, $in('code'))) {
            set_cookie('step', '', 1);
            start_session('admin', "admin:$name");
            audit('login');
            $left = count(admins()[$name]['recovery'] ?? []);
            redirect($left < 3 ? '/two-factor' : '/review');
        }
        $error = second_blocked($name) ? 'login_wait' : 'code_wrong';
        http_response_code(422);
    }
    view('code_enter', ['title' => t('login'), 'error' => $error]);
}

// ---- one-time code: opening it changes nothing, only the button uses it up
if (preg_match('#^/join/([0-9a-f]{32})$#', $path, $m)) {
    prepare_csrf();
    $error = null;
    if ($post) {
        check_csrf();
        $error = accept_invite($m[1], (string) ($_POST['password'] ?? ''));
        if (!$error) {
            redirect(is_team() ? '/review' : '/');
        }
        http_response_code(422);
    }
    $i = open_invite($m[1]);
    $i ? view('join', ['title' => t('login'), 'invite' => $i, 'login_name' => free_name($i['name']), 'error' => $error]) : stop(404, 'invite_gone');
}

// ---- everything below needs a login
$me = need();
if ($me['role'] === 'admin' && !has_second(substr($me['owner'], 6)) && !in_array($path, ['/two-factor', '/logout'], true)) {
    wants_json() ? stop(403) : redirect('/two-factor');      // no admin work before the second factor is set up
}
jobs_after_response();
if ($post) {
    check_csrf();
}

if (preg_match('#^/photo/([0-9a-f]{32})/(s|l|download)$#', $path, $m)) {
    $p = row('SELECT owner, status FROM photos WHERE id=?', [$m[1]]);
    if (!$p || !($p['status'] === 'approved' || $p['owner'] === $me['owner'] || is_team())) {
        stop(404);
    }
    send_photo($m[1], $m[2] === 's' ? 's' : 'l', $m[2] === 'download');
}

switch ($path) {
    case '/':
        $days = [];
        foreach (q("SELECT id, width, height, created_at FROM photos WHERE status='approved' ORDER BY created_at DESC, id") as $p) {
            $days[substr($p['created_at'], 0, 10)][] = $p;
        }
        view('gallery', ['title' => t('gallery'), 'days' => $days, 'off' => reporting_off($me['owner']), 'zip' => zip_info('gallery')]);

    case '/zip':
        send_zip('gallery');

    case '/archive':
        need('admin');
        $error = null;
        if ($post) {
            if ($in('action') === 'build') {
                set_time_limit(300);
                build_zip('archive');
                redirect('/archive');
            }
            $error = wipe($in('typed'));
            $error ? http_response_code(422) : redirect('/archive');
        }
        $i = zip_info('archive');
        view('archive', ['title' => t('archive'), 'error' => $error, 'zip' => zip_valid($i) ? $i : null,
            'numbers' => q('SELECT status, COUNT(*) FROM photos GROUP BY status')->fetchAll(PDO::FETCH_KEY_PAIR),
            'tickets' => (int) val('SELECT COUNT(*) FROM tickets WHERE cancelled=0')]);

    case '/archive/zip':
        need('admin');
        send_zip('archive');

    case '/report':
        $r = $post ? report($in('id'), $me['owner'], $in('reason')) : null;
        $r ? json(['message' => t($r, ['contact' => cfg('contact')]), 'hidden' => $r === 'report_hidden'], $r === 'report_off' ? 403 : 200) : stop(404);

    case '/upload':
        if ($post) {
            person($me['owner']);
            $r = upload($me['owner'], $_FILES['photo'] ?? []);
            json($r + (isset($r['error']) ? ['message' => t($r['error'])] : []), isset($r['error']) ? 422 : 200);
        }
        $mine = q('SELECT id, status, reason, width, height FROM photos WHERE owner=? ORDER BY created_at DESC, id', [$me['owner']])->fetchAll();
        view('upload', ['title' => t('upload'), 'person' => person($me['owner']), 'mine' => $mine]);

    case '/name':
        if ($post) {                       // only the choice to hide it; the name itself is fixed
            person($me['owner']);
            q('UPDATE people SET show_name=? WHERE owner=?', [$in('hide') === '1' ? 0 : 1, $me['owner']]);
        }
        redirect('/upload');

    case '/photo/delete':
        $p = $post ? row('SELECT id FROM photos WHERE id=? AND owner=?', [$in('id'), $me['owner']]) : null;
        if (!$p) {
            stop(404);
        }
        delete_photo($p['id']);
        wants_json() ? json(['ok' => true]) : redirect('/upload');

    case '/review':
        need('team', 'admin');
        if ($post) {
            decide($in('id'), $in('action'), $in('reason')) ? json(['ok' => true, 'waiting' => pending()]) : stop(422, 'action_failed');
        }
        $tab = in_array($_GET['tab'] ?? '', ['approved', 'rejected', 'hidden'], true) ? $_GET['tab'] : 'waiting';
        $rows = q('SELECT p.id, p.status, p.reason, p.best, n.display_name FROM photos p LEFT JOIN people n ON n.owner=p.owner WHERE p.status=? ORDER BY '
            . ($tab === 'waiting' ? 'p.created_at, p.id' : 'p.decided_at DESC, p.id') . ' LIMIT 300', [$tab])->fetchAll();
        view('review', ['title' => t('review'), 'tab' => $tab, 'rows' => $rows]);

    case '/reports':
        need('team', 'admin');
        if ($post) {
            $owner = $in('owner');
            $id = preg_match('/^ticket:(\d+)$/', $owner, $x) ? (int) $x[1] : 0;
            $done = match ($in('action')) {
                'restore' => restore_all($owner) > 0,
                'report_off', 'report_on' => change_ticket($id, $in('action')),
                default => false,
            };
            $done ? redirect('/reports') : stop(422, 'action_failed');
        }
        view('reports', ['title' => t('reports'), 'groups' => open_reports()]);

    case '/name/show':
        need('team', 'admin');
        $id = $post && preg_match('/^ticket:(\d+)$/', $in('owner'), $x) ? (int) $x[1] : 0;
        $n = $id ? first_name($id) : null;
        audit('name', $in('owner'));
        json(['name' => $n ? $n['name'] . ($n['buyer'] ? ' (' . t('buyer') . ')' : '') : t('name_unknown')]);

    case '/people':
        need('team', 'admin');
        $admin = $me['role'] === 'admin';
        if ($post) {
            $id = (int) $in('id');
            $act = $in('action');
            $kind = ['login_code' => 'login', 'add' => 'team', 'add_helper' => 'team'][$act] ?? null;
            if ($kind === 'team' && !$admin) {
                stop(403);
            }
            if ($kind) {
                $ticket = $act === 'add_helper' ? null : row('SELECT * FROM tickets WHERE id=? AND cancelled=0 AND blocked=0', [$id]);
                $name = $act === 'add_helper' ? clean_name($in('name')) : clean_name(first_name($id)['name'] ?? '');
                if (($act !== 'add_helper' && !$ticket) || ($act === 'add_helper' && $name === '')) {
                    stop(422, 'action_failed');
                }
                if ($act === 'add' && val('SELECT 1 FROM team WHERE ticket_id=?', [$id])) {
                    stop(422, 'already_team');
                }
                $token = invite($kind, $name, $ticket ? $id : null);
                view('code', ['title' => t("code_$kind"), 'kind' => $kind, 'name' => $name, 'link' => full_url("/join/$token")]);
            }
            if ($act === 'remove') {
                $admin ? remove_member($id) : stop(403);
            } elseif (!change_ticket($id, $act)) {
                stop(403);
            }
            redirect('/people');
        }
        $search = is_string($_GET['q'] ?? null) ? trim($_GET['q']) : '';
        $found = $search !== '' ? find_tickets($search) : [];
        $declined = [];
        if (isset($_GET['no_photos'])) {
            $names = live_names();
            foreach (q('SELECT id, category FROM tickets WHERE no_photos=1 AND cancelled=0 ORDER BY category, id') as $t) {
                $declined[] = ($names[$t['id']][0] ?? '?') . ' · ' . $t['category'];
            }
        }
        view('people', ['title' => t('people'), 'admin' => $admin, 'search' => $search, 'found' => $found, 'declined' => isset($_GET['no_photos']) ? $declined : null,
            'team' => q('SELECT * FROM team ORDER BY name')->fetchAll(),
            'log' => $admin ? q('SELECT * FROM log ORDER BY id DESC LIMIT 100')->fetchAll() : []]);

    case '/two-factor':
        need('admin');
        $name = substr($me['owner'], 6);
        $codes = $error = null;
        if ($post && !has_second($name)) {
            $codes = enrol($name, $in('code'));
            $error = $codes ? null : 'code_wrong';
        } elseif ($post) {
            if (second_ok($name, $in('code'))) {
                if ($in('action') === 'replace') {
                    change_admins(function (array $a) use ($name) {
                        unset($a[$name]['totp'], $a[$name]['recovery'], $a[$name]['last']);
                        return $a;
                    });
                    audit('second_factor_removed', $name);
                    redirect('/two-factor');
                }
                change_admins(function (array $a) use ($name, &$codes) {
                    [$codes, $a[$name]['recovery']] = recovery_codes();
                    return $a;
                });
                audit('recovery_codes', $name);
            } else {
                $error = 'code_wrong';
            }
        }
        $error && http_response_code(422);
        $active = has_second($name);
        $secret = $active ? '' : offered_secret($name);
        view('two_factor', ['title' => t('two_factor'), 'error' => $error, 'codes' => $codes, 'active' => $active, 'secret' => $secret,
            'admin' => $name, 'left' => count(admins()[$name]['recovery'] ?? [])]);

    case '/logout':
        if ($post) {
            end_session();
        }
        redirect('/login');
}
stop(404);
