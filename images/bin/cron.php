<?php
// For the cron job in konsoleH, every 15 minutes. Not needed if there is none: then the jobs run after page views.
PHP_SAPI === 'cli' || exit;
define('IMAGES', true);
foreach (['core', 'auth', 'eventfrog', 'photos', 'reports', 'people', 'jobs', 'twofactor'] as $f) {
    require dirname(__DIR__) . "/src/$f.php";
}
date_default_timezone_set('Europe/Berlin');
echo implode(' ', run_jobs());
