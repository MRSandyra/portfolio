# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

Existing Python package and Markdown documentation; visual summary is a tracked SVG embedded in Markdown.

## Users

Portfolio reviewers and technical collaborators assessing an Indonesian sentiment-analysis case study.

## Product Purpose

Make the model's actual evaluation trade-offs legible: rare-class recall, false alerts, triage behavior, and uncertainty matter more than a single accuracy claim.

## Positioning

This case study exposes temporal, product-disjoint, calibration, triage, and proxy-label limitations rather than hiding them behind aggregate accuracy.

## Capabilities and Constraints

- Three-class sentiment classification with rating-derived proxy labels.
- Dataset, models, annotation batches, and full generated reports remain untracked.
- Portfolio visual must use only verified metrics from the local benchmark report.
- The visual is a static responsive SVG; it must not imply human validation or production readiness.

## Evidence on Hand

- `docs/RESULTS.md`: verified benchmark results and limitations.
- `reports/case-study/metrics.json`: local detailed report.
- `reports/case-study/*.png`: local generated evaluation plots.

## Product Principles

- Show the decision trade-off, not only a headline score.
- Preserve provenance and evaluation caveats beside results.
- Keep human review explicit for rare-class candidates.
- Prefer small tracked visuals over shipping datasets or model artifacts.
