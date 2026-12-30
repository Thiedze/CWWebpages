<?php defined('IMAGES') || exit; ?>
<section class="card narrow">
  <h1><?= e(t('team_login')) ?></h1>
  <?php if ($error): ?><p class="error" role="alert"><?= e(t($error)) ?></p><?php endif ?>
  <form method="post"><?= csrf_field() ?>
    <label for="name"><?= e(t('name')) ?></label><input id="name" name="name" required autocomplete="username" autocapitalize="none">
    <label for="password"><?= e(t('password')) ?></label><input id="password" name="password" type="password" required autocomplete="current-password">
    <button><?= e(t('login')) ?></button>
  </form>
</section>
