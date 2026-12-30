<?php defined('IMAGES') || exit; $ready = archive_downloaded(); ?>
<h1><?= e(t('archive')) ?></h1>
<section class="card">
  <h2><?= e(t('archive_numbers')) ?></h2>
  <ul class="list">
    <?php foreach (['approved', 'waiting', 'rejected', 'hidden'] as $k): ?><li><span><?= e(t($k)) ?></span><b><?= (int) ($numbers[$k] ?? 0) ?></b></li><?php endforeach ?>
    <li><span><?= e(t('tickets')) ?></span><b><?= $tickets ?></b></li>
    <li><span><?= e(t('last_sync')) ?></span><b><?= e(state('sync_done') ? date('d.m. H:i', strtotime(state('sync_done'))) : '-') ?></b></li>
  </ul>
</section>
<section class="card">
  <h2>1. <?= e(t('archive_save')) ?></h2>
  <p><?= e(t('archive_text')) ?></p>
  <?php if (!empty($numbers['approved'])): ?>
  <form method="post"><?= csrf_field() ?><button name="action" value="build"><?= e(t('archive_build')) ?></button></form>
  <?php endif ?>
  <?php if ($zip): ?><p><a class="button" href="<?= url('/archive/zip') ?>"><?= e(t('archive_download', ['n' => count($zip['ids']), 'date' => date('d.m. H:i', strtotime($zip['built']))])) ?></a></p><?php endif ?>
  <?php if ($ready && $zip): ?><p><b><?= e(t('archive_done')) ?></b></p><?php endif ?>
</section>
<section class="card">
  <h2>2. <?= e(t('wipe')) ?></h2>
  <p><?= e(t('wipe_text')) ?></p>
  <?php if ($error): ?><p class="error" role="alert"><?= e(t($error)) ?></p><?php endif ?>
  <?php if (!year_over()): ?><p><b><?= e(t('wipe_too_early')) ?></b></p>
  <?php elseif (!$ready): ?><p><b><?= e(t('wipe_no_archive')) ?></b></p>
  <?php else: ?>
  <form method="post" autocomplete="off"><?= csrf_field() ?>
    <label for="typed"><?= e(t('wipe_type', ['word' => 'DELETE ' . cfg('season')])) ?></label><input id="typed" name="typed" required>
    <button class="no"><?= e(t('wipe')) ?></button>
  </form>
  <?php endif ?>
</section>
