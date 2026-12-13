"""Portable evidence, no-network demo and publication safeguards."""
import json
from pathlib import Path
import shutil
import socket
from xml.etree import ElementTree

import pytest

from lol_analytics import portfolio_demo as demo
from lol_analytics import portfolio_review as review


@pytest.fixture
def public_copy(tmp_path):
    paths = [review.EVIDENCE, "data/manifests/final-results-v1.json", "data/manifests/v3/final-results-v3.json", "data/sample/events.jsonl"]
    for relative in paths:
        target = tmp_path / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(review.ROOT / relative, target)
    return tmp_path


def test_review_needs_only_public_manifests_and_preserves_paired_evidence(public_copy):
    data = review.load_review_data(public_copy)
    assert data["combined"] == 3229
    assert data["assessment"] == "established_conditional_early_auc_improvement"
    assert data["horizons"]["early_10m"]["paired"]["roc_auc"]["lower"] > 0
    assert data["horizons"]["mid_20m"]["records"][1]["test"] == 630
    assert data["horizons"]["mid_20m"]["records"][2]["test"] == 630
    assert not (public_copy / "data/raw").exists()
    assert not (public_copy / "artifacts").exists()


def test_frozen_manifest_byte_tampering_is_rejected(public_copy):
    source = public_copy / "data/manifests/v3/final-results-v3.json"
    source.write_text(source.read_text() + " ")
    with pytest.raises(ValueError, match="checksum"):
        review.load_review_data(public_copy)


@pytest.mark.parametrize("kind", ["status", "release", "delta", "counts", "nonfinite"])
def test_semantically_invalid_evidence_is_rejected_even_with_matching_pin(public_copy, kind):
    source = public_copy / "data/manifests/v3/final-results-v3.json"
    value = json.loads(source.read_text())
    if kind == "status":
        value["status"] = "started"
    elif kind == "release":
        value["release_count"] = 2
    elif kind == "delta":
        value["evaluation"]["early_10m"]["paired_differences_augmented_minus_baseline"]["roc_auc"]["estimate"] = .1
    elif kind == "counts":
        value["original_matches"] = 1999
    else:
        value["evaluation"]["early_10m"]["arms"]["augmented"]["metrics"]["roc_auc"] = float("nan")
    source.write_text(json.dumps(value))
    pin = public_copy / review.EVIDENCE
    evidence = json.loads(pin.read_text())
    evidence["sources"]["v3"]["sha256"] = review.sha256(source)
    pin.write_text(json.dumps(evidence))
    with pytest.raises(ValueError):
        review.load_review_data(public_copy)


def test_svg_and_offline_preview_are_deterministic_and_label_cohort_limits(public_copy):
    result = review.export_review(public_copy)
    assert result["real_predictions_recomputed"] is False
    assert review.export_review(public_copy, check=True)["status"] == "portfolio_review_verified"
    for name in review.CHART_NAMES:
        path = public_copy / "docs/portfolio" / name
        svg = ElementTree.parse(path).getroot()
        assert svg.tag.endswith("svg")
        assert len(path.read_bytes()) < 25_000
    html = (public_copy / "docs/portfolio/index.html").read_text()
    assert "different test cohorts" in html
    assert "accuracy improvement is not established" in html
    assert "plumbing only" not in html  # Static preview has no executed fixture result.
    assert "<script" not in html and "https://" not in html
    chart = public_copy / result["charts"][0]
    chart.write_text(chart.read_text() + " ")
    with pytest.raises(ValueError, match="stale"):
        review.export_review(public_copy, check=True)


def test_demo_runs_from_public_checkout_with_network_disabled(public_copy, monkeypatch):
    def no_network(*args, **kwargs):
        raise AssertionError("Demo attempted network access")
    monkeypatch.setattr(socket, "getaddrinfo", no_network)
    monkeypatch.setattr(socket.socket, "connect", no_network)
    output = public_copy / "artifacts/portfolio-demo/offline-smoke"
    summary = demo.run_demo(output, public_copy)
    assert summary["status"] == "portfolio_demo_complete"
    assert summary["synthetic_matches"] == 12
    assert summary["real_source_matches"] == 3229
    assert summary["io_guard_denials"] == 0
    assert not summary["real_training_performed"] and not summary["raw_holdout_accessed"]
    for horizon in (10, 20):
        assert (output / f"synthetic/model_{horizon}m.joblib").is_file()
    assert "Fixture scores test plumbing only" in (output / "site/index.html").read_text()
    with pytest.raises(FileExistsError):
        demo.run_demo(output, public_copy)


@pytest.mark.parametrize("event,args", [
    ("socket.connect", (None, ("example.invalid", 443))),
    ("socket.getaddrinfo", ("example.invalid", 443)),
    ("subprocess.Popen", ("python",)),
    ("os.fork", ()),
])
def test_demo_guard_rejects_network_and_unbudgeted_children(public_copy, event, args):
    guard = demo.DemoIOGuard(public_copy, public_copy / "artifacts/portfolio-demo/synthetic")
    guard.active = True
    with pytest.raises(PermissionError):
        guard.check(event, args)


@pytest.mark.parametrize("relative", ["data/raw/events.parquet", "artifacts/final-models-2000/model.joblib", "artifacts/training-v3/model.joblib"])
def test_demo_guard_rejects_real_payloads_before_open(public_copy, relative):
    guard = demo.DemoIOGuard(public_copy, public_copy / "artifacts/portfolio-demo/synthetic")
    guard.active = True
    with pytest.raises(PermissionError):
        guard.check("open", (str(public_copy / relative), "r", 0))


def test_demo_output_cannot_target_sources(public_copy):
    with pytest.raises(ValueError, match="fresh child"):
        demo.run_demo(public_copy / "data/manifests", public_copy)


def test_memory_limit_fails_closed_on_unsupported_platform(monkeypatch):
    monkeypatch.setattr(demo.sys, "platform", "unsupported-test-platform")
    with pytest.raises(RuntimeError, match="enforced demo"):
        demo.establish_memory_limit()
