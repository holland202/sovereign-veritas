#!/usr/bin/env python3
"""NR-1 probe: effects nobody hears about, in a process that keeps running (registration: docs/NR1_PREREG.md, d8022ed, pushed
before this file or the change existed; docs/NR1_AMENDMENT1.md, 7375667, pushed before the change existed).

  python tools/nr1_probe.py            registered run: matrix, 4,000 generated runs, record bytes. Exit 0 iff P1, P2 and P4 hold.
                                       Since NR-2 it must exit 1: case C3 is refused now (docs/NR2_PREREG.md, P5)
  python tools/nr1_probe.py --after-nr2   the same with C3 as NR-2 registered it. This is the run for today's code
  python tools/nr1_probe.py --before   the same on the code before the change (results/nr1/before/). Must exit 1 (P3)
  python tools/nr1_probe.py --rivals   the two rival arms, on the matrix
  python tools/nr1_probe.py --mutants  each change reverted alone must make the matrix fail (P6)
  python tools/nr1_probe.py --dev      development seeds only, never scored (exit 2)
  python tools/nr1_probe.py --show N   print the first N generated runs and what happened

Effects are counted in the executor itself. Records are read back from the ledger file that was named when the ledger was opened.
Stdlib only. Exit: 0 as registered | 1 a prediction refuted | 2 could not run, or INCONCLUSIVE.
"""
import asyncio
import contextlib
import hashlib
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PACKAGE = os.environ.get("NR1_PACKAGE") or ROOT  # the control and the mutants run on an edited copy of the package
if PACKAGE != ROOT or ROOT not in sys.path:
    sys.path.insert(0, PACKAGE)
sys.dont_write_bytecode = True

from sovereign_veritas import anchored_file_ledger as afl  # noqa: E402
from sovereign_veritas.capability import Capability, CapabilityRegistry  # noqa: E402
from sovereign_veritas.decision import Decision, Gate  # noqa: E402
from sovereign_veritas.evidence import EvidenceRecord, LedgerSink, canonical_json  # noqa: E402
from sovereign_veritas.file_ledger import FileLedger  # noqa: E402
from sovereign_veritas.idempotency import FileReservations, MemoryReservations  # noqa: E402
from sovereign_veritas.interfaces.contracts import ActionProposal, Prediction  # noqa: E402
from sovereign_veritas.planner import BoundedMultiStepPlanner, BoundedPlan, PlanStep  # noqa: E402
from sovereign_veritas.runtime import RuntimeState  # noqa: E402
from sovereign_veritas.workflow import EvidenceWorkflow, WorkflowResult  # noqa: E402

BAD_TEXT = "\ud800"  # a lone surrogate: json.loads accepts it, UTF-8 cannot carry it
RUNTIME = RuntimeState("probe", "3")
BEFORE = os.path.join(ROOT, "results", "nr1", "before")
RECORDED = "4500769cd235b7b7d010e0b3f0d3493e16759df34630b2b5dae0cd1362fee639"  # results/nr1/run_registered.txt, at 571d658
RECORDED_AFTER_NR2 = "bfb6c3a9f056aef0cb102014b34274904e955ed02e62b5c101881f088d509684"  # results/nr1/run_after_nr2.txt


class Unprintable(Exception):
    def __str__(self):
        raise RuntimeError("no text")


def nested(depth, kind=list):
    value = 1
    for _ in range(depth):
        value = [value] if kind is list else {"k": value}
    return value


# ---- one run, described by a dict -------------------------------------------------------------------------------------
class OddGate(Gate):
    """ALLOW with reasons that are not JSON."""

    def __init__(self, reason):
        self.reason = reason

    def evaluate(self, *args, **kwargs):
        return Decision("ALLOW", (self.reason,))


class Sink(LedgerSink):
    def __init__(self, ledger, fault):
        super().__init__(ledger)
        self.fault = fault

    def record(self, record):
        if self.fault is not None:
            raise self.fault
        return super().record(record)


@contextlib.contextmanager
def scratch():
    """A fresh working directory; the process always goes back, also when the executor moved it (Windows cannot delete its cwd)."""
    home, d = os.getcwd(), os.path.realpath(tempfile.mkdtemp(prefix="nr1-"))
    os.chdir(d)
    try:
        yield d
    finally:
        os.chdir(home)
        shutil.rmtree(d, ignore_errors=True)


