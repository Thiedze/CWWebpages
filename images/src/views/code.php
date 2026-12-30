<?php defined('IMAGES') || exit; ?>
<section class="card narrow center">
  <h1><?= e($title) ?><?= $name !== '' ? ': ' . e($name) : '' ?></h1>
  <p><?= e(t("code_{$kind}_text")) ?></p>
  <?= qr_svg($link) ?>
  <p><small><?= e(t('code_link')) ?></small><code><?= e($link) ?></code></p>
  <a class="button" href="<?= url('/people') ?>"><?= e(t('close')) ?></a>
</section>
