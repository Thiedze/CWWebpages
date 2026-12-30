<?php
// Only for the local test server. No real values.
defined('IMAGES') || exit;
return [
    'base' => '', 'https' => false, 'data' => '/testdata',
    'db' => ['dsn' => 'mysql:host=db;dbname=images;charset=utf8mb4', 'user' => 'root', 'password' => 'test'],
    'secret' => str_repeat('test-secret-', 6), 'setup_key' => 'test-setup-key-1234',
    'eventfrog' => ['token' => 'test', 'event' => '1', 'url' => 'http://127.0.0.1:9000'],
    'show_key' => 'test-show-key-1234', 'season' => 2027, 'season_end' => is_file('/testdata/over') ? '2020-01-01' : '2099-07-30', 'access_until' => is_file('/testdata/closed') ? '2020-01-01' : '2099-12-31',
    'contact' => 'test@example.org', 'privacy_url' => 'https://example.org/', 'campus_ips' => [], 'uploads_per_day' => 100000,   // the load test sends many
];
