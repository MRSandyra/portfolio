<?php
declare(strict_types=1);

require_once dirname(__DIR__) . '/src/Security.php';
require_once dirname(__DIR__) . '/config/database.php';
start_secure_session();
security_headers();
$message = null;

if ($_SERVER['REQUEST_METHOD'] === 'POST') {
    if (!verify_csrf()) {
        $message = 'Your session expired. Refresh the page and try again.';
    } else {
        $name = trim((string) ($_POST['full_name'] ?? ''));
        $email = filter_var(trim((string) ($_POST['email'] ?? '')), FILTER_VALIDATE_EMAIL);
        $password = (string) ($_POST['password'] ?? '');
        if ($name === '' || strlen($name) > 255 || $email === false) {
            $message = 'Enter a valid name and email address.';
        } elseif (($passwordError = password_error($password)) !== null) {
            $message = $passwordError;
        } else {
            try {
                $hash = password_hash($password, PASSWORD_DEFAULT);
                $stmt = $conn->prepare('INSERT INTO login (full_name, email, password) VALUES (?, ?, ?)');
                $stmt->bind_param('sss', $name, $email, $hash);
                $stmt->execute();
                header('Location: login.php', true, 303);
                exit;
            } catch (mysqli_sql_exception $exception) {
                error_log('Registration failed: ' . $exception->getCode());
                $message = 'Unable to create the account with those details.';
            }
        }
    }
}
?>
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Create account — Anomaly Checker</title>
    <link rel="stylesheet" href="assets/css/app.css">
    <script src="assets/js/app.js" defer></script>
    <script src="assets/js/password-toggle.js" defer></script>
</head>
<body class="auth-body">
<header class="site-header site-header--compact">
    <a class="brand" href="index.php" aria-label="Anomaly Checker home">
        <span class="brand-mark" aria-hidden="true"></span>
        <span class="brand-copy"><span class="brand-name">Anomaly Checker</span><span class="brand-note">Log intelligence</span></span>
    </a>
    <a class="nav-link" href="login.php">Sign in instead</a>
</header>

<main class="auth-shell">
    <section class="auth-context" aria-labelledby="auth-heading">
        <h1 id="auth-heading">Build a safer review workflow.</h1>
        <p>Create an account for the web interface while keeping log analysis isolated from account data.</p>
        <ul class="auth-points">
            <li>Passwords are stored with PHP's adaptive password hashing.</li>
            <li>Forms are protected with session-bound CSRF tokens.</li>
            <li>Database credentials remain outside source control.</li>
        </ul>
    </section>

    <section class="form-panel" aria-labelledby="form-title">
        <h2 id="form-title">Create your account</h2>
        <p class="form-intro">Use a valid email and a password of at least 12 characters.</p>
        <?php if ($message !== null): ?><div class="notice notice--error" role="alert"><?= e($message) ?></div><?php endif; ?>
        <form method="post" data-loading-form>
            <input type="hidden" name="csrf_token" value="<?= e(csrf_token()) ?>">
            <div class="form-group">
                <label for="full_name">Full name</label>
                <input type="text" id="full_name" name="full_name" maxlength="255" autocomplete="name" placeholder="Your name" required>
            </div>
            <div class="form-group">
                <label for="email">Email address</label>
                <input type="email" id="email" name="email" autocomplete="email" placeholder="you@example.com" required>
            </div>
            <div class="form-group">
                <label for="password">Password</label>
                <div class="password-field">
                    <input type="password" id="password" name="password" minlength="12" maxlength="4096" autocomplete="new-password" required aria-describedby="password-hint">
                    <button class="toggle-password" type="button" data-password-toggle="password" aria-label="Show password" aria-pressed="false">Show</button>
                </div>
                <p class="hint" id="password-hint">Minimum 12 characters. Longer passphrases are encouraged.</p>
            </div>
            <button type="submit" data-loading-text="Creating account…">Create account</button>
        </form>
        <p class="form-foot">Already registered? <a href="login.php">Sign in</a></p>
    </section>
</main>
</body>
</html>
