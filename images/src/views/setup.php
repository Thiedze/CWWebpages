<?php defined('IMAGES') || exit; ?>
<section class="card narrow">
  <h1>Setup</h1>
  <p>Creates the tables and the admin logins. The setup key is in config.php. Afterwards this page is closed until a new key is entered there.</p>
  <?php if ($error): ?><p class="error" role="alert"><?= e(t($error)) ?></p><?php endif ?>
  <form method="post" autocomplete="off"><?= csrf_field() ?>
    <label for="key">Setup key</label><input id="key" name="key" type="password" required>
    <?php foreach ([1 => 'Admin', 2 => 'Deputy (optional)'] as $i => $label): ?>
    <label for="name<?= $i ?>"><?= $label ?>: name</label><input id="name<?= $i ?>" name="name<?= $i ?>"<?= $i === 1 ? ' required' : '' ?>>
    <label for="password<?= $i ?>"><?= $label ?>: password, at least 14 characters</label><input id="password<?= $i ?>" name="password<?= $i ?>" type="password" autocomplete="new-password"<?= $i === 1 ? ' required minlength="14"' : '' ?>>
    <?php endforeach ?>
    <button>Save</button>
  </form>
</section>
