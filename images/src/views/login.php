<?php defined('IMAGES') || exit; ?>
<section class="card narrow">
  <h1><?= e(t('site')) ?></h1>
  <p><?= e(t('login_intro')) ?></p>
  <?php if ($error): ?><p class="error" role="alert"><?= e(t($error)) ?></p><?php endif ?>
  <form method="post"><?= csrf_field() ?>
    <label for="number"><?= e(t('ticket_number')) ?></label>
    <input id="number" name="number" required autocomplete="off" autocapitalize="characters" spellcheck="false" aria-describedby="h1" value="<?= e(is_string($_POST['number'] ?? null) ? $_POST['number'] : '') ?>">
    <small id="h1"><?= e(t('ticket_hint')) ?></small>
    <label for="year"><?= e(t('birth_year')) ?></label>
    <input id="year" name="year" required inputmode="numeric" pattern="[0-9]{4}" maxlength="4" autocomplete="off" aria-describedby="h2">
    <small id="h2"><?= e(t('birth_hint')) ?></small>
    <button><?= e(t('login')) ?></button>
  </form>
</section>
