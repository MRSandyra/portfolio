"""Reproducible SVG visuals for the frozen portfolio results."""

from __future__ import annotations

import json
from html import escape
from pathlib import Path
from typing import Any


PALETTE = {
    "ink": "#152033",
    "muted": "#5d6b82",
    "grid": "#d9e1ed",
    "surface": "#ffffff",
    "early": "#2f75d6",
    "mid": "#7b4cc4",
    "accent": "#1e9b68",
    "warning": "#d6861f",
}


def load_frozen_visual_data(final_results_path: str | Path) -> dict[str, Any]:
    """Read presentation values from the immutable final-results manifest only."""
    path = Path(final_results_path)
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("status") != "final_holdout_consumed":
        raise ValueError("Portfolio visuals require final_holdout_consumed evidence")
    if payload.get("release_count") != 1:
        raise ValueError("Portfolio visuals require exactly one frozen holdout release")
    models = payload.get("models", {})
    summary: dict[str, Any] = {}
    for key, horizon in (("early_10m", 10), ("mid_20m", 20)):
        model = models.get(key, {})
        if model.get("horizon_minutes") != horizon:
            raise ValueError(f"Final horizon changed for {key}")
        interval = model.get("roc_auc_interval", {})
        summary[key] = {
            "horizon_minutes": horizon,
            "eligible_matches": int(model["eligible_holdout_matches"]),
            "roc_auc": float(model["metrics"]["roc_auc"]),
            "auc_lower": float(interval["lower"]),
            "auc_upper": float(interval["upper"]),
            "brier_score": float(model["calibration_metrics"]["brier_score"]),
            "log_loss": float(model["calibration_metrics"]["log_loss"]),
            "ece": float(model["calibration_metrics"]["expected_calibration_error"]),
        }
    paired = payload.get("paired_comparison", {})
    delta = paired.get("auc_delta_interval", {})
    return {
        "status": payload["status"],
        "release_count": payload["release_count"],
        "early_10m": summary["early_10m"],
        "mid_20m": summary["mid_20m"],
        "paired": {
            "matches": int(paired["matches"]),
            "early_auc": float(paired["early_10m_roc_auc"]),
            "mid_auc": float(paired["mid_20m_roc_auc"]),
            "delta": float(delta["estimate_mid_minus_early"]),
            "lower": float(delta["lower"]),
            "upper": float(delta["upper"]),
        },
    }


def _svg(title: str, description: str, content: str, *, width: int = 900) -> str:
    return "\n".join(
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="480" viewBox="0 0 {width} 480" role="img" aria-labelledby="title desc">',
            f"<title id=\"title\">{escape(title)}</title>",
            f"<desc id=\"desc\">{escape(description)}</desc>",
            f'<rect width="{width}" height="480" fill="{PALETTE["surface"]}"/>',
            content,
            "</svg>",
        )
    )


def _label(text: str, x: float, y: float, *, size: int = 16, color: str | None = None, anchor: str = "start", weight: int = 400) -> str:
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{anchor}" '
        f'font-family="Arial, sans-serif" font-size="{size}" font-weight="{weight}" '
        f'fill="{color or PALETTE["ink"]}">{escape(text)}</text>'
    )


def _line(x1: float, y1: float, x2: float, y2: float, *, color: str, width: int = 1) -> str:
    return (
        f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
        f'stroke="{color}" stroke-width="{width}"/>'
    )


def _performance_chart(data: dict[str, Any]) -> str:
    left, right, top, bottom = 110, 840, 95, 390
    minimum, maximum = 0.65, 0.92
    scale = lambda value: left + (value - minimum) / (maximum - minimum) * (right - left)
    rows = (("Early game - 10 min", data["early_10m"], PALETTE["early"]), ("Mid game - 20 min", data["mid_20m"], PALETTE["mid"]))
    items = [_label("Final holdout ROC-AUC", 52, 50, size=26, weight=500), _label("95% stratified bootstrap intervals - higher is better", 52, 76, color=PALETTE["muted"])]
    for tick in (0.65, 0.70, 0.75, 0.80, 0.85, 0.90):
        x = scale(tick)
        items += [_line(x, top, x, bottom, color=PALETTE["grid"]), _label(f"{tick:.2f}", x, 420, size=13, color=PALETTE["muted"], anchor="middle")]
    for index, (name, record, color) in enumerate(rows):
        y = 175 + index * 130
        items += [
            _label(name, left, y - 38, size=18, weight=500),
            _label(f"n = {record['eligible_matches']}", left, y - 14, size=13, color=PALETTE["muted"]),
            _line(scale(record["auc_lower"]), y, scale(record["auc_upper"]), y, color=color, width=8),
            _line(scale(record["auc_lower"]), y - 14, scale(record["auc_lower"]), y + 14, color=color, width=2),
            _line(scale(record["auc_upper"]), y - 14, scale(record["auc_upper"]), y + 14, color=color, width=2),
            f'<circle cx="{scale(record["roc_auc"]):.1f}" cy="{y:.1f}" r="9" fill="{color}"/>',
            _label(f"{record['roc_auc']:.4f}", scale(record["auc_upper"]) + 16, y + 6, size=18, color=color, weight=500),
        ]
    return _svg("Final holdout ROC-AUC", "Early-game ROC-AUC is 0.7844 and mid-game ROC-AUC is 0.8667, with 95 percent bootstrap intervals.", "\n".join(items))


