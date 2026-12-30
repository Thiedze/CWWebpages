<?php defined('IMAGES') || exit; ?>
<h1><?= e(t('review')) ?></h1>
<nav class="pills"><?php foreach (['waiting', 'reports', 'approved', 'rejected', 'hidden'] as $k): if ($k === 'reports'): ?><a href="<?= url('/reports') ?>"<?= isset($groups) ? ' aria-current="page"' : '' ?>><?= e(t('reports')) ?></a><?php continue; endif ?><a href="<?= url('/review') ?>?tab=<?= $k ?>"<?= $k === ($tab ?? '') ? ' aria-current="page"' : '' ?>><?= e(t($k)) ?></a><?php endforeach ?></nav>
<?php if (!$groups): ?><p class="empty"><?= e(t('reports_empty')) ?></p><?php endif ?>
<div id="review" class="grid-host" data-failed="<?= e(t('action_failed')) ?>">
<?php foreach ($groups as $owner => $list): $f = $list[0]; $no = substr($owner, 7); ?>
<section class="card">
  <h2><?= e(t('reported_by', ['no' => $no])) ?> · <?= e($f['category'] ?: '-') ?></h2>
  <p><?= e(t('report_stats', ['open' => count($list), 'total' => $f['total'], 'kept' => $f['kept']])) ?> <button class="link" data-name="<?= e($owner) ?>"><?= e(t('show_name')) ?></button></p>
  <ul class="grid">
    <?php foreach ($list as $r): ?>
    <li data-id="<?= e($r['photo_id']) ?>">
      <div class="pic">
        <a href="<?= url("/photo/{$r['photo_id']}/l") ?>"><img src="<?= url("/photo/{$r['photo_id']}/s") ?>" alt="<?= e(t('photo')) ?>" loading="lazy"></a>
        <div class="over"><?= icon_button('no', 'remove', 'data-ask-reason', 'no'), icon_button('yes', 'keep', 'data-act="approve"', 'yes') ?></div>
      </div>
      <p><b><?= e(t('report_' . $r['reason'])) ?></b><br><?= e(t($r['status'] === 'hidden' ? 'hidden' : 'still_visible')) ?></p>
    </li>
    <?php endforeach ?>
  </ul>
  <form method="post" class="bar"><?= csrf_field() ?><input type="hidden" name="owner" value="<?= e($owner) ?>">
    <button name="action" value="restore"><?= e(t('restore_all')) ?></button>
    <button name="action" value="<?= $f['reporting_disabled'] ? 'report_on' : 'report_off' ?>"><?= e(t($f['reporting_disabled'] ? 'reporting_on' : 'reporting_off')) ?></button>
  </form>
</section>
<?php endforeach ?>
</div>
<dialog id="reasons"><h2><?= e(t('why')) ?></h2><?php foreach (REASONS as $r): ?><button data-reason="<?= $r ?>"><?= e(t("reason_$r")) ?></button><?php endforeach ?><button class="link" data-close><?= e(t('close')) ?></button></dialog>
