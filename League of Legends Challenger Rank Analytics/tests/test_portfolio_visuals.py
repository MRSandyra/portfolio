import json
from pathlib import Path
from xml.etree import ElementTree

import pytest

from lol_analytics.portfolio_visuals import (
    load_frozen_visual_data,
    write_portfolio_visuals,
)


FINAL_RESULTS = Path("data/manifests/final-results-v1.json")


def test_visual_data_matches_frozen_final_results() -> None:
    data = load_frozen_visual_data(FINAL_RESULTS)

    assert data["status"] == "final_holdout_consumed"
    assert data["release_count"] == 1
    assert data["early_10m"] == {
        "horizon_minutes": 10,
        "eligible_matches": 498,
        "roc_auc": pytest.approx(0.784394416202695),
        "auc_lower": pytest.approx(0.7424344387960946),
        "auc_upper": pytest.approx(0.8226769143871541),
        "brier_score": pytest.approx(0.18965271880951273),
        "log_loss": pytest.approx(0.5573699816500638),
        "ece": pytest.approx(0.05376432466414793),
    }
    assert data["mid_20m"]["horizon_minutes"] == 20
    assert data["mid_20m"]["roc_auc"] == pytest.approx(0.8666503247947053)
    assert data["paired"]["matches"] == 404
    assert data["paired"]["delta"] == pytest.approx(0.14487069493810523)


def test_visual_generation_writes_valid_small_svg_files(tmp_path: Path) -> None:
    summary = write_portfolio_visuals(FINAL_RESULTS, tmp_path)

    assert summary["raw_holdout_accessed"] is False
    assert summary["predictions_recomputed"] is False
    assert set(summary["artifacts"]) == {
        "final_holdout_auc.svg",
        "final_holdout_probability_quality.svg",
        "final_holdout_paired_horizons.svg",
    }
    for name, record in summary["artifacts"].items():
        path = Path(record["path"])
        assert path.is_file()
        assert 500 < record["bytes"] < 100_000
        root = ElementTree.parse(path).getroot()
        assert root.tag.endswith("svg")
        content = path.read_text(encoding="utf-8")
        if name == "final_holdout_auc.svg":
            assert "0.7844" in content or "0.784" in content
            assert "0.8667" in content or "0.867" in content
        if name == "final_holdout_paired_horizons.svg":
            assert "0.7218" in content or "0.722" in content
            assert "0.8667" in content or "0.867" in content


def test_visual_generation_rejects_nonfinal_manifest(tmp_path: Path) -> None:
    changed = json.loads(FINAL_RESULTS.read_text(encoding="utf-8"))
    changed["status"] = "ready_for_one_time_holdout_release"
    path = tmp_path / "not-final.json"
    path.write_text(json.dumps(changed), encoding="utf-8")

    with pytest.raises(ValueError, match="final_holdout_consumed"):
        write_portfolio_visuals(path, tmp_path / "visuals")
