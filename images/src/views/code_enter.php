<?php defined('IMAGES') || exit; ?>
<section class="card narrow">
  <h1><?= e(t('two_factor')) ?></h1>
  <p><?= e(t('code_enter_text')) ?></p>
  <?php if ($error): ?><p class="error" role="alert"><?= e(t($error)) ?></p><?php endif ?>
  <form method="post"><?= csrf_field() ?>
    <label for="code"><?= e(t('code')) ?></label><input id="code" name="code" required inputmode="text" autocomplete="one-time-code" autocapitalize="none" spellcheck="false" maxlength="12" autofocus>
    <small><?= e(t('code_recovery_hint')) ?></small>
    <button><?= e(t('login')) ?></button>
  </form>
</section>