def observe(spec):
    """Run one workflow as `spec` says and return what the target, the ledger and the caller saw."""
    called, effects, error = [], [], spec.get("raises")
    with scratch() as d:
        def path(name, relative=spec.get("relative")):
            return name if relative else os.path.join(d, name)

        class Mind:
            def observe(self):
                return "o"

            def predict(self, observation):
                return Prediction(value=spec.get("prediction", 1), uncertainty=0.1)

            def verify(self, observation, prediction):
                return {"status": "PASS", **spec.get("verification", {})}

            def attack(self, observation, prediction):
                return spec["adversary"]

        class Executor:
            def execute(self, action):
                called.append(1)
                if spec.get("ledger_first"):  # rival 2: a durable "dispatched" record before the effect
                    sink.record(EvidenceRecord(record_id=f"{spec.get('record_id', 'r1')}:dispatched", input_digest="d", decision="ALLOW",
                                               action=dict(vars(action)), metadata={"phase": "dispatched"}))
                if error is not None and spec.get("when") == "before":
                    raise error
                effects.append(1)
                if spec.get("chdir"):
                    os.mkdir("elsewhere")
                    os.chdir("elsewhere")
                if error is not None:
                    raise error
                return spec.get("returns", "ok")

        kind = spec.get("store", "none")
        store = None if kind == "none" else MemoryReservations() if kind == "memory" else FileReservations(path("res", spec.get("relative") or spec.get("relative_store")))
        if spec.get("store_fault"):
            def broken(*args, **kwargs):
                raise spec.get("store_error") or OSError("store fault")
            setattr(store, spec["store_fault"], broken)
        named_apart = {"anchor_path": "named.anchor", "lock_path": "named.lock"} if spec.get("anchor_apart") else {}
        ledger = (afl.AnchoredFileLedger if spec.get("anchored") else FileLedger)(path("ledger.jsonl"), **named_apart)
        sink = Sink(ledger, spec.get("sink_fault"))
        gate = OddGate(spec["reason"]) if "reason" in spec else None
        workflow = EvidenceWorkflow(sensor=Mind(), predictor=Mind(), verifier=Mind(), executor=Executor(), evidence_sink=sink, gate=gate,
                                    adversary=Mind() if "adversary" in spec else None, reservations=store)
        key = None if kind == "none" else spec.get("key", "K")
        raised = result = None
        try:
            result = workflow.run(record_id=spec.get("record_id", "r1"), input_digest=spec.get("input_digest", "d"), runtime=RUNTIME,
                                  capability=Capability("pay", authorized=spec.get("authorized", True)), idempotency_key=key,
                                  action=ActionProposal("pay", "transfer", spec.get("parameters", {"amount": 1})),
                                  metadata=spec.get("metadata"))
        except BaseException as exc:  # noqa: BLE001  the probe has to see interrupts too
            raised = exc
        os.chdir(d)
        records, named = [], os.path.join(d, "ledger.jsonl")
        if os.path.exists(named):
            with open(named, encoding="utf-8") as fh:
                records = [json.loads(line)["record"] for line in fh if line.strip()]
        strays = sorted(os.listdir("elsewhere")) if os.path.isdir("elsewhere") else []  # nothing may be written where the executor went
        reserved = None if store is None or not isinstance(key, str) or key == BAD_TEXT and kind == "file" else store.state(key)
    refused = isinstance(raised, ValueError) and "refused before execution" in str(raised)
    return SimpleNamespace(called=bool(called), effects=len(effects), records=records, status=[r["metadata"].get("execution_status") for r in records],
                           ended="returned" if raised is None else "refused" if refused else type(raised).__name__,
                           same=raised is not None and raised is error, reserved=reserved, strays=strays,
                           executed=None if result is None else result.executed)


