"""Portable portfolio evidence and SVG/HTML reports; no model or raw-data reads."""
from __future__ import annotations

import hashlib
from html import escape
import json
import math
import os
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = "data/manifests/portfolio-evidence.json"
CHART_NAMES = ("v1_v3_historical_auc.svg", "v3_paired_auc_gain.svg")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def load_review_data(root: Path = ROOT) -> dict[str, Any]:
    """Only the two checksum-pinned, public final-result JSON files are needed."""
    evidence = json.loads((root / EVIDENCE).read_text(encoding="utf-8"))
    payloads = {}
    for version, item in evidence["sources"].items():
        path = (root / item["path"]).resolve()
        if not path.is_relative_to(root.resolve()) or path.suffix != ".json":
            raise ValueError("Evidence must be a project-local JSON manifest")
        if sha256(path) != item["sha256"]:
            raise ValueError("Frozen evidence checksum changed: " + version)
        value = json.loads(path.read_text(encoding="utf-8"))
        if value.get("status") != "final_holdout_consumed" or value.get("release_count") != 1:
            raise ValueError("Exactly one completed frozen release is required")
        payloads[version] = value
    v1, v3 = payloads["v1"], payloads["v3"]
    if (v3["original_matches"], v3["additional_matches"], v3["augmented_source_matches"]) != (2000, 1229, 3229):
        raise ValueError("Original-plus-additional cohort changed")
    if v3["post_release_tuning"] or v3["models_refitted_during_freeze"] or v3["predictions_recomputed"]:
        raise ValueError("Frozen experiment lifecycle changed")
    horizons = {}
    for key, minutes in (("early_10m", 10), ("mid_20m", 20)):
        old, result = v1["models"][key], v3["evaluation"][key]
        records = [{"name": "v1", "fit": None, "test": old["eligible_holdout_matches"],
                    "auc": old["metrics"]["roc_auc"], "accuracy": old["metrics"]["accuracy"],
                    "log_loss": old["calibration_metrics"]["log_loss"],
                    "brier": old["calibration_metrics"]["brier_score"],
                    "lower": old["roc_auc_interval"]["lower"], "upper": old["roc_auc_interval"]["upper"]}]
        for arm in ("baseline", "augmented"):
            model, fit = result["arms"][arm], v3["training_models"][key][arm]
            metric, ci = model["metrics"], model["intervals"]["roc_auc"]
            if model["fit_count"] != 0 or model["predict_proba_calls"] != 1:
                raise ValueError("Evaluation must not refit or repeat inference")
            records.append({"name": "v3 " + arm, "fit": fit["eligible_fit_matches"],
                            "test": result["eligible_evaluation_matches"], "auc": metric["roc_auc"],
                            "accuracy": metric["accuracy_at_0_5"], "log_loss": metric["log_loss"],
                            "brier": metric["brier_score"], "lower": ci["lower"], "upper": ci["upper"]})
        for row in records:
            if not all(math.isfinite(row[n]) for n in ("auc", "accuracy", "log_loss", "brier", "lower", "upper")):
                raise ValueError("Non-finite presentation metric")
            if not 0 <= row["lower"] <= row["auc"] <= row["upper"] <= 1:
                raise ValueError("Invalid AUC interval")
        deltas = result["paired_differences_augmented_minus_baseline"]
        for field, metric in (("roc_auc", "auc"), ("log_loss", "log_loss"), ("brier_score", "brier"), ("accuracy_at_0_5", "accuracy")):
            interval = deltas[field]
            actual = records[2][metric] - records[1][metric]
            if not math.isclose(actual, interval["estimate"], abs_tol=1e-12):
                raise ValueError("Paired difference does not match frozen arms")
            if not interval["lower"] <= interval["estimate"] <= interval["upper"]:
                raise ValueError("Invalid paired interval")
        horizons[key] = {"minutes": minutes, "records": records, "paired": deltas,
                         "evaluation_ids_sha256": result["evaluation_ids_sha256"]}
    return {"horizons": horizons, "sources": evidence["sources"], "assessment": v3["assessment"],
            "original": 2000, "additional": 1229, "combined": 3229,
            "dataset": v3["source_dataset"], "revision": v3["source_revision"],
            "raw_holdout_accessed": False, "real_predictions_recomputed": False}


def _text(value: str, x: float, y: float, *, size=16, color="#172b3a", weight=400, anchor="start") -> str:
    return f'<text x="{x:.2f}" y="{y:.2f}" font-family="Arial, sans-serif" font-size="{size}" fill="{color}" font-weight="{weight}" text-anchor="{anchor}">{escape(value)}</text>'


