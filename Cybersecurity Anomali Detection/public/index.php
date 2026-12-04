<?php
declare(strict_types=1);

require_once dirname(__DIR__) . '/src/Security.php';
start_secure_session();
security_headers();

function get_initial(string $fullName): string
{
    $trimmed = trim($fullName);
    return $trimmed === '' ? '?' : strtoupper(substr($trimmed, 0, 1));
}
?>
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <meta name="description" content="Analyze Apache and Nginx access logs for suspicious request patterns.">
    <title>Anomaly Checker — Log threat analysis</title>
    <link rel="stylesheet" href="assets/css/app.css">
    <script src="assets/js/app.js" defer></script>
</head>
<body>
<header class="site-header">
    <a class="brand" href="index.php" aria-label="Anomaly Checker home">
        <span class="brand-mark" aria-hidden="true"></span>
        <span class="brand-copy">
            <span class="brand-name">Anomaly Checker</span>
            <span class="brand-note">Log intelligence</span>
        </span>
    </a>
    <nav class="primary-nav" aria-label="Primary navigation">
        <?php if (isset($_SESSION['full_name'])): ?>
            <details class="account-menu">
                <summary class="avatar" aria-label="Open account menu">
                    <?= e(get_initial((string) $_SESSION['full_name'])) ?>
                </summary>
                <div class="account-menu__panel">
                    <p class="account-menu__name"><?= e((string) $_SESSION['full_name']) ?></p>
                    <a href="account-settings.php">Account settings</a>
                    <a href="logout.php">Sign out</a>
                </div>
            </details>
        <?php else: ?>
            <a class="nav-link nav-link--outlined" href="login.php">Sign in</a>
        <?php endif; ?>
    </nav>
</header>

<main class="page-shell">
    <section class="hero" aria-labelledby="page-title">
        <div class="hero-copy">
            <h1 id="page-title">Turn access logs into actionable signals.</h1>
            <p class="hero-lede">Inspect Apache and Nginx traffic for common attack patterns without sharing your logs with a third-party service.</p>
            <ul class="signal-line" aria-label="Analysis capabilities">
                <li>Combined log format</li>
                <li>Isolated processing</li>
                <li>Detailed CSV output</li>
            </ul>
        </div>

        <section class="upload-panel" aria-labelledby="upload-title">
            <h2 id="upload-title">Analyze a log file</h2>
            <p>Select a server access log to generate a detection summary.</p>
            <form action="analyze.php" method="POST" enctype="multipart/form-data" data-loading-form>
                <input type="hidden" name="csrf_token" value="<?= e(csrf_token()) ?>">
                <div class="form-group">
                    <label for="logfile">Access log</label>
                    <input type="file" name="logfile" id="logfile" accept=".log,.txt,text/plain" required>
                    <div class="field-meta">
                        <span class="file-name" data-file-name>No file selected</span>
                        <span>LOG or TXT · 5 MB max</span>
                    </div>
                </div>
                <button type="submit" data-loading-text="Analyzing securely…">Analyze for anomalies</button>
            </form>
        </section>
    </section>

    <div class="form-split">
        <button class="button-secondary" type="button" data-coverage-toggle aria-expanded="false" aria-controls="coverage">Explore detection coverage</button>
        <span class="hint">11 detection signals · regex-based triage</span>
    </div>

    <section class="coverage" id="coverage" hidden aria-labelledby="coverage-title">
        <div class="coverage-header">
            <h2 id="coverage-title">What the analyzer looks for</h2>
            <p>Each request is decoded and checked against defensive signatures, then prioritized into a primary finding.</p>
        </div>
        <div class="attack-list">
            <article class="attack-item"><h3>SQL injection</h3><p>Query fragments and database manipulation patterns.</p></article>
            <article class="attack-item"><h3>Path traversal</h3><p>Attempts to reach files outside the expected web root.</p></article>
            <article class="attack-item"><h3>Cross-site scripting</h3><p>Script tags, event handlers, and JavaScript payloads.</p></article>
            <article class="attack-item"><h3>Remote file inclusion</h3><p>External resources targeting executable include paths.</p></article>
            <article class="attack-item"><h3>Command payloads</h3><p>Shell names, command parameters, and encoded separators.</p></article>
            <article class="attack-item"><h3>HTTP method abuse</h3><p>Risky or unexpected methods such as TRACE and CONNECT.</p></article>
            <article class="attack-item"><h3>Credential attacks</h3><p>Password-related requests and repeated login attempts.</p></article>
            <article class="attack-item"><h3>Volume anomalies</h3><p>High request counts that may indicate denial-of-service activity.</p></article>
        </div>
    </section>
</main>

<footer class="site-footer">
    <span>&copy; <?= date('Y') ?> Anomaly Checker</span>
    <span>Defensive analysis · Results expire after one hour</span>
</footer>
</body>
</html>
