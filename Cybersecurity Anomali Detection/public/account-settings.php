<?php
declare(strict_types=1);

require_once dirname(__DIR__) . '/src/Security.php';
require_once dirname(__DIR__) . '/config/database.php';
start_secure_session();
security_headers();

if (!isset($_SESSION['user_id'])) {
    header('Location: login.php', true, 303);
    exit;
}

$userId = (int) $_SESSION['user_id'];
$message = null;
$messageType = 'success';

if ($_SERVER['REQUEST_METHOD'] === 'POST') {
    if (!verify_csrf()) {
        $message = 'Your session expired. Refresh the page and try again.';
        $messageType = 'error';
    } elseif (($_POST['action'] ?? '') === 'profile') {
        $name = trim((string) ($_POST['full_name'] ?? ''));
        $email = filter_var(trim((string) ($_POST['email'] ?? '')), FILTER_VALIDATE_EMAIL);
        if ($name === '' || strlen($name) > 255 || $email === false) {
            $message = 'Enter a valid name and email address.';
            $messageType = 'error';
        } else {
            try {
                $stmt = $conn->prepare('UPDATE login SET full_name = ?, email = ? WHERE id_member = ?');
                $stmt->bind_param('ssi', $name, $email, $userId);
                $stmt->execute();
                $_SESSION['full_name'] = $name;
                $message = 'Profile updated successfully.';
            } catch (mysqli_sql_exception $exception) {
                error_log('Profile update failed: ' . $exception->getCode());
                $message = 'Unable to update the profile.';
                $messageType = 'error';
            }
        }
    } elseif (($_POST['action'] ?? '') === 'password') {
        $current = (string) ($_POST['current_password'] ?? '');
        $new = (string) ($_POST['new_password'] ?? '');
        $confirm = (string) ($_POST['confirm_password'] ?? '');
        $stmt = $conn->prepare('SELECT password FROM login WHERE id_member = ?');
        $stmt->bind_param('i', $userId);
        $stmt->execute();
        $user = $stmt->get_result()->fetch_assoc();
        if ($user === null || !password_verify($current, $user['password'])) {
            $message = 'Current password is incorrect.';
            $messageType = 'error';
        } elseif ($new !== $confirm) {
            $message = 'The password confirmation does not match.';
            $messageType = 'error';
        } elseif (($passwordError = password_error($new)) !== null) {
            $message = $passwordError;
            $messageType = 'error';
        } else {
            $hash = password_hash($new, PASSWORD_DEFAULT);
            $update = $conn->prepare('UPDATE login SET password = ? WHERE id_member = ?');
            $update->bind_param('si', $hash, $userId);
            $update->execute();
            $message = 'Password updated successfully.';
        }
    }
}

$stmt = $conn->prepare('SELECT full_name, email FROM login WHERE id_member = ?');
$stmt->bind_param('i', $userId);
$stmt->execute();
$profile = $stmt->get_result()->fetch_assoc();
if ($profile === null) {
    session_destroy();
    header('Location: login.php', true, 303);
    exit;
}
?>
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Account settings — Anomaly Checker</title>
    <link rel="stylesheet" href="assets/css/app.css">
    <script src="assets/js/app.js" defer></script>
    <script src="assets/js/password-toggle.js" defer></script>
</head>
<body>
<header class="site-header site-header--compact">
    <a class="brand" href="index.php" aria-label="Anomaly Checker home">
        <span class="brand-mark" aria-hidden="true"></span>
        <span class="brand-copy"><span class="brand-name">Anomaly Checker</span><span class="brand-note">Log intelligence</span></span>
    </a>
    <a class="nav-link nav-link--outlined" href="index.php">Back to analyzer</a>
</header>

<main class="settings-shell">
    <header class="page-header">
        <h1>Account settings</h1>
        <p>Keep your identity details current and rotate your password when needed.</p>
    </header>
    <?php if ($message !== null): ?><div class="notice notice--<?= e($messageType) ?>" role="status"><?= e($message) ?></div><?php endif; ?>

    <div class="settings-grid">
        <section class="settings-section" aria-labelledby="profile-title">
            <h2 id="profile-title">Profile details</h2>
            <p>Used to identify your account inside the application.</p>
            <form method="post" data-loading-form>
                <input type="hidden" name="csrf_token" value="<?= e(csrf_token()) ?>">
                <input type="hidden" name="action" value="profile">
                <div class="form-group">
                    <label for="full_name">Full name</label>
                    <input id="full_name" name="full_name" maxlength="255" value="<?= e($profile['full_name']) ?>" autocomplete="name" required>
                </div>
                <div class="form-group">
                    <label for="email">Email address</label>
                    <input type="email" id="email" name="email" value="<?= e($profile['email']) ?>" autocomplete="email" required>
                </div>
                <button type="submit" data-loading-text="Saving profile…">Save profile</button>
            </form>
        </section>

        <section class="settings-section" aria-labelledby="password-title">
            <h2 id="password-title">Change password</h2>
            <p>Confirm your current password before setting a new one.</p>
            <form method="post" data-loading-form>
                <input type="hidden" name="csrf_token" value="<?= e(csrf_token()) ?>">
                <input type="hidden" name="action" value="password">
                <div class="form-group">
                    <label for="current_password">Current password</label>
                    <div class="password-field">
                        <input type="password" id="current_password" name="current_password" autocomplete="current-password" required>
                        <button class="toggle-password" type="button" data-password-toggle="current_password" aria-label="Show current password" aria-pressed="false">Show</button>
                    </div>
                </div>
                <div class="form-group">
                    <label for="new_password">New password</label>
                    <div class="password-field">
                        <input type="password" id="new_password" name="new_password" minlength="12" maxlength="4096" autocomplete="new-password" required aria-describedby="new-password-hint">
                        <button class="toggle-password" type="button" data-password-toggle="new_password" aria-label="Show new password" aria-pressed="false">Show</button>
                    </div>
                    <p class="hint" id="new-password-hint">Minimum 12 characters.</p>
                </div>
                <div class="form-group">
                    <label for="confirm_password">Confirm new password</label>
                    <div class="password-field">
                        <input type="password" id="confirm_password" name="confirm_password" minlength="12" maxlength="4096" autocomplete="new-password" required>
                        <button class="toggle-password" type="button" data-password-toggle="confirm_password" aria-label="Show password confirmation" aria-pressed="false">Show</button>
                    </div>
                </div>
                <button type="submit" data-loading-text="Updating password…">Update password</button>
            </form>
        </section>
    </div>
</main>
</body>
</html>
