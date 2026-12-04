<?php
declare(strict_types=1);

require_once dirname(__DIR__) . '/src/Security.php';
start_secure_session();
security_headers();
$requestMessage = isset($_SESSION['reset_request_message']) ? (string) $_SESSION['reset_request_message'] : null;
unset($_SESSION['reset_request_message']);
?>
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Recover account — Anomaly Checker</title>
    <link rel="stylesheet" href="assets/css/app.css">
    <script src="assets/js/app.js" defer></script>
</head>
<body class="auth-body">
<header class="site-header site-header--compact">
    <a class="brand" href="index.php" aria-label="Anomaly Checker home">
        <span class="brand-mark" aria-hidden="true"></span>
        <span class="brand-copy"><span class="brand-name">Anomaly Checker</span><span class="brand-note">Log intelligence</span></span>
    </a>
    <a class="nav-link" href="login.php">Back to sign in</a>
</header>

<main class="auth-shell">
    <section class="auth-context" aria-labelledby="auth-heading">
        <h1 id="auth-heading">Recover access without exposing your account.</h1>
        <p>Reset requests always receive the same response, preventing email-address enumeration.</p>
        <ul class="auth-points">
            <li>Reset links expire after one hour.</li>
            <li>Only a hash of the token is stored.</li>
            <li>Every token can be used once.</li>
        </ul>
    </section>

    <section class="form-panel" aria-labelledby="form-title">
        <h2 id="form-title">Reset your password</h2>
        <p class="form-intro">Enter your account email. If it is registered, a secure link will be sent.</p>
        <?php if ($requestMessage !== null): ?><div class="notice notice--success" role="status"><?= e($requestMessage) ?></div><?php endif; ?>
        <form action="request-reset.php" method="post" data-loading-form>
            <input type="hidden" name="csrf_token" value="<?= e(csrf_token()) ?>">
            <div class="form-group">
                <label for="email">Email address</label>
                <input type="email" id="email" name="email" autocomplete="email" placeholder="you@example.com" required>
            </div>
            <button type="submit" data-loading-text="Sending securely…">Send reset link</button>
        </form>
        <p class="form-foot">Remembered your password? <a href="login.php">Return to sign in</a></p>
    </section>
</main>
</body>
</html>
