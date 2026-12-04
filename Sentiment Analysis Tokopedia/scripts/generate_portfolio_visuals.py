"""Regenerate portfolio visuals from the latest benchmark report and local CSV."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

CLASS_NAMES = ["negative", "neutral", "positive"]
CLASS_COLORS = ["#dc4f4f", "#d99a32", "#2a9d68"]
METRIC_COLORS = ["#3b82f6", "#8b5cf6", "#14b8a6"]


def _save(figure: plt.Figure, path: Path) -> None:
    figure.tight_layout()
    figure.savefig(path, dpi=180, bbox_inches="tight")
    plt.close(figure)


def plot_rating_distribution(data_path: Path, output_path: Path) -> None:
    frame = pd.read_csv(data_path)
    counts = frame["rating"].value_counts().sort_index()
    figure, axis = plt.subplots(figsize=(7.5, 4.5))
    bars = axis.bar(counts.index.astype(str), counts.values, color="#3b82f6")
    axis.set_title("Rating distribution — Tokopedia Reviews 2025", fontweight="bold")
    axis.set_xlabel("Rating")
    axis.set_ylabel("Reviews")
    axis.bar_label(bars, labels=[f"{value:,}" for value in counts.values], padding=3)
    axis.set_ylim(0, counts.max() * 1.12)
    _save(figure, output_path)


def plot_class_distribution(report: dict, output_path: Path) -> None:
    classes = report["dataset"]["preparation"]["class_distribution"]
    names = list(classes)
    values = [classes[name] for name in names]
    figure, axis = plt.subplots(figsize=(7.5, 4.5))
    bars = axis.bar(names, values, color=CLASS_COLORS)
    axis.set_title("Modeling class distribution after text cleaning", fontweight="bold")
    axis.set_ylabel("Reviews")
    axis.bar_label(bars, labels=[f"{value:,}" for value in values], padding=3)
    axis.set_ylim(0, max(values) * 1.12)
    for bar, value in zip(bars, values, strict=True):
        axis.text(
            bar.get_x() + bar.get_width() / 2,
            value * 0.55,
            f"{value / sum(values):.1%}",
            ha="center",
            color="white",
            fontweight="bold",
        )
    _save(figure, output_path)


def plot_confusion_matrix(report: dict, output_path: Path) -> None:
    matrix = np.asarray(report["test_metrics"]["confusion_matrix"])
    figure, axis = plt.subplots(figsize=(6.2, 5.2))
    image = axis.imshow(matrix, cmap="Blues")
    figure.colorbar(image, ax=axis, label="Reviews")
    axis.set(
        xticks=range(3),
        yticks=range(3),
        xticklabels=CLASS_NAMES,
        yticklabels=CLASS_NAMES,
        xlabel="Predicted class",
        ylabel="Actual class",
        title="Three-class temporal test confusion matrix",
    )
    threshold = matrix.max() * 0.55
    for row in range(3):
        for column in range(3):
            axis.text(
                column,
                row,
                f"{matrix[row, column]:,}",
                ha="center",
                va="center",
                color="white" if matrix[row, column] > threshold else "#111827",
                fontweight="bold",
            )
    _save(figure, output_path)


def plot_model_comparison(report: dict, output_path: Path) -> None:
    candidates = report["model_selection"]["candidates"]
    names = [
        candidate["model_name"].replace("_", " ").replace("tfidf", "TF-IDF")
        for candidate in candidates
    ]
    scores = [candidate["macro_f1"] for candidate in candidates]
    labels = [
        f"{name}\n({candidate['parameter']:g})"
        for name, candidate in zip(names, candidates, strict=True)
    ]
    architecture = report["architecture_comparison"]

    figure, axes = plt.subplots(1, 2, figsize=(13, 4.8), gridspec_kw={"width_ratios": [2.3, 1]})
    bar_colors = ["#64748b"] * len(scores)
    bar_colors[int(np.argmax(scores))] = "#2563eb"
    bars = axes[0].bar(range(len(scores)), scores, color=bar_colors)
    axes[0].set_title("Validation model comparison — macro-F1", fontweight="bold")
    axes[0].set_ylabel("Macro-F1")
    axes[0].set_ylim(0, max(scores) * 1.23)
    axes[0].set_xticks(range(len(scores)), labels, rotation=18, ha="right")
    axes[0].bar_label(bars, labels=[f"{score:.3f}" for score in scores], padding=3)

    architecture_keys = ["single_stage", "two_stage"]
    architecture_labels = ["single-stage", "two-stage"]
    values = [architecture[item]["macro_f1"] for item in architecture_keys]
    bars = axes[1].bar(architecture_labels, values, color=["#64748b", "#2563eb"])
    axes[1].set_title("Architecture selection", fontweight="bold")
    axes[1].set_ylabel("Validation macro-F1")
    axes[1].set_ylim(0, max(values) * 1.4)
    axes[1].bar_label(bars, labels=[f"{value:.3f}" for value in values], padding=3)
    _save(figure, output_path)


def plot_triage(report: dict, output_path: Path) -> None:
    triage = report["triage_metrics"]
    routes = ["negative\ncandidate", "neutral\ncandidate", "positive", "abstain"]
    counts = [
        triage["queues"]["negative"]["rows"],
        triage["queues"]["neutral"]["rows"],
        triage["positive"]["rows"],
        triage["abstain"]["rows"],
    ]
    precision = [
        triage["queues"]["negative"]["precision"],
        triage["queues"]["neutral"]["precision"],
        triage["positive"]["precision"],
        np.nan,
    ]
    figure, axes = plt.subplots(1, 2, figsize=(11.5, 4.5), gridspec_kw={"width_ratios": [1.2, 1]})
    colors = ["#dc4f4f", "#d99a32", "#2a9d68", "#64748b"]
    bars = axes[0].bar(routes, counts, color=colors)
    axes[0].set_title("Triage routing — temporal test", fontweight="bold")
    axes[0].set_ylabel("Reviews")
    axes[0].bar_label(bars, labels=[f"{count:,}" for count in counts], padding=3)
    precision_bars = axes[1].bar(routes[:3], precision[:3], color=colors[:3])
    axes[1].set_title("Route precision", fontweight="bold")
    axes[1].set_ylabel("Precision")
    axes[1].set_ylim(0, 1.12)
    axes[1].yaxis.set_major_formatter(lambda value, _: f"{value:.0%}")
    axes[1].bar_label(precision_bars, labels=[f"{value:.1%}" for value in precision[:3]], padding=3)
    _save(figure, output_path)


def plot_robustness(report: dict, output_path: Path) -> None:
    rolling = report["rolling_temporal_product_backtest"]["windows"]
    windows = ["2024 H2", "2025 H1", "2025 H2"]
    all_scores = [window["classification"]["all"]["macro_f1"] for window in rolling]
    seen_scores = [window["classification"]["seen_product"]["macro_f1"] for window in rolling]
    unseen_scores = [window["classification"]["unseen_product"]["macro_f1"] for window in rolling]
    group_holdout = report["product_group_holdout"]["metrics"]["macro_f1"]

    figure, axes = plt.subplots(1, 2, figsize=(12, 4.5))
    axes[0].plot(windows, all_scores, marker="o", color="#2563eb", label="all products")
    axes[0].plot(windows, seen_scores, marker="s", color="#2a9d68", label="seen product")
    axes[0].plot(windows, unseen_scores, marker="^", color="#d99a32", label="unseen product")
    axes[0].set_title("Rolling temporal backtest macro-F1", fontweight="bold")
    axes[0].set_ylabel("Macro-F1")
    axes[0].set_ylim(0, 0.55)
    axes[0].legend(frameon=False)
    axes[0].grid(axis="y", alpha=0.2)

    labels = ["temporal\ntest", "product\nholdout", "group CV\nmean"]
    values = [
        report["test_metrics"]["macro_f1"],
        group_holdout,
        report["repeated_product_group_cv"]["summary"]["macro_f1"]["mean"],
    ]
    bars = axes[1].bar(labels, values, color=["#2563eb", "#d99a32", "#8b5cf6"])
    axes[1].set_title("Generalization stress tests", fontweight="bold")
    axes[1].set_ylabel("Macro-F1")
    axes[1].set_ylim(0, 0.55)
    axes[1].bar_label(bars, labels=[f"{value:.3f}" for value in values], padding=3)
    _save(figure, output_path)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("reviewTokped2025.csv"))
    parser.add_argument("--metrics", type=Path, default=Path("reports/case-study/metrics.json"))
    parser.add_argument("--output", type=Path, default=Path("images"))
    args = parser.parse_args()

    report = json.loads(args.metrics.read_text(encoding="utf-8"))
    args.output.mkdir(parents=True, exist_ok=True)
    plot_rating_distribution(args.data, args.output / "rating_distribution.png")
    plot_class_distribution(report, args.output / "class_balance.png")
    plot_confusion_matrix(report, args.output / "confusion_matrix.png")
    plot_model_comparison(report, args.output / "model_comparison.png")
    plot_triage(report, args.output / "triage_routing.png")
    plot_robustness(report, args.output / "robustness_backtest.png")


if __name__ == "__main__":
    main()
