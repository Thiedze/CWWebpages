<?php defined('IMAGES') || exit;
$button = function (int $id, string $action, string $label, string $class = '') { ?><form method="post"><?= csrf_field() ?><input type="hidden" name="id" value="<?= $id ?>"><button name="action" value="<?= $action ?>"<?= $class ? " class=\"$class\"" : '' ?>><?= e(t($label)) ?></button></form><?php }; ?>
<h1><?= e(t('people')) ?></h1>
<section class="card">
  <form method="get" role="search">
    <label for="q"><?= e(t('find_person')) ?></label>
    <input id="q" name="q" type="search" value="<?= e($search) ?>" autocomplete="off" aria-describedby="qh"><small id="qh"><?= e(t('find_hint')) ?></small>
    <button><?= e(t('find')) ?></button>
  </form>
  <?php if ($found === null): ?><p class="error"><?= e(t('eventfrog_down')) ?></p><?php elseif ($search !== '' && !$found): ?><p class="empty"><?= e(t('nobody')) ?></p><?php endif ?>
  <?php foreach ($found ?? [] as $x): $id = (int) $x['id']; ?>
  <article class="person">
    <h2><?= e($x['first'] ?: t('name_unknown')) ?><?= $x['buyer'] && $x['first'] ? ' (' . e(t('buyer')) . ')' : '' ?> · <?= e($x['category'] ?: '-') ?></h2>
    <?php foreach (['cancelled', 'blocked', 'no_photos', 'reporting_disabled'] as $k): if ($x[$k]): ?><p class="error"><?= e(t("is_$k")) ?></p><?php endif; endforeach ?>
    <?php if ($x['year_hash'] === null): ?><p class="error"><?= e(t('is_without_year')) ?></p><?php endif ?>
    <div class="actions">
      <?php if (!$x['cancelled'] && !$x['blocked']) { $button($id, 'login_code', 'code_login', 'yes'); }
      if ($x['locked_until'] > now()) { $button($id, 'unlock', 'unlock'); }
      $button($id, $x['reporting_disabled'] ? 'report_on' : 'report_off', $x['reporting_disabled'] ? 'reporting_on' : 'reporting_off');
      if ($admin && !$x['cancelled']) { if (!$x['blocked']) { $button($id, 'add', 'add_team'); } $button($id, $x['blocked'] ? 'unblock' : 'block', $x['blocked'] ? 'unblock' : 'block', $x['blocked'] ? '' : 'no'); } ?>
    </div>
  </article>
  <?php endforeach ?>
</section>
<section class="card">
  <h2><?= e(t('team')) ?></h2>
  <?php if (!$team): ?><p><?= e(t('team_empty')) ?></p><?php endif ?>
  <ul class="list"><?php foreach ($team as $x): ?><li><span><?= e($x['name']) ?></span><?php if ($admin) { $button((int) $x['id'], 'remove', 'remove', 'link'); } ?></li><?php endforeach ?></ul>
  <?php if ($admin): ?>
  <details><summary><?= e(t('add_helper')) ?></summary>
    <form method="post"><?= csrf_field() ?><label for="hn"><?= e(t('first_name')) ?></label><input id="hn" name="name" required maxlength="24"><small><?= e(t('helper_hint')) ?></small><button name="action" value="add_helper"><?= e(t('add_team')) ?></button></form>
  </details>
  <?php endif ?>
</section>
<section class="card">
  <h2><?= e(t('no_photos_list')) ?></h2>
  <?php if ($declined === null): ?><p><a class="button" href="<?= url('/people') ?>?no_photos"><?= e(t('show_list')) ?></a></p>
  <?php elseif (!$declined): ?><p><?= e(t('nobody')) ?></p>
  <?php else: ?><ul class="list"><?php foreach ($declined as $x): ?><li><?= e($x) ?></li><?php endforeach ?></ul><?php endif ?>
</section>
<?php if ($admin): ?><p><a class="button" href="<?= url('/archive') ?>"><?= e(t('archive')) ?></a> <a class="button" href="<?= url('/two-factor') ?>"><?= e(t('two_factor')) ?></a></p><?php endif ?>
<?php if ($log): ?>
<details><summary><?= e(t('log')) ?></summary><ul class="list small"><?php foreach ($log as $x): ?><li><span><?= e(date('d.m. H:i', strtotime($x['created_at']))) ?> · <?= e(who($x['owner'])) ?></span><span><?= e($x['action']) ?> <?= e(strlen($x['subject']) === 32 ? substr($x['subject'], 0, 6) : $x['subject']) ?></span></li><?php endforeach ?></ul></details>
<?php endif ?>
