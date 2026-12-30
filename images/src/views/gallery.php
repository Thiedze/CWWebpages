<?php defined('IMAGES') || exit; ?>
<h1><?= e(t('gallery')) ?></h1>
<?php if ($days && $zip): ?><p><a class="button" href="<?= url('/zip') ?>"><?= e(t('zip_all', ['n' => count($zip['ids']), 'mb' => max(1, round(filesize(data_dir('zip') . '/' . $zip['file']) / 1e6))])) ?></a></p><?php endif ?>
<?php if (!$days): ?><p class="empty"><?= e(t('gallery_empty')) ?></p><?php endif ?>
<?php foreach ($days as $date => $photos): ?>
<h2><?= e(day($date)) ?></h2>
<ul class="grid" data-viewer>
  <?php foreach ($photos as $p): ?>
  <li><a href="<?= url("/photo/{$p['id']}/l") ?>" data-id="<?= e($p['id']) ?>" data-download="<?= url("/photo/{$p['id']}/download") ?>"><img src="<?= url("/photo/{$p['id']}/s") ?>" alt="<?= e(t('photo')) ?>" width="<?= $p['width'] ?>" height="<?= $p['height'] ?>" loading="lazy" decoding="async"></a></li>
  <?php endforeach ?>
</ul>
<?php endforeach ?>
<dialog id="viewer">
  <img alt="<?= e(t('photo')) ?>">
  <div class="bar"><button data-go="-1"><?= e(t('previous')) ?></button><a class="button" download><?= e(t('download')) ?></a><?php if (!is_team()): if ($off): ?><a class="button" data-mail href="mailto:<?= e(cfg('contact')) ?>"><?= e(t('report')) ?></a><?php else: ?><button data-report><?= e(t('report')) ?></button><?php endif; endif ?><button data-go="1"><?= e(t('next')) ?></button><button data-close><?= e(t('close')) ?></button></div>
</dialog>
<?php if (!$off): ?>
<dialog id="report" data-failed="<?= e(t('action_failed')) ?>"><h2><?= e(t('report_why')) ?></h2><?php foreach (REPORT_REASONS as $r): ?><button data-reason="<?= $r ?>"><?= e(t("report_$r")) ?></button><?php endforeach ?><button class="link" data-close><?= e(t('close')) ?></button></dialog>
<?php endif ?>
<p id="toast" role="status" hidden></p>
