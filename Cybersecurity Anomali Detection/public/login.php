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
        $email = filter_var(trim((string) ($_POST['email'] ?? '')), FILTER_VALIDATE_EMAIL);
        $password = (string) ($_POST['password'] ?? '');
        if ($email === false || $password === '') {
            $message = 'Invalid email or password.';
        } else {
            $stmt = $conn->prepare('SELECT id_member, full_name, password FROM login WHERE email = ? LIMIT 1');
            $stmt->bind_param('s', $email);
            $stmt->execute();
            $user = $stmt->get_result()->fetch_assoc();
            if ($user !== null && password_verify($password, $user['password'])) {
                session_regenerate_id(true);
                $_SESSION['user_id'] = (int) $user['id_member'];
                $_SESSION['full_name'] = (string) $user['full_name'];
                header('Location: index.php', true, 303);
                exit;
            }
            $message = 'Invalid email or password.';
        }
    }
}
?>
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Sign in — Anomaly Checker</title>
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
    <a class="nav-link" href="index.php">Back to analyzer</a>
</header>

<main class="auth-shell">
    <section class="auth-context" aria-labelledby="auth-heading">
        <h1 id="auth-heading">Continue your investigation.</h1>
        <p>Sign in to manage your account while keeping the analysis workflow focused and private.</p>
        <ul class="auth-points">
            <li>Uploaded logs are processed in isolated workspaces.</li>
            <li>Detailed results expire automatically after one hour.</li>
            <li>Reset links use hashed, one-time tokens.</li>
        </ul>
    </section>

    <section class="form-panel" aria-labelledby="form-title">
        <h2 id="form-title">Welcome back</h2>
        <p class="form-intro">Enter the credentials associated with your account.</p>
        <?php if ($message !== null): ?><div class="notice notice--error" role="alert"><?= e($message) ?></div><?php endif; ?>
        <form method="post" data-loading-form>
            <input type="hidden" name="csrf_token" value="<?= e(csrf_token()) ?>">
            <div class="form-group">
                <label for="email">Email address</label>
                <input type="email" id="email" name="email" autocomplete="email" placeholder="you@example.com" required>
            </div>
            <div class="form-group">
                <div class="form-split"><label for="password">Password</label><a class="hint" href="forgot-password.php">Forgot password?</a></div>
                <div class="password-field">
                    <input type="password" id="password" name="password" autocomplete="current-password" required>
                    <button class="toggle-password" type="button" data-password-toggle="password" aria-label="Show password" aria-pressed="false">Show</button>
                </div>
            </div>
            <button type="submit" data-loading-text="Signing in…">Sign in securely</button>
        </form>
        <p class="form-foot">New to Anomaly Checker? <a href="register.php">Create an account</a></p>
    </section>
</main>
</body>
</html>
