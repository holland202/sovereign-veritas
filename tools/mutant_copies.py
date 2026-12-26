"""Shared by tools/sq2_mutants.py and tools/x9_mutants.py: run something in a temporary copy of the repository with a few lines changed.

A mutant is a list of (file in sovereign_veritas/, old text, new text). The old text must occur exactly once, otherwise the mutant was
NOT APPLIED and nothing is concluded from it. The unchanged copy is run first: if that fails, KILLED would mean nothing."""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def in_copy(edits, command, tests=(), replace=()):
    """(exit code, output) of `python <command>` in the changed copy. `replace`: (file, path of the text to start from)."""
    with tempfile.TemporaryDirectory(prefix="mutant-") as d:
        for name in ("sovereign_veritas", "tools"):
            shutil.copytree(os.path.join(ROOT, name), os.path.join(d, name), ignore=shutil.ignore_patterns("__pycache__", "accel"))
        os.mkdir(os.path.join(d, "tests"))
        for test in tests:
            shutil.copy(os.path.join(ROOT, "tests", test), os.path.join(d, "tests", test))
        for name, source in replace:
            shutil.copy(source, os.path.join(d, "sovereign_veritas", name))
        for name, old, new in edits:
            path = os.path.join(d, "sovereign_veritas", name)
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
            if text.count(old) != 1:
                return 2, f"NOT APPLIED: {name}: the text occurs {text.count(old)} times: {old[:70]!r}"
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text.replace(old, new))
        try:
            p = subprocess.run([sys.executable, *command], cwd=d, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300,
                               env={**os.environ, "PYTHONPATH": d, "PYTHONDONTWRITEBYTECODE": "1"})
        except subprocess.TimeoutExpired:
            return 2, "HUNG"
    return p.returncode, p.stdout + p.stderr


def check(mutants, tests):
    """Print one line per mutant. 0 if every one makes a test fail, 1 if one survives, 2 if something could not be run."""
    command = ["-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", *(os.path.join("tests", t) for t in tests)]
    code, out = in_copy([], command, tests)
    if code != 0:
        print(f"COULD NOT RUN: the unchanged copy fails, so KILLED would mean nothing\n{out[-800:]}")
        return 2
    with ThreadPoolExecutor(4) as pool:
        results = dict(zip(mutants, pool.map(lambda edits: in_copy(edits, command, tests), mutants.values())))
    verdicts = {}
    for name, (code, out) in results.items():
        by = re.search(r"^FAILED \S+?::(.+?)(?: - |$)", out, re.M)
        verdicts[name] = "KILLED" if code == 1 and by else "SURVIVED" if code == 0 else "ERROR"
        print(f"  {name:<60} {verdicts[name]:<9} {by.group(1)[:90] if by else out.strip()[-150:]}")
    killed = sum(v == "KILLED" for v in verdicts.values())
    print(f"VERDICT {killed} of {len(verdicts)} killed")
    return 0 if killed == len(verdicts) else 2 if "ERROR" in verdicts.values() else 1
