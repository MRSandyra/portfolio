# Portfolio acceptance — 13 December 2026

Status: **ready for local portfolio review**. The demo, presentation and verification are additions to the frozen experiment. No real models were fitted, no real holdout predictions were recomputed, and no real dataset was added or removed.

## Reviewer entry point

From the project directory on Windows PowerShell 7: `pwsh -File scripts/run_portfolio_demo.ps1`.

The command prints a local `index.html`, runs only the committed 12-match synthetic fixture, and presents real scores from checksum-pinned public JSON. First-time dependency installation needs uv and a package cache or package-registry access; no Riot key or real match download is required. The committed [standalone page](../../docs/portfolio/index.html) and [README](../../README.md) provide the review path.

## Verification

| Check | Result |
|---|---|
| Original workspace regression | 301 Python passed; 0 failed; 0 skipped; guarded I/O violations 0 |
| Public checkout regression | Same 301 Python cases passed without real data/models; 0 failed/skipped |
| Protocol / native memory / v3 guards | 17 + 53 + 4 = 74 passed |
| Distinct regression/native checks | **375 passed**; repeated runs are not added to this count |
| One-command demo | Passed in the original workspace, a public-file copy, and a genuine Git index checkout |
| Fresh environment | uv created a new environment from the frozen lock, using cached dependencies; demo passed |
| Dependency lock | uv 0.13.7 `lock --check --offline` passed; uv.lock unchanged |
| Notebook | Executed successfully under the native budget; outputs/config stay under artifacts |
| V1 public final audit | Passed, two horizon records and five source-manifest hashes; no raw holdout read |
| Publication visuals | Two SVGs and the standalone HTML match deterministic regeneration from frozen JSON |
| Current portfolio verifier | Public and full-local verification passed; 92 local links checked; altered README rejected |
| Prepared Git patch | Whitespace check passed; scoped attributes recognize historical CR endings |
| Frozen bytes | 213 prior repository files and all 71 v2/v3 implementation fingerprints unchanged |
| Original raw inventory | All 6 raw files, 36,282,863 bytes total, retained byte for byte |
| Checkout line endings | Actual Git checkout with core.autocrlf=true retained all frozen hashes |
| Publication scan | No raw/model/cache/environment files selected; no Riot/HF/GitHub credential patterns detected |

The [check summary](checks.json), [Git checkout proof](git-checkout.json), and [preparation manifest](../../data/manifests/portfolio-preparation-2026-12-13.json) bind the evidence. Public verification checks source/manifests/documentation; optional local verification additionally hashes real raw files and frozen model/prediction artifacts without decoding them.

## Memory

Every listed workload ran sequentially with an 11 GB native worker/descendant Job Object plus a 1 GB monitored supervisor reserve. Limits were installed before resume, all exit codes were zero and no workers remained. Raw samples were checked against their summaries.

| Workload | Peak total private sampled | Peak total working set sampled |
|---|---:|---:|
| demo | 284.81 MB | 452.22 MB |
| regression | 473.80 MB | 670.14 MB |
| fresh_checkout | 391.59 MB | 500.50 MB |
| public_regression | 621.04 MB | 730.77 MB |
| git_checkout_demo | 406.45 MB | 506.66 MB |
| notebook | 437.96 MB | 643.41 MB |
| final_audit | 288.51 MB | 504.06 MB |
| visuals | 288.25 MB | 503.82 MB |

Largest preparation private-memory sample: **621.04 MB**. Largest working-set sample: **730.77 MB**. Native regression stress uses small synthetic limits; this does not claim a 12 GB allocation stress test. Commit/private, working set, sampling peaks and physical host RAM are distinct concepts.

## Repository and frozen evidence

The main README is shortened; the preceding narrative is retained in [experiment history](../../docs/experiment-history.md) and the exact [pre-update README archive](../training-v3/documentation-history/README.before-portfolio-2026-12-13.md). Historical manifests are not rewritten. The original 2,000 + 1,229 match membership and all final results remain fixed.

Historical hashes bind working-tree bytes. Twelve files contain mixed line endings that Git previously normalized. `.gitattributes` now stores those original bytes verbatim and explicitly retains 29 historical CRLF files. Their disk bytes and all frozen fingerprints are unchanged. Git can report line-ending-only changes as their repository representation is corrected.

A dedicated root workflow is added to the parent portfolio repository with a project path filter and working directory; a project-local workflow also supports standalone extraction. Existing CI and other projects remain unchanged.

## Scope of acceptance

Local execution was verified on Windows, Python 3.12.16. Hosted GitHub Actions and the Linux runtime job are configured but have not been executed here. The browser tool disallowed file:// navigation, so HTML/SVG structure, numbers, links and determinism were checked locally; a browser visual inspection is not claimed. No live-client integration or current-patch model validation is claimed.