def plan(returns):
    """R2: a three-step plan. (effects, steps the plan says it executed, completed, why it stopped)"""
    effects = []

    class Mind:
        def observe(self):
            return "o"

        def predict(self, observation):
            return Prediction(value=1, uncertainty=0.1)

        def verify(self, observation, prediction):
            return {"status": "PASS"}

        def execute(self, action):
            effects.append(1)
            return returns

    with scratch() as d:
        registry = CapabilityRegistry()
        registry.register(Capability("pay", authorized=True, max_steps=3))
        workflow = EvidenceWorkflow(sensor=Mind(), predictor=Mind(), verifier=Mind(), executor=Mind(),
                                    evidence_sink=LedgerSink(FileLedger(os.path.join(d, "ledger.jsonl"))))
        steps = tuple(PlanStep(record_id=f"s{i}", input_digest="d", capability_name="pay", action=ActionProposal("pay", "transfer", {}))
                      for i in range(3))
        out = BoundedMultiStepPlanner(workflow=workflow, registry=registry, runtime=RUNTIME).run(BoundedPlan(steps))
    return [len(effects), out.steps_executed, out.completed, out.stopped_reason]


# ---- the registered matrix --------------------------------------------------------------------------------------------
def case(before, after, status, ended, executed=None, keys=("none", "file"), same=True, **spec):
    return {"before": before, "after": after, "status": status, "ended": ended, "executed": executed, "keys": keys, "same": same, "spec": spec}


BOTH = {"none": "FAILED", "file": "UNKNOWN", "memory": "UNKNOWN"}  # the status of a run whose executor raised, by store
CASES = {
    "C0": case((1, 1), (1, 1), "SUCCEEDED", "returned", True),
    "C1": case((1, 1), (1, 1), BOTH, "RuntimeError", raises=RuntimeError("boom")),
    "C2": case((0, 1), (0, 1), None, "returned", False, authorized=False),
    "S1": case((1, 0), (0, 0), None, "refused", parameters={"note": BAD_TEXT}),
    "S2": case((1, 0), (0, 0), None, "refused", metadata={"note": BAD_TEXT}),
    "S3": case((1, 0), (0, 0), None, "refused", record_id="r" + BAD_TEXT),
    "S4": case((1, 0), (0, 0), None, "refused", input_digest="d" + BAD_TEXT),
    "S5": case((1, 0), (0, 0), None, "refused", verification={"why": BAD_TEXT}),
    "S6": case((1, 0), (0, 0), None, "refused", prediction=BAD_TEXT),
    "S7": case((1, 0), (0, 0), None, "refused", adversary={"note": BAD_TEXT}),
    "S8": case((1, 0), (0, 0), None, "refused", keys=("memory",), key=BAD_TEXT),
    "S9": case((1, 0), (0, 0), None, "refused", reason=object()),
    "E1": case((1, 0), (1, 1), BOTH, "RuntimeError", raises=RuntimeError("bad name \udcff")),
    "E2": case((1, 0), (1, 1), BOTH, "Unprintable", raises=Unprintable()),
    "E3": case((1, 0), (1, 1), BOTH, "KeyboardInterrupt", raises=KeyboardInterrupt()),
    "E4": case((1, 0), (1, 1), BOTH, "SystemExit", raises=SystemExit(3)),
    "E5": case((1, 0), (1, 1), BOTH, "GeneratorExit", raises=GeneratorExit()),
    "E6": case((1, 0), (1, 1), BOTH, "CancelledError", raises=asyncio.CancelledError()),
    "K1": case((1, 0), (1, 1), "SUCCEEDED", "OSError", keys=("file", "memory"), store_fault="complete"),
    "P1": case((1, 0), (1, 1), "SUCCEEDED", "returned", True, relative=True, chdir=True),
    "P2": case((1, 0), (1, 1), "SUCCEEDED", "returned", True, relative=True, chdir=True, anchored=True),
    "P3": case((1, 0), (1, 1), "SUCCEEDED", "returned", True, keys=("file",), chdir=True, relative_store=True),
    "R1": case((1, 1), (1, 1), "SUCCEEDED", "returned", True, returns=None),
    "O1": case((1, 0), (1, 0), None, "OSError", sink_fault=OSError("disk full")),
    "O2": case((1, 0), (1, 0), None, "KeyboardInterrupt", sink_fault=KeyboardInterrupt()),
    # Added after the registration, while the change was written: the caller's own metadata claims an execution (Amendment 1); a second
    # interrupt lands while the key is being marked UNKNOWN; the anchor and the lock have relative names of their own. In every case
    # that changes directory, nothing may be written there (added when a mutant survived without that check).
    "C3": case((0, 1), (0, 1), "SUCCEEDED", "returned", False, authorized=False, metadata={"execution_status": "SUCCEEDED"}),
    "E7": case((1, 0), (1, 1), "UNKNOWN", "KeyboardInterrupt", keys=("file", "memory"), same=False, raises=RuntimeError("boom"),
               store_fault="unknown", store_error=KeyboardInterrupt()),
    "P4": case((1, 1), (1, 1), "SUCCEEDED", "returned", True, chdir=True, anchored=True, anchor_apart=True),
}
# NR-2 (docs/NR2_PREREG.md, P5): a caller's metadata may not claim an execution any more, so C3 is refused before anything runs. Nothing else
# changes. The registered cases above and their digest stay as they are.
CASES_AFTER_NR2 = {**CASES, "C3": case((0, 1), (0, 0), None, "refused", authorized=False, metadata={"execution_status": "SUCCEEDED"})}
PLANS = {"before": [1, 0, False, "allow_without_execution"], "after": [3, 3, True, None]}  # R2


