"""Controlled Americas data augmentation phases."""
import argparse
from .common import output_path
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--phase",required=True)
    p.add_argument("--output",required=True)
    p.add_argument("--control")
    a=p.parse_args();root=output_path(a.output)
    if a.phase=="bootstrap":
        from .bootstrap import bootstrap
        bootstrap(root)
    elif a.phase in ("index","enroll"):
        from .source import index_sources,enroll
        if a.phase=="index":index_sources(root,a.control)
        else:enroll(root)
    elif a.phase=="prepare":
        from .pipeline import prepare_features
        prepare_features(root,control=a.control)
    elif a.phase=="tests":
        from .tests import run_tests
        run_tests(root)
    elif a.phase in ("train","release"):
        from .experiment import train,release
        (train if a.phase=="train" else release)(root,a.control)
    elif a.phase in ("audit","seal","verify"):
        from .audit import audit,seal,verify_current
        {"audit":audit,"seal":seal,"verify":verify_current}[a.phase](root)
    else:raise ValueError("Unknown phase: "+a.phase)
if __name__=="__main__":main()
