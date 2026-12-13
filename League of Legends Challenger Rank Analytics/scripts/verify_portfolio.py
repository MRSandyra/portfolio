"""Verify public portfolio files; optionally hash local real artifacts, never decode them."""
from __future__ import annotations

import argparse
import hashlib
from html.parser import HTMLParser
import importlib.util
import json
from pathlib import Path
import re
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = "data/manifests/portfolio-preparation-2026-12-13.json"


def digest(path):
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def bound(item):
    path = (ROOT / item["path"]).resolve()
    if not path.is_relative_to(ROOT):
        raise ValueError("Evidence path escaped the project")
    if digest(path) != item["sha256"]:
        raise ValueError("Evidence changed: " + item["path"])
    return path


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.targets = []

    def handle_starttag(self, tag, attributes):
        if tag in ("a", "img", "script", "link"):
            self.targets.extend(v for k, v in attributes if k in ("href", "src"))


def check_links(path):
    text = path.read_text(encoding="utf-8-sig")
    if path.suffix == ".html":
        parser = Links()
        parser.feed(text)
        targets = parser.targets
    else:
        targets = re.findall(r"\]\(([^)]+)\)", text)
    for target in targets:
        target = target.strip("<>")
        if re.match(r"^[a-z]+://", target) or target.startswith("mailto:"):
            continue
        name, _, anchor = target.partition("#")
        if name and not (path.parent / unquote(name)).exists():
            raise ValueError(f"Broken link in {path.name}: {target}")
        if not name and anchor and path.suffix == ".md":
            anchors = {re.sub(r"[^\w\- ]", "", h.lower()).replace(" ", "-") for h in re.findall(r"^#{1,6} (.+)$", text, re.M)}
            if unquote(anchor) not in anchors:
                raise ValueError("Broken README anchor: " + target)
    return len(targets)


def verify(local=False):
    value = json.loads((ROOT / MANIFEST).read_text(encoding="utf-8"))
    if value["status"] != "portfolio_ready" or not all(value["checks"].values()):
        raise ValueError("Portfolio acceptance is incomplete")
    checked = 0
    for item in value["preserved_repository_files"] + value["portfolio_files"] + [value["readme"], value["previous_readme"]]:
        bound(item)
        checked += 1
    previous = json.loads(bound(value["previous_documentation_update"]).read_text(encoding="utf-8-sig"))
    if previous["updated_readme"]["sha256"] != value["previous_readme"]["sha256"]:
        raise ValueError("README amendment chain is broken")
    frozen = json.loads((ROOT / "data/manifests/v3/completion.json").read_text(encoding="utf-8-sig"))
    for name, sha in frozen["code_fingerprints"].items():
        bound({"path": name, "sha256": sha})
    old_documentation = json.loads((ROOT / "data/manifests/v3/documentation-update.json").read_text(encoding="utf-8-sig"))
    # Both earlier live-README references are resolved to byte-identical archives.
    release_archive = ROOT / "reports/training-v3/documentation-history/README.before-comparison-2026-12-13.md"
    if digest(release_archive) != frozen["readme"]["sha256"] or digest(release_archive) != old_documentation["updated_readme"]["sha256"]:
        raise ValueError("Release-time README was not retained")
    for resource in value["resource_summaries"]:
        summary = json.loads(bound(resource).read_text(encoding="utf-8-sig"))
        if summary["status"] != "completed" or summary["root_exit_code"] != 0:
            raise ValueError("Resource-supervised check failed")
        if not summary["native_job_limit_verified"] or not summary["assigned_before_resume"] or summary["active_worker_processes_at_end"]:
            raise ValueError("Native limit or cleanup failed")
        if summary["worker_job_limit_bytes"] + summary["supervisor_reserve_bytes"] > 12_000_000_000 or max(summary["peak_total_private_bytes_sampled"], summary["peak_total_working_set_bytes_sampled"]) >= 12_000_000_000:
            raise ValueError("12 GB budget exceeded")
    checks = value["test_summary"]
    if checks["python_failed"] or checks["python_skipped"] or checks["native_failed"]:
        raise ValueError("Regression checks failed")
    links = sum(check_links(ROOT / name) for name in ("README.md", "docs/experiment-history.md", "docs/portfolio/index.html", "reports/portfolio/acceptance-2026-12-13.md"))
    spec = importlib.util.spec_from_file_location("portfolio_review", ROOT / "src/lol_analytics/portfolio_review.py")
    review = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(review)
    review.export_review(ROOT, check=True)
    if local:
        actual = {p.relative_to(ROOT).as_posix() for p in (ROOT / "data/raw").iterdir() if p.is_file()}
        expected = {item["path"] for item in value["preserved_raw_files"]}
        if actual != expected:
            raise ValueError("Raw dataset inventory changed")
        for item in value["preserved_raw_files"] + value["local_frozen_artifacts"]:
            bound(item)
            checked += 1
    dispatcher = value.get("repository_dispatcher")
    dispatcher_status = "standalone project; parent dispatcher not required"
    if dispatcher:
        path = ROOT.parent / dispatcher["path"]
        if path.exists():
            if digest(path) != dispatcher["sha256"]:
                raise ValueError("Parent-repository workflow changed")
            dispatcher_status = "verified"
    result = {"status": "portfolio_verified", "public_files_verified": checked,
              "frozen_code_files_verified": len(frozen["code_fingerprints"]),
              "links_verified": links, "python_tests": checks["python_passed"],
              "native_checks": checks["native_passed"], "local_artifacts_verified": local,
              "repository_dispatcher": dispatcher_status, "raw_rows_decoded": False,
              "real_models_refitted": False, "real_predictions_recomputed": False}
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local-artifacts", action="store_true")
    verify(parser.parse_args().local_artifacts)
