# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

Delegated: static HTML, CSS, and JavaScript, chosen so the dashboard can be opened locally, hosted as a portfolio project, and added without changing the analyzer's Python runtime dependencies.

## Users

The primary user is the project owner, using the dashboard for personal analysis of Indonesian equities. A secondary audience is portfolio reviewers who need to understand the project's capability and research discipline quickly.

## Product Purpose

IndoStock Analyzer collects attributed market and news data and produces exploratory indicators for Indonesian equities. The dashboard makes the generated JSON reports easier to inspect without presenting the indicators as investment recommendations.

## Positioning

The product emphasizes traceable research output: component coverage, source attribution, data failures, methodology status, and calibration limitations remain visible alongside every exploratory score.

## Operating Context

The Python command-line analyzer generates timestamped JSON reports. The web dashboard can demonstrate the product with clearly labeled sample data and can import a real analysis report from the user's computer for inspection.

## Capabilities and Constraints

- Analysis scores use a bounded 1–5 exploratory scale.
- Composite weighting is sentiment 20%, fundamental 50%, and technical 30%, excluding unavailable components and reporting coverage.
- Indonesian sentiment remains unassessed unless a separately validated provider passes the project's evidence and review gates.
- The product must not present Buy, Sell, Strong Buy, or Strong Sell recommendations.
- Reports may contain partial data and structured source failures; the interface must preserve those conditions rather than hide them.
- The dashboard is a read-only report viewer and does not execute trades.

## Brand Commitments

The established name is IndoStock Analyzer. Product language is research-oriented, transparent, measured, and explicit about uncertainty.

## Evidence on Hand

The repository contains the analyzer implementation, scoring rules, report schema, a curated ticker-universe snapshot, tests, and research-governance documentation. It contains no bundled real analysis report, validated Indonesian sentiment dataset, model weights, investment-performance claim, customer proof, or testimonial; future surfaces must not fabricate them.

## Product Principles

- Make uncertainty and missing evidence visible.
- Help users compare indicators without turning them into recommendations.
- Keep every conclusion traceable to components, sources, and timestamps.
- Let a portfolio reviewer understand the system before asking them to inspect implementation details.
- Keep personal analysis fast and locally controlled.

## Accessibility & Inclusion

The dashboard should remain usable with keyboard navigation, readable contrast, semantic structure, reduced motion, and layouts that adapt from desktop to mobile web.
