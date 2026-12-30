<?php defined('IMAGES') || exit; ?>
<h1><?= e(t('upload')) ?></h1>
<section class="card" id="uploader" data-sending="<?= e(t('sending')) ?>" data-sent="<?= e(t('sent')) ?>" data-offline="<?= e(t('offline')) ?>" data-failed="<?= e(t('upload_failed')) ?>" data-unreadable="<?= e(t('upload_not_image')) ?>" data-video="<?= e(t('no_video')) ?>">
  <p><?= e(t('upload_rules')) ?></p>
  <label class="button big" for="files"><?= e(t('choose')) ?></label>
  <input id="files" type="file" accept="image/*" multiple class="hide">
  <progress max="1" value="0" hidden></progress>
  <p class="status" role="status"></p>
  <ul class="problems"></ul>
  <button class="again" hidden><?= e(t('retry')) ?></button>
</section>
<?php if ($person['display_name'] !== ''): ?>
<form method="post" action="<?= url('/name') ?>" class="name"><?= csrf_field() ?>
  <p><?= e($person['show_name'] ? t('shown_as', ['name' => t('photo_by', ['name' => $person['display_name']])]) : t('shown_hidden')) ?></p>
  <input type="hidden" name="hide" value="<?= $person['show_name'] ? 1 : 0 ?>">
  <button class="link"><?= e(t($person['show_name'] ? 'name_hide' : 'name_show')) ?></button>
</form>
<?php else: ?><p class="name"><?= e(t('shown_hidden')) ?></p><?php endif ?>
<h2><?= e(t('my_photos')) ?></h2>
<?php if (!$mine): ?><p class="empty"><?= e(t('my_empty')) ?></p><?php endif ?>
<ul class="grid mine">
  <?php foreach ($mine as $p): ?>
  <li class="<?= e($p['status']) ?>">
    <div class="pic">
      <img src="<?= url("/photo/{$p['id']}/s") ?>" alt="<?= e(t('photo')) ?>" width="<?= $p['width'] ?>" height="<?= $p['height'] ?>" loading="lazy" decoding="async">
      <form class="over" method="post" action="<?= url('/photo/delete') ?>" data-ask="<?= e(t('delete_ask')) ?>" data-failed="<?= e(t('action_failed')) ?>"><?= csrf_field() ?><input type="hidden" name="id" value="<?= e($p['id']) ?>"><?= icon_button('delete', 'delete') ?></form>
    </div>
    <p><b><?= e(t($p['status'])) ?></b><?= $p['reason'] ? '<br>' . e(t('reason_' . $p['reason'])) : '' ?></p>
  </li>
  <?php endforeach ?>
</ul>