def _line(x1, y1, x2, y2, color="#dce4e8", width=1) -> str:
    return f'<line x1="{x1:.2f}" y1="{y1:.2f}" x2="{x2:.2f}" y2="{y2:.2f}" stroke="{color}" stroke-width="{width}"/>'


def _svg(title: str, description: str, body: list[str], height: int) -> str:
    return '\n'.join([f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1120 {height}" width="1120" height="{height}" role="img" aria-labelledby="title description">',
                      f'<title id="title">{escape(title)}</title>', f'<desc id="description">{escape(description)}</desc>',
                      f'<rect width="1120" height="{height}" fill="#ffffff"/>', *body, '</svg>']) + '\n'


def historical_chart(data: dict[str, Any]) -> str:
    scale = lambda n: 260 + (n - .70) / .24 * 600
    body = [_text("V1 and V3: historical final results", 36, 42, size=27, weight=700),
            _text("Different v1/v3 test cohorts. Compare the v3 arms to measure the added-data effect.", 36, 70, size=15, color="#536875")]
    for tick in (.70, .75, .80, .85, .90):
        x = scale(tick)
        body += [_line(x, 110, x, 540), _text(f"{tick:.2f}", x, 568, size=13, anchor="middle", color="#536875")]
    colors = ("#7b8794", "#346b9d", "#147d64")
    for index, horizon in enumerate(data["horizons"].values()):
        top = 130 + index * 235
        body.append(_text(f"{horizon['minutes']}-minute model", 36, top, size=19, weight=700))
        for n, row in enumerate(horizon["records"]):
            y, color = top + 40 + n * 52, colors[n]
            body += [_text(row["name"], 36, y + 4, color=color, weight=700),
                     _text(f"test n={row['test']}", 36, y + 22, size=12, color="#536875"),
                     _line(scale(row["lower"]), y, scale(row["upper"]), y, color, 5),
                     _line(scale(row["lower"]), y - 8, scale(row["lower"]), y + 8, color, 2),
                     _line(scale(row["upper"]), y - 8, scale(row["upper"]), y + 8, color, 2),
                     f'<circle cx="{scale(row["auc"]):.2f}" cy="{y}" r="6" fill="{color}"/>',
                     _text(f"{row['auc']:.4f}", 895, y + 4, size=18, color=color, weight=700),
                     _text(f"[{row['lower']:.4f}, {row['upper']:.4f}]", 895, y + 23, size=12, color="#536875")]
    body += [_text("ROC-AUC / higher is better", 560, 596, size=14, anchor="middle", color="#536875"),
             _text("Intervals: conditional 95% prediction bootstrap. Historical differences do not isolate data augmentation.", 36, 631, size=13, color="#536875")]
    return _svg("Historical v1 and v3 ROC-AUC", "V1 and v3 use different Europe test games. V3 baseline and augmented arms use identical games. All estimates and intervals come from frozen manifests.", body, 655)


def paired_chart(data: dict[str, Any]) -> str:
    scale = lambda n: 270 + (n + .002) / .011 * 590
    body = [_text("Does adding 1,229 games help?", 36, 42, size=27, weight=700),
            _text("V3 augmented minus retrained baseline / identical future-Europe evaluation cases", 36, 71, size=15, color="#536875")]
    for tick in (-.002, 0, .002, .004, .006, .008):
        x = scale(tick)
        body += [_line(x, 110, x, 347, "#172b3a" if tick == 0 else "#dce4e8", 2 if tick == 0 else 1),
                 _text(f"{tick:+.3f}", x, 374, size=13, color="#536875", anchor="middle")]
    for index, horizon in enumerate(data["horizons"].values()):
        y = 177 + index * 130
        delta = horizon["paired"]["roc_auc"]
        body += [_text(f"{horizon['minutes']} minutes", 36, y - 8, size=20, weight=700),
                 _text("Primary" if index == 0 else "Secondary", 36, y + 15, size=13, color="#536875"),
                 _text(f"same test n={horizon['records'][1]['test']}", 36, y + 35, size=13, color="#536875"),
                 _line(scale(delta["lower"]), y, scale(delta["upper"]), y, "#147d64", 6),
                 _line(scale(delta["lower"]), y - 10, scale(delta["lower"]), y + 10, "#147d64", 2),
                 _line(scale(delta["upper"]), y - 10, scale(delta["upper"]), y + 10, "#147d64", 2),
                 f'<circle cx="{scale(delta["estimate"]):.2f}" cy="{y}" r="7" fill="#147d64"/>',
                 _text(f"{delta['estimate']:+.6f}", 895, y - 7, size=20, color="#147d64", weight=700),
                 _text(f"[{delta['lower']:+.6f},", 895, y + 16, size=13, color="#536875"),
                 _text(f" {delta['upper']:+.6f}]", 895, y + 35, size=13, color="#536875")]
    body += [_text("Paired ROC-AUC difference / right of zero favors added data", 560, 410, size=14, anchor="middle", color="#536875"),
             _text("2,000 paired stratified bootstrap iterations. Small conditional gain; accuracy improvement is not established.", 36, 452, size=13, color="#536875"),
             _text("Intervals omit refit uncertainty and player-cluster dependence.", 36, 474, size=13, color="#536875")]
    return _svg("Paired v3 AUC gain from additional Americas data", "The preregistered 10-minute AUC difference is +0.003336, with 95% interval +0.000615 to +0.006002. The secondary 20-minute difference is +0.004162. Both intervals are above zero.", body, 495)


