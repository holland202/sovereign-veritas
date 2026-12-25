#!/usr/bin/env python3
"""SQ-1 sequence fuzz (registration: docs/SQ1_PREREG.md, committed at 7851894 before this file existed).

Random retry sequences with real process deaths against the real EvidenceWorkflow. Effects are simulated and are
counted only from the target's own append-only file, never from return values, the ledger or the reservation store.

  python tools/sq1_sequence_fuzz.py              exit 0 only if every registered prediction holds
  python tools/sq1_sequence_fuzz.py --sabotage   the FILE arm gets a store that never refuses; must exit 1
  python tools/sq1_sequence_fuzz.py --dev        dev seeds only, never scored
  python tools/sq1_sequence_fuzz.py --plant      a bug hidden as an ordinary retry (Amendment 1); must exit 1
  python tools/sq1_sequence_fuzz.py --export DIR trial inputs and observed N, in two files, for an independent model
  python tools/sq1_sequence_fuzz.py --expect-fix the store after SQ-2 (docs/SQ2_PREREG.md): T1, T2, T3, D1 and D2 were predictions of a
                                                 defect that SQ-2 removed, so WITHOUT this flag the registered run now reports them REFUTED
                                                 and exits 1. Also compares all 2,000 counts with the recorded file. --sabotage and
                                                 --plant combine with it and must still exit 1
Needs os.fork (Linux, macOS). Stdlib only. Exit 2: could not run or INCONCLUSIVE.
"""
import hashlib
import json
import os
import random
import stat
import sys
import tempfile
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.dont_write_bytecode = True

from sovereign_veritas.capability import Capability  # noqa: E402
from sovereign_veritas.evidence import LedgerSink  # noqa: E402
from sovereign_veritas.file_ledger import FileLedger  # noqa: E402
from sovereign_veritas.idempotency import COMPLETED, UNKNOWN, FileReservations, MemoryReservations  # noqa: E402
from sovereign_veritas.interfaces.contracts import ActionProposal, Prediction  # noqa: E402
from sovereign_veritas.runtime import RuntimeState  # noqa: E402
from sovereign_veritas.workflow import EvidenceWorkflow  # noqa: E402

FAULTS = ["N", "B0", "B1", "B2", "B3", "B4", "B5", "B6", "E1", "E2", "E3"]
ARMS = ["FILE", "MEM", "NOKEY", "FRESH", "SAB"]
DEATHS = {"B0", "B1", "B2", "B3", "B4", "B5", "B6"}
DIED, LEASE = 137, 3600.0
RECORDED_FULL = "f9582d6418170c61eeb6dbfad9677cc33c3dde7dce4cda5fd9bca245b887666f"  # results/sq1/amendment1/run.txt
PLANT = "--plant" in sys.argv
FIXED = "--expect-fix" in sys.argv
RECORDED_FIX = ("e25859a8d4fdf693938d4f8b4af2dceabcafcbc58875edbfd7d08727c9a98321",  # results/sq2/run_expect_fix.txt, at 837d0bb
                "5793f433c78ec86c8a7ec3292fef87583c098a98ce9b389def9d14593f444709")
RAISED = {"E1": "RuntimeError: raised before the effect", "E2": "TimeoutError: raised after the effect",
          "E3": "OSError: evidence write failed"}
RECORDED = "04a71da6b728222136bc17cc9e38da27705c237b4e4c602f3903dbdf5224a79c"  # results/sq1/run_registered.txt


# ---- the simulated target: the only source of N ---------------------------------------------------------------
class Target:
    def __init__(self, path):
        self.path = path

    def apply(self, attempt):
        fd = os.open(self.path, os.O_CREAT | os.O_APPEND | os.O_WRONLY, 0o600)
        try:
            os.write(fd, f"effect {attempt}\n".encode())
        finally:
            os.close(fd)

    def attempts(self):
        if not os.path.exists(self.path):
            return []
        with open(self.path, encoding="utf-8") as fh:
            return [int(line.split()[1]) for line in fh]


# ---- fault points ---------------------------------------------------------------------------------------------
class Ctl:
    """The fault for the current attempt, and a file noting which faults really fired."""

    def __init__(self, fired_path):
        self.fault, self.attempt, self.fired_path = "N", 0, fired_path

    def note(self):
        with open(self.fired_path, "a", encoding="utf-8") as fh:
            fh.write(self.fault + "\n")

    def die_at(self, point):
        if self.fault == point:
            self.note()
            os._exit(DIED)


