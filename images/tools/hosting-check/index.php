<?php
// Temporary: shows what the hosting offers for the images site. Delete after use. No credentials needed.
header('Content-Type: text/plain; charset=utf-8');
header('Cache-Control: no-store');
$yes = fn($b) => $b ? 'yes' : 'NO';
$rows = [
    'PHP' => PHP_VERSION,
    'pdo_mysql' => $yes(extension_loaded('pdo_mysql')),
    'curl' => $yes(extension_loaded('curl')),
    'gd' => $yes(extension_loaded('gd')),
    'gd webp' => $yes(function_exists('imagewebp')),
    'imagick' => $yes(extension_loaded('imagick')),
    'exif' => $yes(extension_loaded('exif')),
    'zip' => $yes(class_exists('ZipArchive')),
    'mbstring' => $yes(extension_loaded('mbstring')),
    'openssl' => $yes(extension_loaded('openssl')),
    'fastcgi_finish_request' => $yes(function_exists('fastcgi_finish_request')),
    'argon2id' => $yes(defined('PASSWORD_ARGON2ID')),
    'free space of the whole server GB (not your quota)' => round((@disk_free_space(__DIR__) ?: 0) / 1e9, 1),
];
foreach (['upload_max_filesize', 'post_max_size', 'max_file_uploads', 'memory_limit', 'max_execution_time', 'open_basedir', 'disable_functions', 'date.timezone'] as $k) {
    $rows[$k] = $k === 'open_basedir' ? (ini_get($k) ? 'set' : 'not set') : ini_get($k);
}
@ini_set('memory_limit', '512M');
$rows['memory_limit can be raised to 512M'] = $yes(ini_get('memory_limit') === '512M');
$f = __DIR__ . '/write-test.tmp';
$rows['PHP can write files'] = $yes(@file_put_contents($f, 'x') === 1);
@unlink($f);
if (extension_loaded('curl')) {
    $c = curl_init('https://api.eventfrog.net/organizer/v1/events');
    curl_setopt_array($c, [CURLOPT_RETURNTRANSFER => true, CURLOPT_TIMEOUT => 10]);
    curl_exec($c);
    $code = curl_getinfo($c, CURLINFO_RESPONSE_CODE);
    $rows['Eventfrog reachable (401 without a key is right)'] = $code ?: 'NO: ' . curl_error($c);
}
$rows['visitor address type'] = strpos($_SERVER['REMOTE_ADDR'] ?? '', ':') !== false ? 'IPv6' : 'IPv4';
foreach ($rows as $k => $v) {
    echo str_pad($k, 54), $v, "\n";
}