def _calibration_chart(data: dict[str, Any]) -> str:
    left, top, bottom, width = 230, 105, 405, 490
    metrics = (("Brier score", "brier_score", "Lower is better"), ("Log loss", "log_loss", "Lower is better"), ("10-bin ECE", "ece", "Lower is better"))
    records = (("Early - 10m", data["early_10m"], PALETTE["early"]), ("Mid - 20m", data["mid_20m"], PALETTE["mid"]))
    items = [_label("Probability quality on the final holdout", 52, 50, size=26, weight=500), _label("Base probabilities retained after temporal Platt scaling was rejected", 52, 76, color=PALETTE["muted"])]
    for index, (label, field, caption) in enumerate(metrics):
        x = left + index * width / 3
        values = [record[field] for _, record, _ in records]
        ceiling = max(values) * 1.25
        items += [_label(label, x + 65, 130, size=17, anchor="middle", weight=500), _label(caption, x + 65, 151, size=12, anchor="middle", color=PALETTE["muted"]), _line(x, top + 65, x, bottom, color=PALETTE["grid"])]
        for bar_index, (series, record, color) in enumerate(records):
            bar_width = 44
            bar_x = x + 20 + bar_index * 58
            bar_height = record[field] / ceiling * 195
            bar_y = bottom - bar_height
            items += [
                f'<rect x="{bar_x:.1f}" y="{bar_y:.1f}" width="{bar_width}" height="{bar_height:.1f}" fill="{color}" rx="3"/>',
                _label(f"{record[field]:.3f}", bar_x + bar_width / 2, bar_y - 10, size=13, color=color, anchor="middle", weight=500),
            ]
        items += [_line(x, bottom, x + 140, bottom, color=PALETTE["grid"])]
    items += [
        f'<rect x="52" y="438" width="12" height="12" fill="{PALETTE["early"]}" rx="2"/>',
        _label("Early - 10m", 72, 449, size=13, color=PALETTE["muted"]),
        f'<rect x="180" y="438" width="12" height="12" fill="{PALETTE["mid"]}" rx="2"/>',
        _label("Mid - 20m", 200, 449, size=13, color=PALETTE["muted"]),
    ]
    return _svg("Final holdout probability quality", "Comparison of Brier score, log loss and expected calibration error for early and mid-game models.", "\n".join(items))


def _paired_chart(data: dict[str, Any]) -> str:
    paired = data["paired"]
    left, right, top, bottom = 135, 835, 100, 385
    minimum, maximum = 0.65, 0.92
    scale = lambda value: left + (value - minimum) / (maximum - minimum) * (right - left)
    items = [_label("Same-match comparison at the 20-minute survival point", 52, 50, size=25, weight=500), _label(f"n = {paired['matches']} - Mid minus early AUC delta = +{paired['delta']:.4f} [{paired['lower']:+.4f}, {paired['upper']:+.4f}]", 52, 76, color=PALETTE["muted"])]
    for tick in (0.65, 0.70, 0.75, 0.80, 0.85, 0.90):
        x = scale(tick)
        items += [_line(x, top, x, bottom, color=PALETTE["grid"]), _label(f"{tick:.2f}", x, 416, size=13, color=PALETTE["muted"], anchor="middle")]
    y_early, y_mid = 205, 310
    items += [
        _label("Early - 10 min", left, y_early - 24, size=18, weight=500),
        _label(f"{paired['early_auc']:.4f}", scale(paired["early_auc"]), y_early - 24, size=18, color=PALETTE["early"], anchor="middle", weight=500),
        f'<circle cx="{scale(paired["early_auc"]):.1f}" cy="{y_early:.1f}" r="11" fill="{PALETTE["early"]}"/>',
        _label("Mid - 20 min", left, y_mid - 24, size=18, weight=500),
        _label(f"{paired['mid_auc']:.4f}", scale(paired["mid_auc"]), y_mid - 24, size=18, color=PALETTE["mid"], anchor="middle", weight=500),
        f'<circle cx="{scale(paired["mid_auc"]):.1f}" cy="{y_mid:.1f}" r="11" fill="{PALETTE["mid"]}"/>',
        _line(scale(paired["early_auc"]), y_early + 22, scale(paired["mid_auc"]), y_mid - 22, color=PALETTE["accent"], width=3),
        _label("Higher 20-minute discrimination, later decision point", (scale(paired["early_auc"]) + scale(paired["mid_auc"])) / 2, 362, size=14, color=PALETTE["accent"], anchor="middle", weight=500),
    ]
    return _svg("Paired early versus mid-game ROC-AUC", "On the same 404 matches eligible at 20 minutes, mid-game ROC-AUC exceeds early-game ROC-AUC by 0.1449.", "\n".join(items))


def write_portfolio_visuals(
    final_results_path: str | Path,
    output_dir: str | Path,
) -> dict[str, Any]:
    """Create small SVG summaries from frozen result evidence."""
    data = load_frozen_visual_data(final_results_path)
    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)
    charts = {
        "final_holdout_auc.svg": _performance_chart(data),
        "final_holdout_probability_quality.svg": _calibration_chart(data),
        "final_holdout_paired_horizons.svg": _paired_chart(data),
    }
    artifacts: dict[str, Any] = {}
    for name, content in charts.items():
        path = destination / name
        path.write_text(content, encoding="utf-8")
        artifacts[name] = {"path": path.as_posix(), "bytes": path.stat().st_size}
    return {
        "status": "portfolio_visuals_generated_from_frozen_results",
        "source": Path(final_results_path).as_posix(),
        "source_status": data["status"],
        "release_count": data["release_count"],
        "artifacts": artifacts,
        "raw_holdout_accessed": False,
        "predictions_recomputed": False,
    }
