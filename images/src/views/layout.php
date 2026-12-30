<?php defined('IMAGES') || exit; $me = me(); $here = strtok(substr($_SERVER['REQUEST_URI'], strlen(cfg('base', ''))), '?'); ?>
<!doctype html>
<html lang="<?= lang() ?>">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title><?= e($title) ?> · <?= e(t('site')) ?></title>
<meta name="theme-color" content="#65a800">
<link rel="stylesheet" href="<?= asset('poppins/fonts.css') ?>">
<link rel="stylesheet" href="<?= asset('app.css') ?>">
<link rel="icon" href="<?= asset('icon.png') ?>">
<script src="<?= asset('theme.js') ?>"></script>
<script src="<?= asset('app.js') ?>" defer></script>
</head>
<body data-base="<?= e(cfg('base', '')) ?>"<?= $me ? ' data-csrf="' . e(csrf()) . '"' : '' ?>>
<a class="skip" href="#main"><?= e(t('skip')) ?></a>
<header class="top">
  <a class="brand" href="<?= url('/') ?>"><img src="<?= asset('logo.png') ?>" alt="Campuswoche" width="150" height="27"></a>
  <a class="lang" href="<?= url('/lang') ?>?lang=<?= lang() === 'en' ? 'de' : 'en' ?>&amp;back=<?= e(rawurlencode($here)) ?>" lang="<?= lang() === 'en' ? 'de' : 'en' ?>"><?= e(t('switch_lang')) ?></a>
<?php if ($me): ?>
  <form method="post" action="<?= url('/logout') ?>"><?= csrf_field() ?><button class="link"><?= e(t('logout')) ?></button></form>
<?php endif ?>
</header>
<?php if ($me && $me['role'] === 'admin' && year_over() && $here !== '/archive'): ?><p class="note"><a href="<?= url('/archive') ?>"><?= e(t('year_over', ['year' => cfg('season')])) ?></a></p><?php endif ?>
<main id="main"><?= $body ?></main>
<footer><a href="<?= e(cfg('privacy_url')) ?>" hreflang="de"><?= e(t('privacy')) ?></a><?php if (!$me): ?> · <a href="<?= url('/team/login') ?>"><?= e(t('team_login')) ?></a><?php endif ?></footer>
<?php if ($me): $n = is_team() ? pending() : 0; ?>
<nav class="tabs" aria-label="<?= e(t('site')) ?>">
  <?php foreach (['/' => 'gallery', '/upload' => 'upload'] + (is_team() ? ['/review' => 'review', '/people' => 'people'] : []) as $p => $k): ?>
  <a href="<?= url($p) ?>"<?= $here === $p || ($p === '/review' && $here === '/reports') ? ' aria-current="page"' : '' ?>><?= e(t($k)) ?><?php if ($k === 'review'): ?> <b class="badge" id="waiting"<?= $n ? '' : ' hidden' ?>><?= $n ?></b><?php endif ?></a>
  <?php endforeach ?>
</nav>
<?php endif ?>
</body>
</html>
