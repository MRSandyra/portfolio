"""Linux bootstrap: establish thread and address-space limits before package import."""
from pathlib import Path
import os
import sys

if not sys.platform.startswith("linux"):
    raise SystemExit("Windows: pwsh -File scripts/run_portfolio_demo.ps1")

import resource

for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[name] = "1"
sys.dont_write_bytecode = True
limit = 11_000_000_000
hard = resource.getrlimit(resource.RLIMIT_AS)[1]
if hard != resource.RLIM_INFINITY:
    limit = min(limit, hard)
resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lol_analytics.portfolio_demo import main

raise SystemExit(main())
