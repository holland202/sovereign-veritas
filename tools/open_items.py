#!/usr/bin/env python3
"""open_items.py - re-measure the open items of docs/PRODUCTION_GAP_ANALYSIS.md on this commit.

  python tools/open_items.py       # one line per item: STILL OPEN or CLOSED, with what was seen. Exit 0 iff every probe ran

It exists so that a report does not copy an old status. An item is CLOSED only if the unsafe behaviour was looked for and did not
happen; a probe that cannot run says COULD NOT LOOK and the exit code is 2. The control rows show that each kind of probe can give
the other answer. Self-tested; same author as the code it probes. Stdlib only.
"""
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CAP = 16 * 1024 * 1024
rows, failed = [], []


def run(*args, home=None):
    env = {**os.environ, **({"HOME": home} if home else {})}  # make_package.py writes its package to the home directory
    p = subprocess.run([sys.executable, *args], cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
    return p.returncode, p.stdout + p.stderr


def item(name, probe):
    try:
        state, seen = probe()
    except Exception as exc:  # a probe that breaks must not look like an answer
        failed.append(name)
        state, seen = "COULD NOT LOOK", f"{type(exc).__name__}: {exc}"
    rows.append((name, state, seen))


def package(tmp, *flags):
    before = set(os.listdir(tmp))
    code, out = run("tools/make_package.py", "--rounds", "50", *flags, home=tmp)
    made = [f for f in os.listdir(tmp) if f not in before and f.startswith("sv_package_") and f.endswith(".json")]
    if len(made) != 1:
        raise RuntimeError(f"make_package exit {code}, {len(made)} package(s): {out.strip()[-160:]}")
    path = os.path.join(tmp, made[0])
    return path, json.load(open(path, encoding="utf-8"))


def find(value, key):
    """Every value stored under `key`, anywhere in a JSON value."""
    if isinstance(value, dict):
        for k, v in value.items():
            if k == key:
                yield v
            yield from find(v, key)
    elif isinstance(value, list):
        for v in value:
            yield from find(v, key)


def defaults(tmp, flags):
    def probe():
        path, pkg = package(tmp, "--thermal-status", "normal", *flags)
        states = next(iter(find(pkg, "evidence_states")))
        decision = next(d for d in find(pkg, "decision") if isinstance(d, str))
        code, out = run("tools/verify_package.py", path)
        verdict = re.findall(r"VERDICT\s+(\S+)", out)[-1]
        defaulted = sorted(k for k, v in states.items() if v == "DEFAULTED")
        return ("STILL OPEN" if decision == "ALLOW" and defaulted else "CLOSED",
                f"decision {decision}, defaulted {defaulted or 'none'}, verifier {verdict} (exit {code})")
    return probe


def oversize(tmp):
    path = os.path.join(tmp, "big.json")
    with open(path, "wb") as fh:
        fh.write(b'{"x":"' + b"A" * (CAP + 1) + b'"}')
    code, out = run("tools/verify_package.py", path)
    refused = code == 2 and "exceeds the verifier limit" in out
    return "CLOSED" if refused else "STILL OPEN", f"exit {code}: {out.strip().splitlines()[-1][:110]}"


def witness_log(tmp):
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import verify_package as vp
    path, n, size = os.path.join(tmp, "log.txt"), 0, 0
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        size += fh.write(vp.WITNESS_HEADER + "\n")
        while size <= CAP:
            n += 1
            size += fh.write(f"{n} {n:064x}\n")
    try:
        entries = vp.read_witness_log(path)
    except vp.WitnessUnreadable as exc:
        if not re.search(r"exceeds|limit|too large", str(exc)):
            raise  # refused for another reason: the probe's log is wrong, which says nothing about a size limit
        return "CLOSED", str(exc)[:110]
    if len(entries) != n:
        raise RuntimeError(f"{len(entries)} of {n} entries read")
    return "STILL OPEN", f"a log of {size} bytes ({n} entries) was read whole"


def revocation(_tmp):
    src = open(os.path.join(ROOT, "tools", "verify_package.py"), encoding="utf-8").read()
    options = sorted(set(re.findall(r'"(--[a-z-]+)"', src)))
    if "--allowed-signers" not in options:
        raise RuntimeError(f"the verifier's options were not found in its source: {options}")
    has = [o for o in options if re.search(r"revo|krl", o)]
    return "CLOSED" if has else "STILL OPEN", f"options: {' '.join(options)}"


def record_gap(tmp):
    code, out = run("tools/ex1_campaign.py")
    lines = [ln.strip() for ln in out.splitlines() if "ledger_records=" in ln]
    if not lines:
        raise RuntimeError(f"no X3 line in the campaign (exit {code})")
    gap = [ln for ln in lines if re.search(r"effects=1 ledger_records=0", ln)]
    return "STILL OPEN" if gap else "CLOSED", f"{len(gap)} of {len(lines)} crash cases: an effect and no ledger record"


CRASH = """
import os, sys
from pathlib import Path
sys.path[:0] = [sys.argv[1], os.path.join(sys.argv[1], "tests")]
from test_x9_joined import Executor, Place, run
run(Place(Path(sys.argv[2])).workflow(Executor(lambda: os._exit(9))))
"""


def joined(tmp):
    """Not whether workflow.py mentions the journal (the first version of this probe asked only that), but what happens: a run with the
    journal dies right after its effect, and a new process recovers."""
    sys.path[:0] = [ROOT, os.path.join(ROOT, "tests")]
    from test_x9_joined import Place
    place = Place(pathlib.Path(tmp) / "x9")
    p = subprocess.run([sys.executable, "-c", CRASH, ROOT, str(tmp) + "/x9"], capture_output=True, text=True)
    if p.returncode != 9:
        raise RuntimeError(f"the crash did not happen: exit {p.returncode} {p.stderr[-200:]}")
    before, recovered = len(place.records()), len(place.workflow().recover())
    ok = (before, recovered, len(place.records())) == (0, 1, 1)
    return "CLOSED" if ok else "STILL OPEN", f"with a journal: records before recover() {before}, written by it {recovered}. Optional: only with journal=..."


def cut_back(tmp):
    """T35 through the workflow: a finished journal is deleted, and the key is tried again."""
    sys.path[:0] = [ROOT, os.path.join(ROOT, "tests")]
    from test_x9_joined import Executor, Place, run as go
    from sovereign_veritas.execution import JournalCorrupt
    place, again = Place(pathlib.Path(tmp) / "t35"), Executor()
    go(place.workflow())
    place.path().unlink()
    try:
        go(place.workflow(again), "r2")
        seen = "ran again"
    except JournalCorrupt:
        seen = "refused"
    return "CLOSED" if seen == "refused" and not again.effects else "STILL OPEN", f"journal deleted, same key: {seen}. Not if the ledger is cut back with it"


def actions(_tmp):
    folder, loose, total = os.path.join(ROOT, ".github", "workflows"), [], 0
    for name in sorted(os.listdir(folder)):
        for ref in re.findall(r"uses:\s*(\S+)", open(os.path.join(folder, name), encoding="utf-8").read()):
            total += 1
            if not re.search(r"@[0-9a-f]{40}$", ref):
                loose.append(ref)
    if not total:
        raise RuntimeError("no `uses:` line found")
    return "STILL OPEN" if loose else "CLOSED", f"{len(loose)} of {total} action references are not a commit id"


def main():
    with tempfile.TemporaryDirectory() as tmp:
        item("B1 without a journal, a crash in EvidenceWorkflow leaves an effect without a record", lambda: record_gap(tmp))
        item("B1 with a journal, the same crash leaves an effect without a record", lambda: joined(tmp))
        item("T35 with a journal, an intent runs again after its journal is deleted", lambda: cut_back(tmp))
        item("B2 a package with DEFAULTED runtime values gets ALLOW", defaults(tmp, []))
        item("   control: the same package with every value declared", defaults(tmp, ["--compute-budget", "available", "--power-status", "stable"]))
        item("B3 the verifier cannot be given a revocation list", lambda: revocation(tmp))
        item("B4 a package over 16 MiB is read whole", lambda: oversize(tmp))
        item("B4 a witness log over 16 MiB is read whole", lambda: witness_log(tmp))
        item("T25 CI runs actions by a movable tag", lambda: actions(tmp))
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip() or "unknown"
    print(f"open_items | commit {head} | python {sys.version.split()[0]} | {sys.platform}")
    for name, state, seen in rows:
        print(f"  {state:<14} {name}\n                 {seen}")
    print(f"VERDICT  {len(rows) - len(failed)} of {len(rows)} probes ran")
    return 2 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