def variants(cases=CASES):
    for name, c in cases.items():
        if c["spec"].get("anchored") and afl.fcntl is None:
            continue  # AnchoredFileLedger needs flock: P2 is not run on Windows
        for store in c["keys"]:
            yield name, store, c, {**c["spec"], "store": store}


def matches(o, c, store):
    status = c["status"][store] if isinstance(c["status"], dict) else c["status"]
    want = [] if c["after"][1] == 0 else [status]
    return ((o.effects, len(o.records)) == c["after"] and o.status == want and o.ended == c["ended"] and o.executed == c["executed"]
            and (o.same or "raises" not in c["spec"] or not c["same"]) and not (o.ended == "refused" and o.reserved is not None)
            and not o.strays)


def matrix(after=True, cases=CASES, **extra):
    """[(case, store, observed effects, records, statuses, ending, executed, as registered?)] for every cell but N1, N2 and R2."""
    rows = []
    for name, store, c, spec in variants(cases):
        o = observe({**spec, **extra})
        ok = matches(o, c, store) if after else (o.effects, len(o.records)) == c["before"]
        rows.append([name, store, o.effects, len(o.records), o.status, o.ended, o.executed, ok])
    return rows


def a_refused_result_is_not_executed():
    """C3 tested this through a caller's metadata until NR-2 refused that. The guard stays for any other source, so it is asked directly."""
    record = EvidenceRecord(record_id="r", input_digest="d", decision="DENY", metadata={"execution_status": "SUCCEEDED"})
    return WorkflowResult(decision=Decision("DENY", ()), evidence=record, observation="o", prediction=Prediction(value=1, uncertainty=0.1),
                          verification={}).executed is False


def depths(**extra):
    """N1: ({kind: the deepest nesting that runs}, [(kind, depth) with an effect and no record], depth 5 runs, depth 200 runs)."""
    deepest, lost = {}, []
    for kind in (list, dict):
        for depth in range(1, 1001):
            o = observe({"parameters": {"n": nested(depth, kind)}, **extra})
            if o.effects:
                deepest[kind.__name__] = depth
                if not o.records:
                    lost.append((kind.__name__, depth))
    runs = [observe({"parameters": {"n": nested(n)}}).effects == 1 for n in (5, 200)]
    return deepest, lost, runs


def from_deeper(frames, call):
    return call() if frames == 0 else from_deeper(frames - 1, call)


