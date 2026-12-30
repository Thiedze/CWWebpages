<?php defined('IMAGES') || exit; ?>
<h1><?= e(t('review')) ?></h1>
<nav class="pills"><?php foreach (['waiting', 'reports', 'approved', 'rejected', 'hidden'] as $k): if ($k === 'reports'): ?><a href="<?= url('/reports') ?>"<?= isset($groups) ? ' aria-current="page"' : '' ?>><?= e(t('reports')) ?></a><?php continue; endif ?><a href="<?= url('/review') ?>?tab=<?= $k ?>"<?= $k === ($tab ?? '') ? ' aria-current="page"' : '' ?>><?= e(t($k)) ?></a><?php endforeach ?></nav>
<p class="empty"<?= $rows ? ' hidden' : '' ?>><?= e($tab === 'waiting' ? t('review_empty') : '-') ?></p>
<ul class="<?= $tab === 'waiting' ? 'deck' : 'grid' ?>" id="review" data-failed="<?= e(t('action_failed')) ?>">
  <?php foreach ($rows as $p): ?>
  <li data-id="<?= e($p['id']) ?>">
    <div class="pic">
      <img src="<?= url("/photo/{$p['id']}/" . ($tab === 'waiting' ? 'l' : 's')) ?>" alt="<?= e(t('photo')) ?>" loading="lazy" decoding="async">
      <div class="over">
        <?php $best = 'data-act="best" aria-pressed="' . ($p['best'] ? 'true' : 'false') . '"'; if ($tab === 'waiting'): ?>
        <button class="no" data-ask-reason><?= e(t('reject')) ?></button><button <?= $best ?>><?= e(t('best')) ?></button><button class="yes" data-act="approve"><?= e(t('approve')) ?></button>
        <?php else: echo icon_button('undo', 'undo', 'data-act="undo"'); if ($tab === 'approved') { echo icon_button('hide', 'hide', 'data-act="hide"'), icon_button('best', 'best', $best); } endif ?>
      </div>
    </div>
    <?php if (($p['display_name'] ?? '') . $p['reason'] !== ''): ?><p><?= e($p['display_name'] ?? '') ?><?= $p['reason'] ? ' · ' . e(t('reason_' . $p['reason'])) : '' ?></p><?php endif ?>
  </li>
  <?php endforeach ?>
</ul>
<button id="undo" hidden><?= e(t('undo')) ?></button>
<dialog id="reasons"><h2><?= e(t('why')) ?></h2><?php foreach (REASONS as $r): ?><button data-reason="<?= $r ?>"><?= e(t("reason_$r")) ?></button><?php endforeach ?><button class="link" data-close><?= e(t('close')) ?></button></dialog>
