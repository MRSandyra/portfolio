"""Whole-project regression audit with separate fingerprints for v3."""
import uuid
from xml.etree import ElementTree as ET
from .common import *

def run_tests(root):
    import pytest
    root=output_path(root);directory=root/("tests-"+uuid.uuid4().hex);directory.mkdir()
    guard=Audit();guard.install();code=fingerprints()
    result=int(pytest.main(["tests","-q","--tb=short","--basetemp",str(directory/"temp"),
        "-o","cache_dir="+str(directory/"cache"),"--junitxml",str(directory/"junit.xml")]))
    cases=list(ET.parse(directory/"junit.xml").iter("testcase"))
    failures=sum(1 for c in cases if c.find("failure") is not None or c.find("error") is not None)
    skipped=sum(1 for c in cases if c.find("skipped") is not None)
    value=dict(status="passed" if result==0 and not failures and not skipped and guard.violation_count==0 and code==fingerprints() else "failed",
        pytest_exit_code=result,test_count=len(cases),failed=failures,skipped=skipped,
        test_cases=[c.attrib["name"] for c in cases],junit=record(directory/"junit.xml"),
        io_audit=guard.report(),code_fingerprints=code,synthetic_tests_only=True)
    destination=root/("post-release-tests-"+uuid.uuid4().hex+".json") if (root/"training.json").exists() else root/"tests.json"
    atomic_json(destination,value)
    print(json.dumps(dict(status=value["status"],tests=len(cases),failed=failures,skipped=skipped)),flush=True)
    if value["status"]!="passed":raise SystemExit(result or 1)
