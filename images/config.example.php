<?php
// Copy to config.php on the server and fill in. config.php is never committed.
defined('IMAGES') || exit;

return [
    'base' => '',                       // '' for the domain itself, '/new' for the test folder
    'db' => ['dsn' => 'mysql:host=DB_HOST;dbname=DB_NAME;charset=utf8mb4', 'user' => 'DB_USER', 'password' => 'DB_PASSWORD'],
    'secret' => '',                     // 64 random characters; changing it makes all stored tickets unknown
    'setup_key' => '',                  // set to open /setup once, then empty it again
    'eventfrog' => ['token' => '', 'event' => ''],   // organiser key, read only
    'show_key' => '',                   // for the monitors: /show?key=...
    'season' => 2027,
    'season_end' => '2027-07-30',       // rejected photos are deleted 30 days later
    'access_until' => '2027-12-31',     // participants can log in up to and including this day
    'contact' => 'info@campuswoche.de',
    'privacy_url' => 'https://campuswoche.de/informationen/datenschutz/#bilder',
    'campus_ips' => [],                 // public address of the campus Wi-Fi: higher limit for wrong logins
    'uploads_per_day' => 200,           // per person
];
