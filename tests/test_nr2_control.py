"""NR-2, P4: the harness gives every registered defect on the code before the change. Apart from the other tests, because tools/nr2_mutants.py runs
those in a copy that has no results/."""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_the_code_before_the_change_has_the_defects():
    p = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "nr2_probe.py"), "--before"], capture_output=True, text=True, encoding="utf-8",
                       errors="replace")
    assert p.returncode == 1 and "VERDICT 5 of 5 as registered for the code before the change" in p.stdout, p.stdout[-800:] + p.stderr[-400:]
