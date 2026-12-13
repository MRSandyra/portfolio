"""Finalize stages 11 and 12 from finished artifacts, without reading prediction tables."""
import argparse
from lol_analytics.training_v2.stage12 import seal_stage11,freeze_stage12,seal_supervisor
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output")
    p.add_argument("--run")
    p.add_argument("--audit")
    p.add_argument("--protocol-tests")
    p.add_argument("--memory-tests")
    p.add_argument("--seal-supervisor")
    a=p.parse_args()
    if a.seal_supervisor:
        result=seal_supervisor(a.seal_supervisor)
    else:
        if not all((a.output,a.run,a.audit,a.protocol_tests,a.memory_tests)):p.error("All evidence paths are required")
        seal_stage11(a.run,a.audit,a.protocol_tests,a.memory_tests)
        result=freeze_stage12(a.output)
    print(result["status"])
