<?php
declare(strict_types=1);

require_once dirname(__DIR__) . '/src/Security.php';
require_once dirname(__DIR__) . '/src/UploadValidator.php';
require_once dirname(__DIR__) . '/src/AnalysisWorkspace.php';
start_secure_session();
security_headers();

$error = null;
$rows = [];
$jobId = null;

if ($_SERVER['REQUEST_METHOD'] !== 'POST' || !verify_csrf()) {
    $error = 'This analysis request is invalid or expired. Return to the analyzer and upload the file again.';
} else {
    $validation = UploadValidator::validate($_FILES['logfile'] ?? []);
    if (!$validation['valid']) {
        $error = $validation['error'];
    } else {
        try {
            $workspace = AnalysisWorkspace::create();
            $input = $workspace['path'] . DIRECTORY_SEPARATOR . 'input.log';
            if (!move_uploaded_file((string) $_FILES['logfile']['tmp_name'], $input)) {
                throw new RuntimeException('Could not store the upload.');
            }
            chmod($input, 0600);
            $python = (string) (getenv('PYTHON_BIN') ?: 'python3');
            $command = [$python, dirname(__DIR__) . DIRECTORY_SEPARATOR . 'analyzer' . DIRECTORY_SEPARATOR . 'check.py', $input, '--output-dir', $workspace['path']];
            $process = proc_open($command, [0 => ['pipe', 'r'], 1 => ['pipe', 'w'], 2 => ['pipe', 'w']], $pipes, null, null, ['bypass_shell' => true]);
            if (!is_resource($process)) {
                throw new RuntimeException('Analyzer could not start.');
            }
            fclose($pipes[0]);
            stream_set_blocking($pipes[1], false);
            stream_set_blocking($pipes[2], false);
            $deadline = microtime(true) + max(5, min(120, (int) (getenv('ANALYSIS_TIMEOUT_SECONDS') ?: 30)));
            while (($status = proc_get_status($process))['running']) {
                if (microtime(true) >= $deadline) {
                    proc_terminate($process, 9);
                    throw new RuntimeException('Analyzer timed out.');
                }
                usleep(100000);
            }
            $stdout = stream_get_contents($pipes[1]);
            $stderr = stream_get_contents($pipes[2]);
            fclose($pipes[1]);
            fclose($pipes[2]);
            $exitCode = $status['exitcode'];
            proc_close($process);
            if ($exitCode !== 0 || !is_file($workspace['path'] . DIRECTORY_SEPARATOR . 'result.txt')) {
                error_log('Analyzer failed: ' . substr((string) $stderr . (string) $stdout, 0, 1000));
                throw new RuntimeException('Analyzer could not process this file.');
            }
            foreach (file($workspace['path'] . DIRECTORY_SEPARATOR . 'result.txt', FILE_IGNORE_NEW_LINES | FILE_SKIP_EMPTY_LINES) ?: [] as $line) {
                [$label, $count] = array_pad(explode(':', $line, 2), 2, '');
                if (preg_match('/^Total [A-Za-z() -]+$/D', $label) && ctype_digit(trim($count))) {
                    $rows[] = ['label' => $label, 'count' => trim($count)];
                }
            }
            if ($rows === [] || !is_file($workspace['path'] . DIRECTORY_SEPARATOR . 'attack_detection_results.csv')) {
                throw new RuntimeException('Analyzer generated incomplete output.');
            }
            $_SESSION['analysis_jobs'][$workspace['id']] = time();
            $jobId = $workspace['id'];
        } catch (Throwable $exception) {
            error_log('Upload analysis failed: ' . $exception->getCode());
            $error = 'We could not analyze that file. Confirm it is a supported access log and try again.';
        }
    }
}
?>
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Analysis results — Anomaly Checker</title>
    <link rel="stylesheet" href="assets/css/app.css">
</head>
<body>
<header class="site-header site-header--compact">
    <a class="brand" href="index.php" aria-label="Anomaly Checker home">
        <span class="brand-mark" aria-hidden="true"></span>
        <span class="brand-copy"><span class="brand-name">Anomaly Checker</span><span class="brand-note">Log intelligence</span></span>
    </a>
    <a class="nav-link" href="index.php">New analysis</a>
</header>

<main class="results-shell">
    <header class="page-header">
        <h1>Analysis results</h1>
        <p>Review the summary below, then download the detailed request-level findings for deeper investigation.</p>
    </header>

    <?php if ($error !== null): ?>
        <section class="empty-state" role="alert">
            <h2>Analysis could not be completed</h2>
            <p><?= e($error) ?></p>
            <a class="button-link button-link--primary" href="index.php">Return to analyzer</a>
        </section>
    <?php else: ?>
        <div class="notice notice--success" role="status">Analysis complete. The output is isolated to this session and expires after one hour.</div>
        <section class="results-panel" aria-labelledby="summary-title">
            <header class="results-panel__header"><h2 id="summary-title">Detection summary</h2></header>
            <div class="table-wrap">
                <table>
                    <thead><tr><th scope="col">Detection signal</th><th scope="col">Count</th></tr></thead>
                    <tbody>
                    <?php foreach ($rows as $row): ?>
                        <tr><td><?= e($row['label']) ?></td><td class="count"><?= e($row['count']) ?></td></tr>
                    <?php endforeach; ?>
                    </tbody>
                </table>
            </div>
            <div class="results-actions">
                <a class="button-link button-link--primary" href="download.php?job=<?= e((string) $jobId) ?>">Download detailed CSV</a>
                <a class="button-link button-link--secondary" href="index.php">Analyze another file</a>
            </div>
        </section>
    <?php endif; ?>
</main>
</body>
</html>
