<?php
// Configuration, database, language, output helpers.
defined('IMAGES') || exit;

function cfg(string $key, mixed $default = null): mixed
{
    static $c = null;
    $c ??= require (getenv('IMAGES_CONFIG') ?: dirname(__DIR__) . '/config.php');
    return $c[$key] ?? $default;
}

function data_dir(string $sub = ''): string
{
    $dir = cfg('data') ?: dirname(__DIR__) . '/data';
    if (!is_dir($dir)) {
        mkdir($dir, 0750, true);
    }
    if (!is_file("$dir/.htaccess")) {
        file_put_contents("$dir/.htaccess", "Require all denied\n");
    }
    if ($sub !== '' && !is_dir("$dir/$sub")) {
        mkdir("$dir/$sub", 0750, true);
    }
    return $sub === '' ? $dir : "$dir/$sub";
}

function db(): PDO
{
    static $pdo = null;
    if (!$pdo) {
        $d = cfg('db');
        $pdo = new PDO($d['dsn'], $d['user'], $d['password'], [
            PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION,
            PDO::ATTR_DEFAULT_FETCH_MODE => PDO::FETCH_ASSOC,
            PDO::ATTR_EMULATE_PREPARES => false,
        ]);
        $pdo->exec("SET sql_mode='STRICT_TRANS_TABLES,NO_ENGINE_SUBSTITUTION'");
    }
    return $pdo;
}

function q(string $sql, array $args = []): PDOStatement
{
    $s = db()->prepare($sql);
    $s->execute($args);
    return $s;
}

function row(string $sql, array $args = []): ?array
{
    return q($sql, $args)->fetch() ?: null;
}

function val(string $sql, array $args = []): mixed
{
    return q($sql, $args)->fetchColumn();
}

/** All times are written by PHP, so the clock and time zone of the database do not matter. */
function now(int $offset = 0): string
{
    return date('Y-m-d H:i:s', time() + $offset);
}

/**
 * Creates or updates the tables. On the hosting the database user may only read and write data;
 * then the tables are created once in phpMyAdmin with tools/tables.sql and there is nothing to do here.
 */
function migrate(): int
{
    try {
        $done = (int) val('SELECT COALESCE(MAX(version),0) FROM schema_version');
    } catch (PDOException) {
        db()->exec('CREATE TABLE schema_version (version INT PRIMARY KEY) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4');
        $done = 0;
    }
    foreach (glob(__DIR__ . '/schema/*.sql') as $file) {
        $n = (int) basename($file, '.sql');
        if ($n <= $done) {
            continue;
        }
        foreach (array_filter(array_map('trim', explode(";\n", file_get_contents($file) . "\n"))) as $sql) {
            db()->exec(preg_match('/^CREATE TABLE/', $sql) ? "$sql ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci" : $sql);
        }
        q('INSERT INTO schema_version VALUES (?)', [$n]);
        $done = $n;
    }
    return $done;
}

function audit(string $action, string $subject = ''): void
{
    q('INSERT INTO log (created_at, owner, action, subject) VALUES (?,?,?,?)', [now(), me()['owner'] ?? '-', $action, $subject]);
}

/** Readable name of an owner for the log. */
function who(string $owner): string
{
    [$kind, $id] = explode(':', $owner . ':', 3);
    return match ($kind) {
        'admin' => $id,
        'team' => (string) (val('SELECT name FROM team WHERE id=?', [$id]) ?: "team $id"),
        default => $owner,
    };
}

function mac(string $value): string
{
    $secret = (string) cfg('secret');
    if (strlen($secret) < 32) {
        throw new RuntimeException('config: secret is missing or too short');
    }
    return hash_hmac('sha256', $value, $secret);
}

// ---------------------------------------------------------------- language

function lang(): string
{
    static $l = null;
    $l ??= in_array($x = $_GET['lang'] ?? $_COOKIE['lang'] ?? 'en', ['en', 'de'], true) ? $x : 'en';
    return $l;
}

function texts(string $lang): array
{
    static $t = [];
    return $t[$lang] ??= require __DIR__ . "/lang/$lang.php";
}

function t(string $key, array $vars = []): string
{
    $s = texts(lang())[$key] ?? texts('en')[$key] ?? $key;
    foreach ($vars as $k => $v) {
        $s = str_replace('{' . $k . '}', (string) $v, $s);
    }
    return $s;
}

function day(string $date): string
{
    $d = strtotime($date);
    return t('day_' . date('N', $d)) . ', ' . (lang() === 'de' ? date('j. ', $d) . t('month_' . date('n', $d)) : date('j ', $d) . t('month_' . date('n', $d)));
}

// ---------------------------------------------------------------- output

function e(mixed $s): string
{
    return htmlspecialchars((string) $s, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8');
}

function url(string $path = '/'): string
{
    return cfg('base', '') . $path;
}

function asset(string $name): string
{
    return url("/assets/$name?v=" . substr(md5_file(dirname(__DIR__) . "/public/assets/$name"), 0, 8));
}

function stop(int $code, string $key = ''): never
{
    http_response_code($code);
    if (wants_json()) {
        json(['error' => $key ?: "http_$code", 'message' => t($key ?: "http_$code")], $code);
    }
    view('message', ['title' => t("http_$code"), 'text' => $key ? t($key) : '']);
}

function wants_json(): bool
{
    return str_contains($_SERVER['HTTP_ACCEPT'] ?? '', 'application/json');
}

function json(array $data, int $code = 200): never
{
    http_response_code($code);
    header('Content-Type: application/json; charset=utf-8');
    echo json_encode($data, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);
    exit;
}

function redirect(string $path): never
{
    header('Location: ' . url($path), true, 303);
    exit;
}

function view(string $_view, array $_vars = []): never
{
    extract($_vars);
    ob_start();
    require __DIR__ . "/views/$_view.php";
    $body = ob_get_clean();
    if (!empty($bare)) {
        echo $body;
    } else {
        require __DIR__ . '/views/layout.php';
    }
    exit;
}

/** Icon button for the overlay on a photo; the label is read out and shown as a tooltip. */
function icon_button(string $icon, string $label, string $attributes = '', string $class = ''): string
{
    $paths = [
        'undo' => '<path d="M9 7 4 12l5 5"/><path d="M4 12h10a6 6 0 0 1 0 12h-1" transform="translate(0 -4)"/>',
        'hide' => '<path d="M3 3l18 18"/><path d="M10.6 5.1A10 10 0 0 1 22 12a13 13 0 0 1-2.6 3.6M6.5 6.5A13 13 0 0 0 2 12c2 4 5.500 7 10 7a10 10 0 0 0 5.300-1.500"/><path d="M9.900 9.900a3 3 0 0 0 4.200 4.200"/>',
        'best' => '<path d="m12 3 2.700 5.700 6.300.800-4.600 4.300 1.200 6.200L12 17l-5.600 3 1.200-6.200L3 9.500l6.300-.800z"/>',
        'yes' => '<path d="m5 13 4.500 4.500L19 7"/>',
        'no' => '<path d="M6 6l12 12M18 6 6 18"/>',
        'delete' => '<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v5M14 11v5"/>',
    ];
    return '<button class="icon' . ($class ? " $class" : '') . '" ' . $attributes . ' aria-label="' . e(t($label)) . '" title="' . e(t($label)) . '"><svg viewBox="0 0 24 24" aria-hidden="true">' . $paths[$icon] . '</svg></button>';
}

function csrf_field(): string
{
    return '<input type="hidden" name="csrf" value="' . e(csrf()) . '">';
}
