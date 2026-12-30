<?php defined('IMAGES') || exit; $team = $invite['kind'] === 'team'; ?>
<section class="card narrow">
  <h1><?= e($team ? t('join_team') : t('site')) ?></h1>
  <p><?= e($team ? t('join_team_text', ['name' => $login_name]) : t('join_login_text')) ?></p>
  <?php if ($error): ?><p class="error" role="alert"><?= e(t($error)) ?></p><?php endif ?>
  <form method="post"><?= csrf_field() ?>
    <?php if ($team): ?>
    <input type="text" name="name" value="<?= e($login_name) ?>" autocomplete="username" readonly hidden>
    <label for="password"><?= e(t('password_new')) ?></label><input id="password" name="password" type="password" required minlength="<?= TEAM_PASSWORD ?>" autocomplete="new-password">
    <?php endif ?>
    <button><?= e(t($team ? 'join_button' : 'login')) ?></button>
  </form>
</section>
