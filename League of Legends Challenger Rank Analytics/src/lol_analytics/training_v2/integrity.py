"""Fingerprints of the implementation and verification code used by a run."""
from .governance import PROJECT_ROOT, sha256_file


def code_fingerprints() -> dict[str, str]:
    paths = set((PROJECT_ROOT / "src/lol_analytics/training_v2").glob("*.py"))
    paths.update((PROJECT_ROOT / "tests").glob("test_training_v2*"))
    paths.update(path for path in (PROJECT_ROOT / "tests/fixtures").iterdir() if path.suffix.lower() in {".py", ".ps1", ".cs"})
    paths.update((PROJECT_ROOT / "scripts").glob("*training_v2*"))
    paths.update((PROJECT_ROOT / "scripts").glob("TrainingV2*.psm1"))
    paths.add(PROJECT_ROOT / "scripts/windows/V2MemoryJob.cs")
    return {path.relative_to(PROJECT_ROOT).as_posix(): sha256_file(path) for path in sorted(paths) if path.is_file()}