class Executor:
    def __init__(self, target, ctl):
        self.target, self.ctl = target, ctl

    def execute(self, action):
        self.ctl.die_at("B2")
        if self.ctl.fault == "E1":
            self.ctl.note()
            if PLANT:
                raise TypeError("planted bug")
            raise RuntimeError("raised before the effect")
        self.target.apply(self.ctl.attempt)
        self.ctl.die_at("B3")
        if self.ctl.fault == "E2":
            self.ctl.note()
            raise TimeoutError("raised after the effect")
        return {"ok": True}


class Sink(LedgerSink):
    def __init__(self, ledger, ctl):
        super().__init__(ledger)
        self.ctl = ctl

    def record(self, record):
        self.ctl.die_at("B5")
        if self.ctl.fault == "E3":
            self.ctl.note()
            raise OSError("evidence write failed")
        out = super().record(record)
        self.ctl.die_at("B6")
        return out


class Store:
    """Delegates to the real store. For the file store, B1 and B4 fire inside its own code."""

    def __init__(self, inner, ctl, never_refuse=False):
        self.inner, self.ctl, self.never_refuse = inner, ctl, never_refuse

    def _with(self, name, point, call):
        if self.ctl.fault != point:
            return call()
        if not isinstance(self.inner, FileReservations) or self.never_refuse:
            self.ctl.die_at(point)
        real = getattr(os, name)
        setattr(os, name, lambda *a, **k: self.ctl.die_at(point))
        try:
            return call()
        finally:
            setattr(os, name, real)

    def reserve(self, key, lease_s=30.0):
        if self.never_refuse:
            return self._with("fdopen", "B1", lambda: "no-token")
        if self.inner.state(key) is not None:  # refused before B1 can fire, as in the file store (dev-seed finding)
            return self.inner.reserve(key, lease_s)
        return self._with("fdopen", "B1", lambda: self.inner.reserve(key, lease_s))

    def complete(self, key, token=None):
        return self._with("replace", "B4", lambda: self.inner.complete(key, token=token))

    def unknown(self, key, why, token=None):
        return self.inner.unknown(key, why, token=token)


class Sensor:
    def observe(self):
        return "observation"


class Predictor:
    def predict(self, observation):
        return Prediction(value="p", uncertainty=0.1, model_id="sq1")


class Verifier:
    def verify(self, observation, prediction):
        return {"status": "PASS"}


def run_workflow(executor, sink, store, record_id, key, attempt=0):
    return EvidenceWorkflow(sensor=Sensor(), predictor=Predictor(), verifier=Verifier(), executor=executor,
                            evidence_sink=sink, reservations=store).run(
        record_id=record_id, input_digest="sq1", capability=Capability("read_only", True, ("fresh",)),
        runtime=RuntimeState(platform="probe", python_version="0"),
        action=ActionProposal(capability="read_only", requested="read", parameters={"t": 1}),
        metadata={"fresh": True, "attempt": attempt}, idempotency_key=key, lease_s=LEASE)


# ---- one trial ------------------------------------------------------------------------------------------------
def draw(seed):
    rng = random.Random(seed)
    return {"same_id": rng.random() < 0.5, "faults": [rng.choice(FAULTS) for _ in range(3)] + ["N"]}


def classify(exc, fault):
    """Amendment 1: an exception is expected only if this attempt's fault raised it, or it is one of the two refusals."""
    text = f"{type(exc).__name__}: {exc}"
    if type(exc).__name__ == "ReservationRefused" and text.endswith("refused before execution"):
        return "refused:key"
    if text.startswith("ValueError: duplicate record_id refused before execution: "):
        return "refused:record_id"
    return f"raised:{fault}" if text == RAISED.get(fault) else f"UNEXPECTED {text}"


def make_store(arm, d, ctl):
    if arm == "NOKEY":
        return None
    if arm == "MEM":
        return Store(MemoryReservations(), ctl)
    return Store(FileReservations(os.path.join(d, "res")), ctl, never_refuse=arm == "SAB")


