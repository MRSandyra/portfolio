"""One-command, bounded-memory demo using only the committed synthetic fixture."""
from __future__ import annotations

import argparse
import contextlib
import ctypes
import json
import os
from pathlib import Path
import sys

from .portfolio_review import ROOT, load_review_data, review_html, sha256, write_charts, export_review

WORKER_BYTES = 11_000_000_000
TOTAL_BYTES = 12_000_000_000
THREAD_ENV = ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS")


def establish_memory_limit() -> dict:
    """Fail closed before importing numerical libraries or fitting toy models."""
    for key in THREAD_ENV:
        os.environ[key] = "1"
    sys.dont_write_bytecode = True
    if sys.platform == "win32":
        from ctypes import wintypes
        import time
        # In nested jobs QueryInformationJobObject(NULL) can refer to an outer
        # host job. The supervisor verifies the exact private job before resume
        # and supplies a nonce-bound record; also verify actual job membership.
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.GetCurrentProcess.restype = wintypes.HANDLE
        kernel.IsProcessInJob.argtypes = [wintypes.HANDLE, wintypes.HANDLE, ctypes.POINTER(wintypes.BOOL)]
        kernel.IsProcessInJob.restype = wintypes.BOOL
        member = wintypes.BOOL()
        valid = kernel.IsProcessInJob(kernel.GetCurrentProcess(), None, ctypes.byref(member))
        evidence = os.environ.get("LOL_PORTFOLIO_JOB_EVIDENCE")
        nonce = os.environ.get("LOL_PORTFOLIO_JOB_NONCE")
        if not valid or not member.value or not evidence or not nonce:
            raise RuntimeError("Run Windows demo with: pwsh -File scripts/run_portfolio_demo.ps1")
        path = Path(evidence)
        for _ in range(40):
            if path.is_file():
                break
            time.sleep(.05)
        limit = json.loads(path.read_text(encoding="utf-8-sig"))
        if limit["nonce"] != nonce or not limit["assigned_before_resume"] or not 0 < limit["worker_job_limit_bytes"] <= WORKER_BYTES:
            raise RuntimeError("Native job evidence is invalid")
        return {"mechanism": "Windows Job Object", "worker_limit_bytes": limit["worker_job_limit_bytes"],
                "worker_and_descendants_limited": True, "total_budget_bytes": TOTAL_BYTES}
    if not sys.platform.startswith("linux"):
        raise RuntimeError("The enforced demo supports Windows PowerShell 7 or Linux")
    import resource
    previous = resource.getrlimit(resource.RLIMIT_AS)[1]
    limit = WORKER_BYTES if previous == resource.RLIM_INFINITY else min(previous, WORKER_BYTES)
    resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
    return {"mechanism": "Linux RLIMIT_AS; one process; child launches blocked during demo",
            "worker_limit_bytes": limit, "worker_and_descendants_limited": False,
            "total_budget_bytes": TOTAL_BYTES}


class DemoIOGuard:
    """Diagnostic guard: deny network, real artifacts and writes outside demo output."""
    def __init__(self, root: Path, output: Path):
        self.root, self.output = root.resolve(), output.resolve()
        self.active = False
        self.denials = 0

    def check(self, event, args):
        if not self.active:
            return
        if event in ("socket.connect", "socket.getaddrinfo", "subprocess.Popen", "os.fork", "os.posix_spawn"):
            self.denials += 1
            raise PermissionError("Demo refuses networking and child processes")
        if event != "open" or not isinstance(args[0], (str, bytes, os.PathLike)):
            return
        path = Path(os.fsdecode(args[0])).resolve()
        if path.is_relative_to(self.root / "data/raw") or (path.is_relative_to(self.root / "artifacts") and not path.is_relative_to(self.output)):
            self.denials += 1
            raise PermissionError("Demo refuses real datasets and existing training artifacts")
        mode, flags = args[1], args[2]
        writing = isinstance(mode, str) and any(v in mode for v in "wax+")
        writing = writing or isinstance(flags, int) and bool(flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC))
        if writing and path.is_relative_to(self.root) and not path.is_relative_to(self.output):
            self.denials += 1
            raise PermissionError("Demo only writes its fresh output directory")

    @contextlib.contextmanager
    def installed(self):
        sys.addaudithook(self.check)
        self.active = True
        try:
            yield self
        finally:
            self.active = False


def run_demo(output: Path, root: Path = ROOT) -> dict:
    """The synthetic case study is separate from all displayed real-world scores."""
    output = output.resolve()
    allowed = root.resolve() / "artifacts/portfolio-demo"
    if not output.is_relative_to(allowed) or output == allowed:
        raise ValueError("Demo output must be a fresh child of artifacts/portfolio-demo")
    output.mkdir(parents=True, exist_ok=False)
    data = load_review_data(root)
    source = root / "data/sample/events.jsonl"
    fixture_sha = sha256(source)
    guard = DemoIOGuard(root, output)
    with guard.installed():
        # Imported only after the process memory limit has been established.
        from .pipeline import run_case_study
        fixture = run_case_study(source, output / "synthetic")
        site = output / "site"
        write_charts(data, site)
        links = {k: os.path.relpath(root / v["path"], site).replace(os.sep, "/") for k, v in data["sources"].items()}
        (site / "index.html").write_text(review_html(data, source_links=links, fixture=fixture), encoding="utf-8", newline="\n")
        if sha256(source) != fixture_sha:
            raise ValueError("The committed synthetic fixture changed during the demo")
        for model in fixture["models"].values():
            if not model["leakage_audit"]["passed"]:
                raise ValueError("Synthetic leakage check failed")
        summary = {"schema_version": 1, "status": "portfolio_demo_complete", "synthetic_matches": fixture["matches"],
                   "synthetic_training_only": True, "real_training_performed": False,
                   "real_predictions_recomputed": False, "raw_holdout_accessed": False,
                   "network_requested": False, "io_guard_denials": guard.denials,
                   "fixture_sha256": fixture_sha, "real_source_matches": data["combined"],
                   "frozen_sources": data["sources"], "site": "site/index.html",
                   "fixture_report": "synthetic/report.md"}
        (output / "demo-summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--export-review", action="store_true", help="Regenerate the small committed SVG/HTML review")
    parser.add_argument("--check-review", action="store_true", help="Check generated SVG/HTML against frozen manifests")
    args = parser.parse_args(argv)
    if args.export_review and args.check_review:
        parser.error("Choose export or check")
    limit = establish_memory_limit()
    if args.export_review or args.check_review:
        result = export_review(check=args.check_review)
    else:
        import uuid
        output = args.output or ROOT / "artifacts/portfolio-demo" / uuid.uuid4().hex
        result = run_demo(output)
        result["open"] = str(output.resolve() / result["site"])
        (output / "memory-limit.json").write_text(json.dumps(limit, indent=2) + "\n", encoding="utf-8")
    if sys.platform.startswith("linux"):
        import resource
        limit["peak_rss_bytes"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024
    print(json.dumps(dict(result, memory=limit), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