def later_runs(first, ledger_first=False):
    """N2: the extra stack depths at which a harmless second run has an effect and no record, after a first run nested `first` deep."""
    lost = []
    with scratch() as d:
        for extra in range(0, 951):
            effects, current = [], []

            class Mind:
                def observe(self):
                    return "o"

                def predict(self, observation):
                    return Prediction(value=1, uncertainty=0.1)

                def verify(self, observation, prediction):
                    return {"status": "PASS"}

                def execute(self, action):
                    if ledger_first:
                        sink.record(EvidenceRecord(record_id=f"{current[-1]}:dispatched", input_digest="d",
                                                   action=dict(vars(action)), metadata={"phase": "dispatched"}))
                    effects.append(1)
                    return "ok"

            path = os.path.join(d, f"{extra}.jsonl")
            sink = LedgerSink(FileLedger(path))
            workflow = EvidenceWorkflow(sensor=Mind(), predictor=Mind(), verifier=Mind(), executor=Mind(), evidence_sink=sink)

            def run(record_id, parameters):
                current.append(record_id)
                with contextlib.suppress(ValueError, RecursionError):
                    workflow.run(record_id=record_id, input_digest="d", capability=Capability("pay", authorized=True), runtime=RUNTIME,
                                 action=ActionProposal("pay", "transfer", parameters))

            run("first", {"n": nested(first, dict)})
            effects.clear()
            with contextlib.suppress(RecursionError):
                from_deeper(extra, lambda: run("second", {"amount": 1}))
            text = open(path, encoding="utf-8").read() if os.path.exists(path) else ""
            if effects and not any(f'"record_id":"{name}"' in text for name in ("second", "second:dispatched")):
                lost.append(extra)
    return lost


# ---- the generated search -----------------------------------------------------------------------------------------------
BAD = {"surrogate": BAD_TEXT, "nan": float("nan"), "bytes": b"x", "object": object(), "int_key": {1: "a"}, "mixed_keys": {1: "a", "b": 2},
       "huge_int": 10 ** 5000, "nested_5": nested(5), "nested_200": nested(200, dict), "nested_2000": nested(2000)}
PLACES = ["record_id", "input_digest", "metadata", "parameters", "prediction", "verification", "adversary", "reason", "key"]
ERRORS = {"error": lambda: RuntimeError("boom"), "error_surrogate": lambda: RuntimeError("\udcff"), "unprintable": Unprintable,
          "file_name": lambda: FileNotFoundError(2, "No such file", os.fsdecode(b"/x/\xff")) if os.name == "posix" else FileNotFoundError(2, "x"),
          "interrupt": KeyboardInterrupt, "exit": lambda: SystemExit(3), "generator_exit": GeneratorExit, "cancelled": asyncio.CancelledError}
RETURNS = {"value": {"ok": True}, "none": None, "zero": 0, "empty": ""}


def draw(seed):
    """(a description, the spec). Everything is drawn from the seed alone."""
    rng = random.Random(f"nr1-{seed}")
    place, bad = (rng.choice(PLACES), rng.choice(sorted(BAD))) if rng.random() < 0.6 else (None, None)
    store = rng.choice(["none", "memory", "file"])
    if place == "key" and store == "none":
        store = "memory"
    spec = {"store": store}
    if place in ("metadata", "parameters", "verification", "adversary"):
        spec[place] = {"x": BAD[bad]}
    elif place is not None:
        spec[place] = BAD[bad]
    ending = rng.choice(sorted(RETURNS)) if rng.random() < 0.5 else rng.choice(sorted(ERRORS))
    if ending in RETURNS:
        spec["returns"] = RETURNS[ending]
    else:
        spec["raises"], spec["when"] = ERRORS[ending](), rng.choice(["before", "after"])
    if store != "none" and rng.random() < 0.3:
        spec["store_fault"] = rng.choice(["reserve", "complete", "unknown"])
    if rng.random() < 0.1:
        spec["sink_fault"] = OSError("disk full")
    if rng.random() < 0.25:
        spec["relative"] = spec["chdir"] = True
    if afl.fcntl is not None and rng.random() < 0.3:
        spec["anchored"] = True
    said = {"place": place, "bad": bad, "ending": ending, "when": spec.get("when"), "store": store, "store_fault": spec.get("store_fault"),
            "sink_fault": "sink_fault" in spec, "moves": "chdir" in spec, "anchored": "anchored" in spec}
    return said, spec


def violations(said, spec, o):
    out = []
    if o.effects and not said["sink_fault"] and len(o.records) != 1:
        out.append("V1")
    if o.ended == "returned" and o.executed != (o.status == ["SUCCEEDED"]):
        out.append("V2")
    if o.called and "raises" in spec and not said["sink_fault"] and not o.same:
        out.append("V3")
    if not o.effects and "SUCCEEDED" in o.status:
        out.append("V4")
    if o.strays:  # added with P4
        out.append("V5")
    return out