def child(arm, trial, d, start):
    ctl = Ctl(os.path.join(d, "fired"))
    target = Target(os.path.join(d, "target"))
    store = make_store(arm, d, ctl)
    sink = Sink(FileLedger(os.path.join(d, "ledger.jsonl")), ctl)

    def log(outcome):
        with open(os.path.join(d, "outcomes"), "a", encoding="utf-8") as fh:
            fh.write(f"{ctl.attempt} {outcome}\n")

    for a in range(start, 4):
        with open(os.path.join(d, "started"), "a", encoding="utf-8") as fh:
            fh.write(f"{a}\n")
        ctl.fault, ctl.attempt = trial["faults"][a], a
        ctl.die_at("B0")
        key = None if arm == "NOKEY" else (f"K-{a}" if arm == "FRESH" else "K")
        try:
            result = run_workflow(Executor(target, ctl), sink, store, "r" if trial["same_id"] else f"r{a}", key, a)
        except Exception as exc:  # noqa: BLE001  the client only knows that it got no answer; the log knows why
            log(classify(exc, trial["faults"][a]))
            continue
        log("executed" if result.executed else "UNEXPECTED no execution")
        if result.executed:
            os._exit(0)
    os._exit(0)


def run_trial(arm, trial, d):
    start = 0
    while start < 4:
        pid = os.fork()
        if pid == 0:
            try:
                child(arm, trial, d, start)
            except BaseException as exc:  # noqa: BLE001
                print(f"HARNESS ERROR {arm} {trial}: {exc!r}", file=sys.stderr, flush=True)
            os._exit(99)
        code = os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1])
        if code == 0:
            break
        if code != DIED:
            raise RuntimeError(f"child exited {code}")
        with open(os.path.join(d, "started"), encoding="utf-8") as fh:
            start = int(fh.read().split()[-1]) + 1
    effects = Target(os.path.join(d, "target")).attempts()
    records = [r.metadata for r in FileLedger(os.path.join(d, "ledger.jsonl")).all()]
    fired = open(os.path.join(d, "fired"), encoding="utf-8").read().split() if os.path.exists(os.path.join(d, "fired")) else []
    outcomes_path = os.path.join(d, "outcomes")
    outcomes = open(outcomes_path, encoding="utf-8").read().splitlines() if os.path.exists(outcomes_path) else []
    history = [h["to"] for h in FileReservations(os.path.join(d, "res")).history("K")] if arm == "FILE" else []
    return {"n": len(effects), "records": len(records), "fired": fired, "history": history, "outcomes": outcomes,
            "deaths": sum(f in DEATHS for f in fired),
            "false_failed": sum(m.get("execution_status") == "FAILED" and m["attempt"] in effects for m in records)}


# ---- the registered rule model ----------------------------------------------------------------------------------
def model(arm, trial):
    held, recorded, n = False, False, 0
    for f in trial["faults"]:
        if arm == "NOKEY" and f in ("B1", "B4"):
            f = "N"
        if f == "B0":
            held = held and arm == "FILE"
            continue
        if held or (recorded and trial["same_id"]):
            continue  # refused before its fault point; the process lives on
        held = arm in ("FILE", "MEM")
        n += f not in ("B1", "B2", "E1")
        recorded = recorded or f in ("N", "B6", "E1", "E2")
        if f in DEATHS and arm == "MEM":
            held = False
        if f == "N":
            break
    return n


def first_real(trial):
    return next(f for f in trial["faults"] if f != "B0")


# ---- state transitions T1-T4 ------------------------------------------------------------------------------------
def transitions(kind, d):
    out = {}

    def fresh(case):
        base = os.path.join(d, kind, case)
        os.makedirs(base)
        store = MemoryReservations() if kind == "memory" else FileReservations(os.path.join(base, "res"))
        ctl = Ctl(os.path.join(base, "fired"))
        target = Target(os.path.join(base, "target"))
        sink = LedgerSink(FileLedger(os.path.join(base, "ledger.jsonl")))
        return store, target, lambda rid: run_workflow(Executor(target, ctl), sink, store, rid, "K")

    def attempt(fn):
        try:
            fn()
            return "accepted"
        except Exception as exc:  # noqa: BLE001
            return type(exc).__name__

    for case, token_of in (("T1", "own"), ("T2", "none"), ("T4", "wrong")):
        store, target, run = fresh(case)
        seen = {}
        real = store.reserve
        store.reserve = lambda key, lease_s=30.0: seen.setdefault("token", real(key, lease_s))
        run("r1")
        store.reserve = real
        before = store.state("K")
        store.unknown("K", "after completion", token={"own": seen["token"], "none": None, "wrong": "0" * 16}[token_of])
        after = store.state("K")
        released = attempt(lambda: store.release("K", by="x", reason="y"))
        retry = attempt(lambda: run("r2"))
        out[case] = [before, after, released, retry, len(target.attempts())]
    store, target, run = fresh("T3")
    out["T3"] = [attempt(lambda: store.complete("K")), store.state("K"), attempt(lambda: run("r1")), len(target.attempts())]
    return out


