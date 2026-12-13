# League of Legends Challenger Rank Analytics

**Does adding more match data improve win prediction?** This project follows that question from an exploratory notebook to a reproducible pipeline, a controlled data-augmentation experiment, and frozen evidence that can be reviewed without API credentials.

The models estimate whether **Team 100 will win**, using only information available at **10 or 20 minutes**. V3 retains all **2,000 original Americas matches** and adds **1,229 verified Americas matches** from the same pinned dataset. The measured improvement is small, supported by paired evaluation, and conditional on the tested population.

**Stack:** Python · pandas · scikit-learn · PyArrow · joblib · pytest · PowerShell · GitHub Actions

## Try the demo

From this directory, run one command on **Windows with PowerShell 7**:

```powershell
pwsh -File scripts/run_portfolio_demo.ps1
```

The runner uses the existing project environment, or uses [uv](https://docs.astral.sh/uv/getting-started/installation/) to create it from uv.lock. Install uv once before using a fresh checkout. On **Linux with uv**, the equivalent command is:

```bash
uv run --locked python scripts/portfolio_demo.py
```

Open the index.html path printed at completion. The demo:

1. Runs the committed **12-match synthetic fixture** through cutoff-aware features, a chronological split, leakage checks, two toy classifiers, and reports.
2. Builds an offline review page with the **real frozen v1/v3 results**, their uncertainty, and comparison charts.
3. Writes only a fresh directory under artifacts/portfolio-demo/, including synthetic outputs and resource evidence.

**No API key or real match download is needed.** Initial dependency installation may use the network. The demo itself blocks network access and real-data reads. Synthetic scores demonstrate pipeline behavior only; the displayed scientific results come from checksum-pinned JSON manifests. It does not retrain or rescore the real v1/v2/v3 experiments.

For a presentation without running Python, open the committed [offline review page](docs/portfolio/index.html) locally. It has no external assets or scripts.

## The controlled v3 result

The control is retrained on the original Americas data with the **same pipeline** as the augmented arm. Both use the same feature/quality rules, median imputation, StandardScaler, LogisticRegression family, C grid, and three chronological validation cohorts. Preprocessing is fitted on training only; additional games enter a fold only before its validation boundary. All four final models selected **C = 0.01** before evaluation.

| Horizon | Arm | Eligible fit | Same eligible test | ROC-AUC | Accuracy | Log loss | Brier |
|---|---|---:|---:|---:|---:|---:|---:|
| 10 minutes | Original-data baseline | 1,964 | 765 | 0.799308 | 72.42% | 0.547148 | 0.184142 |
| 10 minutes | Original + additional | 3,183 | 765 | 0.802644 | 72.55% | 0.541597 | 0.182120 |
| 20 minutes | Original-data baseline | 1,636 | 630 | 0.873998 | 78.25% | 0.441335 | 0.145498 |
| 20 minutes | Original + additional | 2,640 | 630 | 0.878161 | 78.41% | 0.434244 | 0.142964 |

![Paired AUC gain from adding Americas matches, with conditional 95% intervals](reports/generated/portfolio-visuals/v3_paired_auc_gain.svg)

The preregistered primary **10-minute AUC difference is +0.003336**, paired 95% CI **[+0.000615, +0.006002]**. The secondary 20-minute difference is **+0.004162**, CI **[+0.000805, +0.007731]**. Both intervals are above zero. Log loss and Brier improve at both horizons, with paired difference intervals below zero.

**Conclusion:** the additional data supports a small improvement in ranking and probability quality on this future-Europe cohort. Accuracy gains are only **0.13 / 0.16 percentage points**, with intervals including zero. Ten-bin ECE improvement is also not established. Intervals use 2,000 paired stratified prediction-bootstrap iterations, seed 42, conditional on the fitted models; they omit refit uncertainty and player-cluster dependence. Secondary metrics are supporting evidence, without separate multiplicity adjustment.

See the [complete paired comparison](reports/training-v3/upgrade-report.md) and [frozen v3 result manifest](data/manifests/v3/final-results-v3.json).

## V1 and v3: historical context

| Horizon | Version | Eligible test | ROC-AUC | Accuracy | Log loss | Brier |
|---|---|---:|---:|---:|---:|---:|
| 10 minutes | v1 | 498 | 0.784394 | 72.09% | 0.557370 | 0.189653 |
| 10 minutes | v3 augmented | 765 | 0.802644 | 72.55% | 0.541597 | 0.182120 |
| 20 minutes | v1 | 404 | 0.866650 | 79.95% | 0.465198 | 0.149969 |
| 20 minutes | v3 augmented | 630 | 0.878161 | 78.41% | 0.434244 | 0.142964 |

![Frozen v1 and v3 AUC values, test counts and intervals; historical cohorts differ](reports/generated/portfolio-visuals/v1_v3_historical_auc.svg)

Both experiments train on Americas and evaluate on later Europe games, but **v1's 500-match holdout and v3's new 778-match evaluation contain different games**. Quality rules and selection designs also differ. The historical score difference cannot isolate the effect of added data; the controlled v3 comparison above addresses that question. V3's historical 20-minute accuracy is lower than v1's.

V2 is a separate historical Asia experiment. Its population and split design differ from v1/v3. Its final results and stages 1–12 remain available in the [experiment history](docs/experiment-history.md) and [v2 final report](reports/training-v2/stage-12-final-report.md).

## Data, evidence, and memory

- **Source:** gptilt/lol-ultimate-events-challenger-10m, revision b7f92499d7efd7990e40c992d305e099c12e8374.
- **Preserved development:** all 2,000 original IDs plus 1,229 distinct additions; **3,229 unique real matches**. Duration and snapshot quality explain the smaller eligible fit counts. No synthetic fixture games enter the real model.
- **Separation:** the two v3 arms share the same unseen future-Europe cases. Protected old evaluation IDs are excluded; each real holdout was consumed once. No real post-release tuning or rescoring is part of the portfolio demo.
- **Independent audit:** the [13 December 2026 review](reports/training-v3/reaudit-2026-12-13.md) passed 17 audit gates and **357 checks**: 283 Python plus 74 protocol/native checks. These are the historical experiment-audit counts. The additional portfolio verification is recorded in the [current acceptance report](reports/portfolio/acceptance-2026-12-13.md).
- **12 GB total budget:** Windows uses the existing native Job Object mechanism: **10,999,996,416 bytes** for workers and descendants, plus a **1 GB monitored supervisor reserve**, installed before worker execution. Heavy jobs share one project mutex. The Linux demo uses an **11 GB address-space limit** and blocks child launches during its single-process pipeline. These mechanisms constrain different OS counters; neither caps all host physical RAM.
- **Public versus local:** the repo includes code, the synthetic fixture, pinned manifests, reports and small visuals. Real raw files, fitted models, row-level predictions, caches, environments and credentials remain ignored. The demo and public verification work without those local artifacts.
- **Portable checksums:** [.gitattributes](.gitattributes) preserves the original line endings of frozen files, including historical mixed endings. New presentation files use LF. Historical source bytes are retained rather than reformatted.

## Verify the project

On Windows, run these commands sequentially. Each uses the native 12 GB worker/supervisor budget:

```powershell
pwsh -File scripts/run_portfolio_demo.ps1 -Mode Tests
pwsh -File scripts/run_portfolio_demo.ps1 -Mode ReviewCheck
pwsh -File scripts/run_portfolio_demo.ps1 -Mode Notebook
```

Protocol and native limiter regressions have their own bounded synthetic workers:

```powershell
pwsh -File tests/test_training_v2_protocol.ps1
pwsh -File tests/test_training_v2_memory.ps1
pwsh -File tests/test_training_v3_native.ps1
```

Verify current documentation, presentation files and the unchanged frozen public evidence:

```bash
uv run --locked python scripts/verify_portfolio.py
```

For native-budgeted verification on Windows, use `pwsh -File scripts/run_portfolio_demo.ps1 -Mode Verify`. In the original full local workspace, add `-VerifyLocalArtifacts` to also verify preserved raw-file and model/prediction byte checksums. For the Python verifier, the equivalent option is `--local-artifacts`. No labels or predictions are decoded. Historical verifiers retain their release-time README checksums; the [portfolio preparation record](data/manifests/portfolio-preparation-2026-12-13.json) maps those documentation snapshots to exact archives and verifies the current README separately.

The original [CI workflow](.github/workflows/ci.yml) remains unchanged. A separate [portfolio workflow](.github/workflows/portfolio.yml) defines the Windows budgeted demo/regression/native checks and Linux demo for a checkout without real data or local model artifacts. In the containing portfolio monorepo, the root dispatcher `.github/workflows/lol-analytics-portfolio.yml` applies these checks to this project with a path filter and the correct working directory. Local acceptance does not claim a hosted GitHub Actions run has occurred.

## Review the implementation

| Entry point | Purpose |
|---|---|
| [Demo](src/lol_analytics/portfolio_demo.py) | Bounded synthetic execution with network and real-artifact access blocked |
| [Presentation](src/lol_analytics/portfolio_review.py) | Deterministic SVG/HTML from checksum-pinned frozen results |
| [Features and modelling](src/lol_analytics/) | Cutoff-aware features, temporal validation, inference contracts and release guards |
| [V3 experiment](src/lol_analytics/training_v3/) | Original-data control versus Americas augmentation |
| [Tests](tests/) | Regression, leakage, cohort, uncertainty, I/O and memory safeguards |
| [Evidence](data/manifests/) | Dataset provenance, roles, protocols and immutable final-result ledgers |
| [Historical notes](docs/experiment-history.md) | Full v1/v2/v3 methods and prior verification trail |

## Scope and limitations

This is a portfolio case study and decision-support research prototype. It is **not a deployed live coaching service**. V3 is validated at 10 and 20 minutes; continuous live forecasting, current-patch validation and a compatible live-data adapter remain future work.

The available population is identified through Challenger players, without a guarantee that every participant is Challenger. Exact queue/map/mode verification is limited where upstream metadata is absent. The evaluation changes time, patch and region together; effects cannot be separated, and results do not establish universal improvement. Increasing data also changes its composition, so this study cannot isolate the contribution of individual new games.

Win probability describes an observed match state. It does not establish that a specific action will cause a win. The models, dataset and final scientific results remain frozen while the portfolio presentation evolves.