def search(seeds):
    rows, bad, after_effect, carried = [], [], Counter(), 0
    for seed in seeds:
        said, spec = draw(seed)
        o = observe(spec)
        broken = violations(said, spec, o)
        rows.append([o.effects, len(o.records), o.status, o.ended, o.executed])
        if broken:
            bad.append((seed, broken, said, rows[-1]))
        if o.effects:
            carried += said["place"] is not None
            after_effect[said["ending"]] += 1
            if said["store_fault"] in ("complete", "unknown"):
                after_effect[f"store:{said['store_fault']}"] += 1
    needed = [*RETURNS, *ERRORS, "store:complete", "store:unknown"]
    return rows, bad, after_effect, carried, [n for n in needed if not after_effect[n]]


# ---- P4: the bytes of ordinary records ----------------------------------------------------------------------------------
GOLDEN = {"C0": "4c6114d1ce93ab08", "C0-key": "a2c371148ac1de71", "C1": "e4f8734277d503ed", "C1-key": "aee8a730925c46f7",
          "C2": "674a2033801699d8", "adversary": "c832e3491d3ce93c"}  # printed by --before, that is, by the old code


def golden():
    """Digest of each ordinary record with its timestamp replaced: the change must not alter them."""
    out = {}
    for name, spec in {"C0": {}, "C0-key": {"store": "file"}, "C1": {"raises": RuntimeError("boom")},
                       "C1-key": {"store": "file", "raises": RuntimeError("boom")}, "C2": {"authorized": False},
                       "adversary": {"adversary": {"note": "x"}, "metadata": {"b": [1, {"c": None}], "a": "é"}}}.items():
        [record] = observe(spec).records
        out[name] = hashlib.sha256(canonical_json({**record, "timestamp": "T"}).encode("utf-8")).hexdigest()[:16]
    return out


# ---- control, rivals, mutants -------------------------------------------------------------------------------------------
WF = "workflow.py"
RESERVE = '                holder_token = finished(self.reservations.reserve(idempotency_key, lease_s), "reserve", before_effect=True)\n'
MUTANTS = {  # each registered change reverted alone (P6); the last three belong to the additions
    "1 nesting limit off": [(WF, "if deeper_than(record.to_dict(), MAX_RECORD_DEPTH):", "if False:")],
    "1 no spare frames": [(WF, "SPARE_FRAMES = 150", "SPARE_FRAMES = 0")],
    "1 record not serialised first": [(WF, "        _from_deeper(SPARE_FRAMES, lambda: record.record_digest)\n", "")],
    "2 error text taken as it is": [(WF, "error = recordable_text(exc) or type(exc).__name__", "error = str(exc)")],
    "3 only Exception is recorded": [(WF, "except BaseException as exc:  # NR-1", "except Exception as exc:  # NR-1")],
    "4 a failed complete() skips the record": [(WF, "            finally:  # NR-1: and a failed complete() cannot lose the record\n"
                                                    "                self._record(evidence)\n",
                                                "            except ZeroDivisionError:\n                pass\n"
                                                "            self._record(evidence)\n")],
    "5 ledger path relative": [("file_ledger.py", "Path(path).absolute()", "Path(path)")],
    "5 anchored ledger path relative": [("anchored_file_ledger.py", "self._path = Path(path).absolute()", "self._path = Path(path)")],
    "5 anchor path relative": [("anchored_file_ledger.py", "Path(anchor_path).absolute()", "Path(anchor_path)")],
    "5 lock path relative": [("anchored_file_ledger.py", "Path(lock_path).absolute()", "Path(lock_path)")],
    "5 reservation directory relative": [("idempotency.py", "Path(directory).absolute()", "Path(directory)")],
    "6 executed asks for a result": [(WF, 'self.decision.decision == "ALLOW" and self.evidence.metadata.get("execution_status") == "SUCCEEDED"',
                                      "self.execution_result is not None")],
    "6 executed ignores the decision": [(WF, 'self.decision.decision == "ALLOW" and self.evidence', "self.evidence")],
    "added: record written after the key moves": [(WF, "                finally:\n                    self._record(failed)\n",
                                                   "                self._record(failed)\n")],
    "added: key taken before the check": [
        (WF, "            succeeded = _success_record(evidence, idempotency_key)\n", ""),
        (WF, RESERVE, RESERVE +
         "            succeeded = _success_record(evidence, idempotency_key)\n")],
}
SERIALISE_FIRST = [e for name, edits in MUTANTS.items() if name[0] in "23456" and "decision" not in name for e in edits] + MUTANTS[
    "added: record written after the key moves"]