EXPECT_T = {
    "T1": [COMPLETED, UNKNOWN, "accepted", "accepted", 2],
    "T2": [COMPLETED, UNKNOWN, "accepted", "accepted", 2],
    "T4": [COMPLETED, COMPLETED, "ValueError", "ReservationRefused", 1],
}
EXPECT_T3 = {"file": ["accepted", COMPLETED, "ReservationRefused", 0], "memory": ["TypeError", None, "accepted", 1]}
if FIXED:  # SQ-2 S1, S2, written down in its registration before the store was changed
    EXPECT_T.update(T1=EXPECT_T["T4"], T2=EXPECT_T["T4"])
    EXPECT_T3 = {kind: ["ValueError", None, "accepted", 1] for kind in EXPECT_T3}


# ---- directory durability D1-D3 ---------------------------------------------------------------------------------
class DirSync(FileReservations):
    def reserve(self, key, lease_s=30.0):
        token = super().reserve(key, lease_s)
        fd = os.open(self._dir, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
        return token


def durability(cls, d):
    """One keyed run dies after its effect; then the POSIX-minimum model drops un-fsynced directory entries."""
    os.makedirs(d)
    res, target = os.path.join(d, "res"), Target(os.path.join(d, "target"))
    counts, real = Counter(), os.fsync

    def spy(fd):
        counts["dir" if stat.S_ISDIR(os.fstat(fd).st_mode) else "file"] += 1
        return real(fd)

    store = cls(res)
    os.fsync = spy
    try:
        store.reserve("K", LEASE)
    finally:
        os.fsync = real
    target.apply(0)  # the effect, then the power fails: nothing after this line of the first attempt runs
    if not counts["dir"]:
        for name in os.listdir(res):
            os.unlink(os.path.join(res, name))
    ctl = Ctl(os.path.join(d, "fired"))
    ctl.attempt = 1
    try:
        run_workflow(Executor(target, ctl), LedgerSink(FileLedger(os.path.join(d, "l.jsonl"))), cls(res), "r1", "K", 1)
    except ValueError:
        pass
    return {"fsync_file": counts["file"], "fsync_dir": counts["dir"], "effects": len(target.attempts())}


# ---- main -------------------------------------------------------------------------------------------------------
def main():
    if not hasattr(os, "fork"):
        print("NOT RUN: needs os.fork")
        return 2
    sabotage, dev = "--sabotage" in sys.argv, "--dev" in sys.argv
    seeds = range(9001, 9021) if dev else range(1, 401)
    trials = [draw(s) for s in seeds]
    res = {arm: [] for arm in ARMS}
    with tempfile.TemporaryDirectory() as tmp:
        for arm in ARMS:
            for i, t in enumerate(trials):
                d = os.path.join(tmp, f"{arm}{i}")
                os.mkdir(d)
                res[arm].append(run_trial("SAB" if sabotage and arm == "FILE" else arm, t, d))
        probe = Target(os.path.join(tmp, "direct"))
        probe.apply(0)
        probe.apply(0)
        direct = len(probe.attempts())
        T = {k: transitions(k, tmp) for k in ("file", "memory")}
        D = {"as_is": durability(FileReservations, os.path.join(tmp, "D2")),
             "dirsync": durability(DirSync, os.path.join(tmp, "D3"))}

    n = {arm: [r["n"] for r in res[arm]] for arm in ARMS}
    over = {arm: [i for i, x in enumerate(n[arm]) if x > 1] for arm in ARMS}
    print(f"SQ-1 | {'SABOTAGE' if sabotage else 'DEV (not scored)' if dev else 'registered'} run | {len(trials)} trials per arm")
    print("arm     N=0  N=1  N>1  max | N=1 no record | false FAILED | fired")
    for arm in ARMS:
        c = Counter(f for r in res[arm] for f in r["fired"])
        silent = sum(r["n"] == 1 and r["records"] == 0 for r in res[arm])
        print(f"{arm:6} {n[arm].count(0):4} {n[arm].count(1):4} {len(over[arm]):4} {max(n[arm]):4} | {silent:13} | "
              f"{sum(r['false_failed'] for r in res[arm]):12} | " + " ".join(f"{f}:{c[f]}" for f in FAULTS if f != "N"))
    for kind in T:
        print(f"{kind:6} " + "  ".join(f"{k}={v}" for k, v in sorted(T[kind].items())))
    print(f"dirs   {D}")

    mism = [(arm, i, trials[i], n[arm][i], model(arm, trials[i])) for arm in ARMS for i in range(len(trials))
            if n[arm][i] != model(arm, trials[i])]
    for m in mism[:5]:
        print("MISMATCH", m)
    zero_expected = [first_real(t) in ("B1", "B2", "E1") for t in trials]
    pol = {trials[i]["same_id"] for i in over["NOKEY"]}
    held = {
        "P1": not over["FILE"],
        "P2": [x == 0 for x in n["FILE"]] == zero_expected and n["FILE"].count(0) >= 60,
        "P3": len(over["MEM"]) >= 1 and all(res["MEM"][i]["deaths"] for i in over["MEM"]),
        "P4": len(over["NOKEY"]) >= 100 and pol == {True, False},
        "P5": len(over["FRESH"]) >= 100,
        "P6": len(over["SAB"]) >= 100 and direct == 2,
        "P7": not mism,
        "P8": any(r["n"] == 1 and r["records"] == 0 for r in res["FILE"])
              and not any(r["false_failed"] for r in res["FILE"]) and any(r["false_failed"] for r in res["NOKEY"]),
        "P9": not any(all(x == 1 for x in n[arm]) for arm in ARMS),
        "P10": not any(COMPLETED in r["history"] and UNKNOWN in r["history"][r["history"].index(COMPLETED):]
                       for r in res["FILE"]),
        **{k: T["file"][k] == v and T["memory"][k] == v for k, v in EXPECT_T.items()},
        "T3": all(T[k]["T3"] == v for k, v in EXPECT_T3.items()),
        "D1": D["as_is"]["fsync_file"] >= 1 and D["as_is"]["fsync_dir"] == (1 if FIXED else 0),
        "D2": D["as_is"]["effects"] == (1 if FIXED else 2),
        "D3": D["dirsync"]["effects"] == 1,
    }
    if FIXED and not dev:  # SQ-2 S8
        with open(os.path.join(ROOT, "results", "sq1", "amendment1", "independent_model", "observed_n.json"), encoding="utf-8") as fh:
            held["S8"] = json.load(fh) == n
    for k, v in held.items():
        print(f"  {k:4} {'HELD' if v else 'REFUTED'}")
    fired = Counter(f for r in res["FILE"] for f in r["fired"])
    silent_faults = [f for f in FAULTS if f != "N" and not fired[f]]
    digest = hashlib.sha256(json.dumps([n, T, D], sort_keys=True).encode()).hexdigest()
    print(f"VERDICT {sum(held.values())} of {len(held)} as registered{' in SQ-2' if FIXED else ''} (D4 and D5: tools/sq1_block_image.py)")
    print(f"DIGEST {digest}")
    full = hashlib.sha256(json.dumps([res, T, D], sort_keys=True).encode()).hexdigest()
    seen = {arm: Counter(o.split(" ", 1)[1] for r in res[arm] for o in r["outcomes"]) for arm in ARMS}
    unexpected = {arm: sum(v for k, v in seen[arm].items() if k.startswith("UNEXPECTED")) for arm in ARMS}
    for arm in ARMS:
        print(f"outcomes {arm:6}" + "  ".join(f"{k}={v}" for k, v in sorted(seen[arm].items())))
    print(f"UNEXPECTED EXCEPTIONS {sum(unexpected.values())} {unexpected}")
    print(f"FULL_DIGEST {full}")
    if "--export" in sys.argv:
        out = sys.argv[sys.argv.index("--export") + 1]
        os.makedirs(out, exist_ok=True)
        for name, data in (("trial_inputs.json", [{"seed": s, **t} for s, t in zip(seeds, trials)]), ("observed_n.json", n)):
            with open(os.path.join(out, name), "w", encoding="utf-8") as fh:
                json.dump(data, fh)
                fh.write("\n")
    if dev:
        return 2
    if silent_faults and not sabotage:
        print(f"INCONCLUSIVE: never fired in FILE: {silent_faults}")
        return 2
    pinned = RECORDED_FIX if FIXED else (RECORDED, RECORDED_FULL)
    if pinned is None:
        print("RECORDED not pinned yet")
    elif not sabotage:
        print(f"RECORDED {'MATCH' if digest == pinned[0] else 'MISMATCH'}; FULL {'MATCH' if full == pinned[1] else 'MISMATCH'}")
    return 0 if all(held.values()) and pinned in (None, (digest, full)) and not any(unexpected.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
