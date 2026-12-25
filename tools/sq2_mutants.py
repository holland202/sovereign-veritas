#!/usr/bin/env python3
"""SQ-2: can its tests fail? (docs/SQ2_PREREG.md, S10 and the rival)

  python tools/sq2_mutants.py           each change to the reservation stores, reverted alone, must make tests/test_sq2_reservation_store.py fail
  python tools/sq2_mutants.py --rival   "require the token, and nothing else", applied to the store before SQ-2: is SQ-1's T1 still open?

Works on temporary copies. Exit: 0 every mutant killed / the rival as registered | 1 not so | 2 could not run
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEST = os.path.join("tests", "test_sq2_reservation_store.py")
OLD_STORE = os.path.join(ROOT, "results", "nr1", "before", "idempotency.py")  # the file as it was at d8022ed
SYNC = "_fsync_dir(self._dir)"
MUTANTS = {
    "1 COMPLETED is not final": [(' or entry.get("state") == COMPLETED or (', " or (")],
    "2 a move creates an entry (file store)": [("entry = self._read(key) if self._path(key).exists() else None", "entry = self._read(key)")],
    "2 no error for a key nobody reserved": [("    if entry is None and token is None:\n", "    if False:\n")],
    "3 a claim is not synced": [(f"            {SYNC}  # SQ-2 (SQ-1 D2)", "            pass  # SQ-2 (SQ-1 D2)")],
    "3 a change of state is not synced": [(f"        os.replace(tmp, path)\n        {SYNC}\n", "        os.replace(tmp, path)\n")],
    "3 a release is not synced": [(f'.released-{{time.time_ns()}}.json"))\n            {SYNC}\n', '.released-{time.time_ns()}.json"))\n')],
    "3 a new directory is not synced": [("            _fsync_dir(d.parent)\n", "            pass\n")],
    "4 every Windows error is retried": [("            if exc.errno not in (errno.EACCES, errno.EDEADLK):\n", "            if False:\n")],
    "4 no Windows error is retried": [("            if exc.errno not in (errno.EACCES, errno.EDEADLK):\n", "            if True:\n")],
    "5 any state is accepted": [('entry.get("state") in STATES', '"state" in entry')],
    "5 any lease is accepted": [('            if entry["state"] != IN_FLIGHT or (', "            if True or (")],
    "5 nesting is not damage": [("except (OSError, ValueError, RecursionError):", "except (OSError, ValueError):")],
    "6 a move without a token is not marked": [('**({"token_shown": False} if token is None else {})', "**{}")],
}
# The rival edits the OLD store: a missing token counts as a wrong one, and nothing else changes.
RIVAL = [("            if token is not None and (entry is None or entry.get(\"token\") != token):", "            if entry is None or entry.get(\"token\") != token:"),
         ("        if token is not None:\n            exists", "        if True:\n            exists")]
SHOW = ("import json, sys, tempfile; sys.path.insert(0, 'tools'); import sq1_sequence_fuzz as s; "
        "d = tempfile.mkdtemp(); print(json.dumps({k: s.transitions(k, d) for k in ('memory', 'file')}))")


def in_copy(edits, command, store=None):
    with tempfile.TemporaryDirectory(prefix="sq2-") as d:
        for name in ("sovereign_veritas", "tools"):
            shutil.copytree(os.path.join(ROOT, name), os.path.join(d, name), ignore=shutil.ignore_patterns("__pycache__", "accel"))
        os.mkdir(os.path.join(d, "tests"))
        shutil.copy(os.path.join(ROOT, TEST), os.path.join(d, TEST))
        path = os.path.join(d, "sovereign_veritas", "idempotency.py")
        with open(store or path, encoding="utf-8") as fh:
            text = fh.read()
        for old, new in edits:
            if text.count(old) != 1:
                return 2, f"NOT APPLIED: the text occurs {text.count(old)} times: {old[:60]!r}"
            text = text.replace(old, new)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        p = subprocess.run([sys.executable, *command], cwd=d, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300,
                           env={**os.environ, "PYTHONPATH": d, "PYTHONDONTWRITEBYTECODE": "1"})
    return p.returncode, p.stdout + p.stderr


def rival():
    code, out = in_copy(RIVAL, ["-c", SHOW], OLD_STORE)
    if code != 0:
        print(f"COULD NOT RUN: {out[-600:]}")
        return 2
    seen = json.loads(out)
    for kind, cases in seen.items():
        print(f"  {kind:<7} " + "  ".join(f"{k}={v}" for k, v in sorted(cases.items())))
    still_open = all(seen[k]["T1"][-1] == 2 for k in seen)
    print(f"VERDICT rival {'as registered: T1 still gives 2 effects' if still_open else 'NOT as registered'}")
    return 0 if still_open else 1


def main():
    if sys.argv[1:] == ["--rival"]:
        return rival()
    pytest = ["-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", TEST]
    code, out = in_copy([], pytest)
    if code != 0:
        print(f"COULD NOT RUN: the unchanged copy fails, so KILLED would mean nothing\n{out[-800:]}")
        return 2
    with ThreadPoolExecutor(4) as pool:
        results = dict(zip(MUTANTS, pool.map(lambda edits: in_copy(edits, pytest), MUTANTS.values())))
    for name, (code, out) in results.items():
        by = re.search(r"^FAILED \S+::(\S+)", out, re.M)
        print(f"  {name:<42} {'KILLED' if code == 1 and by else 'SURVIVED' if code == 0 else 'ERROR'}  {by.group(1) if by else out[-120:].strip()}")
    alive = [n for n, (code, out) in results.items() if code != 1 or "FAILED" not in out]
    print(f"VERDICT {len(results) - len(alive)} of {len(results)} killed")
    return 0 if not alive else 1


if __name__ == "__main__":
    sys.exit(main())
