<?php defined('IMAGES') || exit; ?>
<?php if ($codes): ?>
<section class="card narrow">
  <h1><?= e(t('recovery_title')) ?></h1>
  <p><?= e(t('recovery_text')) ?></p>
  <ul class="codes"><?php foreach ($codes as $c): ?><li><code><?= e($c) ?></code></li><?php endforeach ?></ul>
  <a class="button big" href="<?= url('/review') ?>"><?= e(t('recovery_saved')) ?></a>
</section>
<?php elseif (!$active): ?>
<section class="card narrow">
  <h1><?= e(t('two_factor')) ?></h1>
  <p><?= e(t('two_factor_text')) ?></p>
  <ol><li><?= e(t('two_factor_1')) ?></li><li><?= e(t('two_factor_2')) ?></li><li><?= e(t('two_factor_3')) ?></li></ol>
  <?= qr_svg(totp_url($admin, $secret)) ?>
  <p class="center"><small><?= e(t('two_factor_manual')) ?></small><code><?= e(implode(' ', str_split(base32($secret), 4))) ?></code></p>
  <?php if ($error): ?><p class="error" role="alert"><?= e(t($error)) ?></p><?php endif ?>
  <form method="post"><?= csrf_field() ?>
    <label for="code"><?= e(t('code')) ?></label><input id="code" name="code" required inputmode="numeric" autocomplete="one-time-code" autocapitalize="none" spellcheck="false" maxlength="12">
    <button><?= e(t('two_factor_on')) ?></button>
  </form>
</section>
<?php else: ?>
<section class="card narrow">
  <h1><?= e(t('two_factor')) ?></h1>
  <p><b><?= e(t('two_factor_active', ['n' => $left])) ?></b></p>
  <?php if ($error): ?><p class="error" role="alert"><?= e(t($error)) ?></p><?php endif ?>
  <form method="post"><?= csrf_field() ?>
    <label for="code"><?= e(t('code')) ?></label><input id="code" name="code" required inputmode="text" autocomplete="one-time-code" autocapitalize="none" spellcheck="false" maxlength="12">
    <button name="action" value="codes"><?= e(t('recovery_new')) ?></button>
    <button name="action" value="replace" class="no"><?= e(t('two_factor_replace')) ?></button>
  </form>
</section>
<?php endif ?>
