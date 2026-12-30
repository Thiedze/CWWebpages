<?php defined('IMAGES') || exit; ?>
<!doctype html>
<html lang="<?= lang() ?>">
<head><meta charset="utf-8"><title><?= e(t('site')) ?></title>
<link rel="stylesheet" href="<?= asset('poppins/fonts.css') ?>"><link rel="stylesheet" href="<?= asset('show.css') ?>">
<script src="<?= asset('show.js') ?>" defer></script></head>
<body data-base="<?= url('') ?>" data-key="<?= e($key) ?>" data-lang="<?= lang() ?>">
<img id="a" alt=""><img id="b" alt=""><p id="name"></p><p id="empty" hidden><?= e(t('show_empty')) ?></p>
</body>
</html>