def write_charts(data: dict[str, Any], destination: Path, *, check=False) -> list[Path]:
    paths = []
    for name, content in zip(CHART_NAMES, (historical_chart(data), paired_chart(data))):
        path = destination / name
        if check:
            if not path.is_file() or path.read_text(encoding="utf-8") != content:
                raise ValueError("Generated visual is stale: " + name)
        else:
            destination.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8", newline="\n")
        paths.append(path)
    return paths


def review_html(data: dict[str, Any], *, source_links: dict[str, str], fixture: dict[str, Any] | None = None) -> str:
    tables = []
    for horizon in data["horizons"].values():
        rows = ''.join(f"<tr><th scope='row'>{escape(r['name'])}</th><td>{r['test']}</td><td>{r['auc']:.6f}</td><td>{r['accuracy']:.2%}</td><td>{r['log_loss']:.6f}</td><td>{r['brier']:.6f}</td></tr>" for r in horizon["records"])
        tables.append(f"<section><h3>{horizon['minutes']} minutes</h3><div class='table-scroll'><table><thead><tr><th>Model</th><th>Test games</th><th>AUC ↑</th><th>Accuracy ↑</th><th>Log loss ↓</th><th>Brier ↓</th></tr></thead><tbody>{rows}</tbody></table></div></section>")
    fixture_text = "Run the one-command demo to execute the bundled synthetic pipeline locally."
    if fixture is not None:
        fixture_text = f"Completed the bundled {fixture['matches']}-match synthetic fixture: feature extraction, chronological split, leakage checks, two fitted toy models and reports. Fixture scores test plumbing only; they are not the real v3 result."
    links = ' · '.join(f"<a href='{escape(path, quote=True)}'>{escape(version)} frozen manifest</a>" for version, path in source_links.items())
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>League analytics · evidence review</title><style>
:root{{color-scheme:light;--ink:#172b3a;--muted:#536875;--line:#dce4e8;--green:#147d64}}
*{{box-sizing:border-box}}body{{margin:0;background:#f5f7f7;color:var(--ink);font:16px/1.6 system-ui,sans-serif}}main{{max-width:1180px;margin:auto;padding:48px 24px 64px}}header{{max-width:850px;margin-bottom:32px}}.eyebrow{{font-size:12px;letter-spacing:.13em;text-transform:uppercase;font-weight:700;color:var(--green)}}h1{{font-size:clamp(30px,5vw,52px);line-height:1.12;letter-spacing:-.035em;margin:16px 0}}h2{{font-size:26px;margin:36px 0 12px}}h3{{font-size:18px;margin:20px 0 12px}}p{{max-width:900px}}.lede{{font-size:20px;color:var(--muted)}}a{{color:#245e89;text-underline-offset:3px}}nav{{display:flex;flex-wrap:wrap;gap:20px}}.stats{{display:grid;grid-template-columns:repeat(3,1fr);gap:1px;background:var(--line);border:1px solid var(--line);margin:28px 0}}.stats div{{padding:20px;background:white}}.stats strong{{display:block;font-size:30px;line-height:1.3}}.stats span{{font-size:14px;color:var(--muted)}}figure{{margin:20px 0;background:white;border:1px solid var(--line);padding:8px}}figure img{{display:block;width:100%;height:auto}}figcaption{{font-size:14px;color:var(--muted);padding:8px 16px 14px}}.table-scroll{{overflow:auto}}table{{width:100%;border-collapse:collapse;background:white;font-size:14px}}th,td{{padding:12px 14px;text-align:right;border-bottom:1px solid var(--line);white-space:nowrap}}th:first-child{{text-align:left}}thead th{{background:#eaf0f1}}.note{{padding:16px 20px;border-left:4px solid var(--green);background:#eaf4ef}}footer{{margin-top:40px;border-top:1px solid var(--line);padding-top:20px;color:var(--muted);font-size:13px}}@media(max-width:600px){{main{{padding:24px 14px}}.stats{{grid-template-columns:1fr}}.stats strong{{font-size:25px}}.lede{{font-size:18px}}}}
</style></head><body><main><header><div class="eyebrow">Time-aware ML · frozen evidence · 12 GB budget</div><h1>Does more match data<br>make a better prediction?</h1><p class="lede">2,000 original Americas games. 1,229 verified additions. One fair comparison on unseen future-Europe games.</p><nav aria-label="Report sections"><a href="#controlled">Controlled result</a><a href="#history">Historical comparison</a><a href="#demo">Local demo</a><a href="#limits">Limits</a></nav></header>
<div class="stats"><div><strong>3,229</strong><span>unique real source matches</span></div><div><strong>+0.003336</strong><span>paired 10-minute AUC gain</span></div><div><strong>12 GB</strong><span>total project memory budget</span></div></div>
<section id="controlled"><h2>A small, measured gain</h2><p>The retrained original-data baseline and augmented model share feature rules, preprocessing family, parameter grid, chronological validation and identical test cases. The preregistered primary 10-minute paired AUC interval is above zero. Log loss and Brier improve at both horizons; accuracy improvement is not established.</p><figure><img src="{CHART_NAMES[1]}" alt="Paired v3 AUC gains and 95 percent intervals for the 10 and 20 minute models"><figcaption>Prediction bootstrap conditional on the fitted models. The 20-minute result is secondary.</figcaption></figure></section>
<section id="history"><h2>Historical scores need context</h2><p>V1 and v3 trained on Americas and tested on later Europe games, using different test cohorts and evaluation designs. Historical score differences cannot isolate the effect of added data.</p><figure><img src="{CHART_NAMES[0]}" alt="Frozen v1 and v3 AUC scores with test counts and 95 percent intervals"><figcaption>Only the two v3 arms use exactly the same eligible evaluation games.</figcaption></figure>{''.join(tables)}</section>
<section id="demo"><h2>A reproducible local demonstration</h2><p class="note">{fixture_text}</p><p>No API key, downloaded match dataset, real model fitting or real holdout inference is needed. This page presents metrics read from checksum-pinned public JSON manifests.</p><p>{links}</p></section>
<section id="limits"><h2>What the evidence supports</h2><ul><li>A small improvement in ranking and probability quality on this future-Europe cohort.</li><li>10-minute and 20-minute predictions are separate decision points, not a continuously validated live forecast.</li><li>Intervals omit refit uncertainty and player-cluster dependence. Secondary metrics are supporting evidence.</li><li>Real-time data integration and prospective current-patch validation remain future work.</li></ul></section>
<footer>Generated locally from immutable result manifests. No analytics, external fonts, scripts or network requests. Memory limits concern project processes, not all physical RAM on the host.</footer></main></body></html>
"""


def export_review(root: Path = ROOT, *, check=False) -> dict[str, Any]:
    data = load_review_data(root)
    chart_dir = root / "reports/generated/portfolio-visuals"
    paths = write_charts(data, chart_dir, check=check)
    # The small standalone preview lives beside its own SVGs for offline viewing.
    preview = root / "docs/portfolio"
    links = {k: "../../" + v["path"] for k, v in data["sources"].items()}
    content = review_html(data, source_links=links)
    if check:
        if (preview / "index.html").read_text(encoding="utf-8") != content:
            raise ValueError("Standalone portfolio preview is stale")
    else:
        preview.mkdir(parents=True, exist_ok=True)
        (preview / "index.html").write_text(content, encoding="utf-8", newline="\n")
    for source in paths:
        target = preview / source.name
        if check:
            if target.read_bytes() != source.read_bytes():
                raise ValueError("Preview chart is stale")
        else:
            target.write_bytes(source.read_bytes())
    return {"status": "portfolio_review_verified" if check else "portfolio_review_exported",
            "charts": [p.relative_to(root).as_posix() for p in paths],
            "preview": "docs/portfolio/index.html", "real_predictions_recomputed": False}
