#!/usr/bin/env python3
"""SQ-2: can its tests fail? (docs/SQ2_PREREG.md, S10 and the rival)

  python tools/sq2_mutants.py           each change to the reservation stores, reverted alone, must make tests/test_sq2_reservation_store.py fail
  python tools/sq2_mutants.py --rival   "require the token, and nothing else", applied to the store before SQ-2: is SQ-1's T1 still open?

Works on temporary copies. Exit: 0 every mutant killed / the rival as registered | 1 not so | 2 could not run
"""
import json
import os
import sys

from mutant_copies import ROOT, check, in_copy

TESTS = ["test_sq2_reservation_store.py"]
STORE = "idempotency.py"
OLD_STORE = os.path.join(ROOT, "results", "nr1", "before", STORE)  # the file as it was at d8022ed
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


def rival():
    code, out = in_copy([(STORE, *edit) for edit in RIVAL], ["-c", SHOW], replace=[(STORE, OLD_STORE)])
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
    return check({name: [(STORE, *edit) for edit in edits] for name, edits in MUTANTS.items()}, TESTS)


if __name__ == "__main__":
    sys.exit(main())