def edited_package(tmp, edits=(), files=()):
    """A copy of the package with whole files replaced, then (file, old, new) edits applied. Each old text must occur exactly once."""
    target = os.path.join(tmp, "sovereign_veritas")
    shutil.copytree(os.path.join(ROOT, "sovereign_veritas"), target, ignore=shutil.ignore_patterns("__pycache__"))
    for name in files:
        shutil.copy(os.path.join(BEFORE, name), os.path.join(target, name))
    for name, old, new in edits:
        p = os.path.join(target, name)
        with open(p, encoding="utf-8") as fh:
            text = fh.read()
        if text.count(old) != 1:
            raise LookupError(f"{name}: the text to replace occurs {text.count(old)} times: {old[:60]!r}")
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(text.replace(old, new))
    return tmp


def rerun(args, edits=(), files=()):
    with tempfile.TemporaryDirectory(prefix="nr1-pkg-") as tmp:
        edited_package(tmp, edits, files)
        p = subprocess.run([sys.executable, os.path.abspath(__file__), *args], env={**os.environ, "NR1_PACKAGE": tmp}, text=True,
                           capture_output=True, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def main(argv):
    if "--before" in argv and PACKAGE == ROOT:
        code, out = rerun(["--before"], files=sorted(os.listdir(BEFORE)))
        print(out, end="")
        return code
    if "--rivals" in argv:
        return rivals()
    if "--mutants" in argv:
        return mutants()
    if "--cells" in argv:
        first = {"ledger_first": True} if "--ledger-first" in argv else {}
        later = {n: len(x) for n in (46, 480) for x in [later_runs(n, **first)] if x}
        print(json.dumps({"rows": matrix(**first), "lost": depths(**first)[1], "later": later}))
        return 0
    before, dev, after_nr2 = "--before" in argv, "--dev" in argv, "--after-nr2" in argv
    if "--show" in argv:
        for seed in range(900001, 900001 + int(argv[argv.index("--show") + 1])):
            said, spec = draw(seed)
            o = observe(spec)
            print(seed, {k: v for k, v in said.items() if v}, "->", o.effects, o.status, o.ended, "executed", o.executed)
        return 2
    print(f"NR-1 | {'BEFORE the change' if before else 'registered run'}{' (dev seeds)' if dev else ''}{', C3 as after NR-2' if after_nr2 else ''} | python {sys.version.split()[0]}")
    rows = matrix(after=not before, cases=CASES_AFTER_NR2 if after_nr2 else CASES)
    for r in rows:
        print(f"  {r[0]:<3} {r[1]:<7} effects={r[2]} records={r[3]} {str(r[4]):<15} {r[5]:<20} executed={r[6]!s:<5} "
              f"{'as registered' if r[7] else 'DIFFERS'}")
    (deepest, lost, runs), planned = depths(), plan(None)
    print(f"  N1  depths 1..1000: deepest that runs {deepest}; effect without a record at {lost or 'none'}; depth 5 runs: {runs[0]}, "
          f"depth 200 runs: {runs[1]}")
    later = {first: later_runs(first) for first in (5, 46, 200, 480)}
    print("  N2  a harmless run after one nested N deep loses its record: "
          + "; ".join(f"N={n}: {f'{len(x)} of 951 stack depths, from {x[0]} on' if x else 'never'}" for n, x in later.items()))
    print(f"  R2  three-step plan, executor returns None: {planned}")
    cells = (all(r[7] for r in rows) and planned == PLANS["before" if before else "after"] and bool(lost) == before
             and any(later.values()) == before and runs == [True, before])
    if after_nr2:
        guarded = a_refused_result_is_not_executed()
        cells = cells and guarded
        print(f"  a refused result whose record claims SUCCEEDED is not executed: {guarded}{'' if guarded else '  DIFFERS'}")
    if "--matrix-only" in argv:
        return 0 if cells else 1
    search_rows, bad, after_effect, carried, never = search(range(900001, 900401) if dev else range(1, 4001))
    print(f"  search: {len(search_rows)} runs, {sum(r[0] for r in search_rows)} with an effect, {carried} of those carried a bad value")
    print("  after an effect: " + " ".join(f"{k}={v}" for k, v in sorted(after_effect.items())))
    print(f"  violations: {len(bad)}  {dict(Counter(v for b in bad for v in b[1]))}")
    for b in bad[:4]:
        print(f"    seed {b[0]} {b[1]} {({k: v for k, v in b[2].items() if v})} -> {b[3]}")
    gold = golden()
    if not GOLDEN:
        print(f"  record digests: {gold}")
    if never:
        print(f"INCONCLUSIVE: never seen after an effect: {never}")
        return 2
    if before:
        held = {"P3 matrix": cells, "P3 at least 100 violations": len(bad) >= 100, "P4": gold == GOLDEN}
    else:
        held = {"P1": cells, "P2": not bad, "P4": gold == GOLDEN}
    for k, v in held.items():
        print(f"  {k:<28} {'HELD' if v else 'REFUTED'}")
    digest = hashlib.sha256(json.dumps([rows, planned, search_rows], sort_keys=True).encode()).hexdigest()
    print(f"VERDICT {sum(held.values())} of {len(held)} as registered{' for the code before the change' if before else ''}")
    print(f"DIGEST {digest}")
    if dev:
        return 2
    if before:
        return 1  # the control: this code has the defect, whatever was predicted about it
    if afl.fcntl is None:  # P2 and P4 need flock, so the digest is another one on Windows
        return 0 if all(held.values()) else 1
    recorded = RECORDED_AFTER_NR2 if after_nr2 else RECORDED
    print(f"RECORDED {'none yet' if recorded is None else 'MATCH' if digest == recorded else 'MISMATCH'}")
    return 0 if all(held.values()) and recorded in (None, digest) else 1


def rivals():
    """Which cases still have an effect and no record at all, for the two cheaper alternatives."""
    want = {"serialise first, nothing else": ["E1", "E2", "E3", "E4", "E5", "E6", "E7", "K1", "O1", "O2", "P1", "P2", "P3"],
            "write to the ledger first": []}
    arms = {"serialise first, nothing else": rerun(["--cells"], SERIALISE_FIRST),
            "write to the ledger first": rerun(["--cells", "--ledger-first"], files=sorted(os.listdir(BEFORE)))}
    ok = True
    for name, (code, out) in arms.items():
        if code != 0:
            print(f"COULD NOT RUN {name}: {out[-600:]}")
            return 2
        cells = json.loads(out)
        lost = sorted({r[0] for r in cells["rows"] if r[2] and not r[3]})
        print(f"  {name}: effect and no record in {lost or 'no case'}; nesting depths {cells['lost'] or 'none'}; later runs "
              f"{cells['later'] or 'none'}; most records per run {max(r[3] for r in cells['rows'])}; R1 executed "
              f"{[r[6] for r in cells['rows'] if r[0] == 'R1']}")
        ok &= lost == [w for w in want[name] if w != "P2" or afl.fcntl is not None] and not cells["lost"] and not cells["later"]
    print(f"VERDICT rivals {'as registered' if ok else 'NOT as registered'}")
    return 0 if ok else 1


def mutants():
    command = ["--matrix-only", "--after-nr2"]  # otherwise C3 alone would "kill" every one of them
    code, out = rerun(command)
    if code != 0:
        print(f"COULD NOT RUN: the unchanged copy fails, so KILLED would mean nothing\n{out[-800:]}")
        return 2
    with ThreadPoolExecutor(4) as pool:
        results = dict(zip(MUTANTS, pool.map(lambda edits: rerun(command, edits), MUTANTS.values())))
    for name, (code, out) in results.items():
        cells = sorted({line.split()[0] for line in out.splitlines() if "DIFFERS" in line})
        print(f"  {name:<44} {'KILLED' if code == 1 else 'SURVIVED' if code == 0 else f'ERROR {code}'}  {' '.join(cells)}")
    alive = [n for n, (code, _) in results.items() if code != 1]
    print(f"VERDICT {len(results) - len(alive)} of {len(results)} killed")
    return 0 if not alive else 1


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except LookupError as exc:  # a mutant whose text is gone: nothing was tested, which is not the same as a refutation
        print(f"COULD NOT RUN: {exc}")
        sys.exit(2)
