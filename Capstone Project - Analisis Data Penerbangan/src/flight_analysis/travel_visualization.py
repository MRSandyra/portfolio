"""Decision-focused charts for the primary travel analysis."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

os.environ.setdefault("MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "flight-analysis-mpl"))
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.ticker import PercentFormatter


PRIMARY = "#315A7D"
SECONDARY = "#C4553D"
TERTIARY = "#638B66"


def _save(fig: plt.Figure, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=160, bbox_inches="tight")
    plt.close(fig)


def plot_class_mix(data: pd.DataFrame, path: Path) -> None:
    ordered = data.sort_values("spend_share", ascending=False)
    x = np.arange(len(ordered))
    width = 0.36
    fig, ax = plt.subplots(figsize=(8.5, 5))
    ax.bar(x - width / 2, ordered["leg_share"], width, label="Leg share", color=PRIMARY)
    ax.bar(x + width / 2, ordered["spend_share"], width, label="Spend share", color=SECONDARY)
    ax.set_xticks(x, ordered["flight_type"])
    ax.yaxis.set_major_formatter(PercentFormatter(1.0))
    ax.set_title("Flight leg and spend mix by cabin class", loc="left", weight="bold")
    ax.set_ylabel("Share of total")
    ax.legend(frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
    _save(fig, path)


def plot_agency_benchmark(data: pd.DataFrame, path: Path) -> None:
    ordered = data.dropna(subset=["benchmark_gap_per_leg_usd"]).sort_values(
        "benchmark_gap_per_leg_usd"
    )
    fig, ax = plt.subplots(figsize=(8.5, 4.8))
    ax.barh(
        ordered["agency"], ordered["benchmark_gap_per_leg_usd"], color=SECONDARY
    )
    ax.set_title("Matched route-and-class fare benchmark gap", loc="left", weight="bold")
    ax.set_xlabel("Gap to lowest agency median (USD per leg)")
    ax.spines[["top", "right"]].set_visible(False)
    for index, value in enumerate(ordered["benchmark_gap_per_leg_usd"]):
        ax.text(value + 0.5, index, f"${value:,.2f}", va="center", fontsize=9)
    _save(fig, path)


def plot_hotel_spend(data: pd.DataFrame, path: Path) -> None:
    ordered = data.sort_values("spend_usd")
    fig, ax = plt.subplots(figsize=(9, 5.5))
    ax.barh(ordered["hotel_place"], ordered["spend_usd"] / 1_000_000, color=TERTIARY)
    ax.set_title("Hotel spend by destination", loc="left", weight="bold")
    ax.set_xlabel("Historical synthetic spend (USD millions)")
    ax.spines[["top", "right"]].set_visible(False)
    _save(fig, path)


def create_travel_charts(
    flight_classes: pd.DataFrame,
    agencies: pd.DataFrame,
    hotels: pd.DataFrame,
    output_dir: Path,
) -> list[Path]:
    paths = [
        output_dir / "flight_class_mix.png",
        output_dir / "agency_benchmark_gap.png",
        output_dir / "hotel_spend_by_destination.png",
    ]
    plot_class_mix(flight_classes, paths[0])
    plot_agency_benchmark(agencies, paths[1])
    plot_hotel_spend(hotels, paths[2])
    return paths

