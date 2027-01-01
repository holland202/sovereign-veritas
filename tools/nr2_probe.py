#!/usr/bin/env python3
"""NR-2 probe: records of things that did not happen (registration: docs/NR2_PREREG.md, 0f6f1e5, pushed before this file or the change
existed; docs/NR2_AMENDMENT1.md, 8e3cde9, pushed before the change existed).

  python tools/nr2_probe.py            registered run: promises, names, ordinary values. Exit 0 iff P1, P2, P3, P7 and P8 hold
  python tools/nr2_probe.py --before   the same on the code before the change (results/nr2/before/). Must exit 1 (P4)
  python tools/nr2_probe.py --rivals   the three rival arms

What really happened is counted in the components themselves, never read from Sovereign Veritas. Records are read back from the ledger file.
Nothing waits for time to pass: work that a component handed to somebody else is held until run() has ended. Stdlib only.
Exit: 0 as registered | 1 a prediction refuted | 2 could not run.
"""
import asyncio
import contextlib
import functools
import hashlib
import inspect
import json
import os
import shutil
import sys
import tempfile
import threading
import warnings
from concurrent.futures import Future, ThreadPoolExecutor
from unittest.mock import AsyncMock, MagicMock, Mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "tools")]
sys.dont_write_bytecode = True

import nr1_probe  # noqa: E402
from mutant_copies import in_copy  # noqa: E402
from sovereign_veritas.capability import Capability, CapabilityRegistry  # noqa: E402
from sovereign_veritas.decision import Gate  # noqa: E402
from sovereign_veritas.evidence import LedgerSink  # noqa: E402
from sovereign_veritas.execution import ExecutionJournal  # noqa: E402
from sovereign_veritas.file_ledger import FileLedger  # noqa: E402
from sovereign_veritas.governance import CapabilityGovernor  # noqa: E402
from sovereign_veritas.idempotency import FileReservations, MemoryReservations  # noqa: E402
from sovereign_veritas.interfaces.contracts import ActionProposal, Prediction  # noqa: E402
from sovereign_veritas.planner import BoundedMultiStepPlanner, BoundedPlan, PlanStep  # noqa: E402
from sovereign_veritas.runtime import RuntimeState  # noqa: E402
from sovereign_veritas.verifier_registry import VerifierRegistry  # noqa: E402
from sovereign_veritas.workflow import JOURNAL_SCOPE, EvidenceWorkflow  # noqa: E402

BEFORE = os.path.join(ROOT, "results", "nr2", "before")
RECORDED = "e687bcf2d972eab683fbb6a45c0f107c61ce50053e10908b665251fa96e846c7"  # results/nr2/run_registered.txt
warnings.filterwarnings("ignore", message=".*was never awaited", category=RuntimeWarning)  # that is the subject here
LIMIT = 60  # seconds: only so that a wrong kernel that waits for held work ends with a wrong answer instead of never
RUNTIME = RuntimeState("probe", "3")
ACTION = ActionProposal("pay", "transfer", {})

# ---- the ten kinds ------------------------------------------------------------------------------------------------------
DECLARED = ("async def", "yield", "async def + yield", "AsyncMock")
RETURNED = ("returns a coroutine", "async __call__", "queued future", "running future", "asyncio task")
FUNCTION = "a function"
KINDS = (*DECLARED, *RETURNED, FUNCTION)
COMES_LATER = ("queued future", "running future", "asyncio task")  # unless somebody stops it
SOUND = "sound"  # the control: the same scene with the correct method


class Held:
    """Work that a component handed to somebody else. It stays undone until release(), which is "later": run() has ended."""

    def __init__(self, hold=True):
        self.gate, self.pools, self.tasks = threading.Event(), [], []
        if not hold:
            self.gate.set()

    def _pool(self):
        self.pools.append(ThreadPoolExecutor(1))
        return self.pools[-1]

    def queued(self, work):
        pool = self._pool()
        pool.submit(self.gate.wait, LIMIT)  # its only thread is busy
        return pool.submit(work)

    def running(self, work):
        started = threading.Event()

        def go():
            started.set()
            self.gate.wait(LIMIT)
            return work()

        future = self._pool().submit(go)
        started.wait(LIMIT)
        return future

    def task(self, coroutine):
        self.tasks.append(asyncio.get_running_loop().create_task(coroutine))
        return self.tasks[-1]

    def release(self):
        self.gate.set()
        for pool in self.pools:
            pool.shutdown()


def promising(kind, f, held):
    """The correct method f, changed so that it returns before its work is done."""
    async def coroutine(*a, **k):
        return f(*a, **k)

    def generator(*a, **k):
        yield f(*a, **k)

    async def async_generator(*a, **k):
        yield f(*a, **k)

    class AsyncCall:
        async def __call__(self, *a, **k):
            return f(*a, **k)

    return {
        SOUND: f,
        "async def": coroutine,
        "yield": generator,
        "async def + yield": async_generator,
        "AsyncMock": AsyncMock(side_effect=f),
        "returns a coroutine": lambda *a, **k: coroutine(*a, **k),
        "async __call__": AsyncCall(),
        "queued future": lambda *a, **k: held.queued(lambda: f(*a, **k)),
        "running future": lambda *a, **k: held.running(lambda: f(*a, **k)),
        "asyncio task": lambda *a, **k: held.task(coroutine(*a, **k)),
        FUNCTION: lambda *a, **k: lambda: f(*a, **k),
        "a pair with a coroutine": lambda *a, **k: (coroutine(*a, **k), None),  # only for execute_attempt
    }[kind]


def waited(f):
    """Rival "wait for it": for somebody who knows that f is asynchronous. Finishes the work before it returns."""
    def call(*a, **k):
        value = f(*a, **k)
        if inspect.isasyncgen(value):
            async def last():
                out = None
                async for out in value:
                    pass
                return out
            return asyncio.run(last())
        if inspect.isgenerator(value):
            out = None
            for out in value:
                pass
            return out
        if inspect.isawaitable(value):
            async def wait():
                return await value
            return asyncio.run(wait())
        return value.result() if isinstance(value, Future) else value
    return call


# ---- one scene ----------------------------------------------------------------------------------------------------------
class Parts:
    """Every role but sink and store. Correct, synchronous, and counting what it really did."""

    def __init__(self):
        self.effects = self.observed = 0

    def observe(self):
        self.observed += 1
        return "o"

    def predict(self, observation):
        return Prediction(value=1, uncertainty=0.1)

    def verify(self, observation, prediction):
        return {"status": "PASS"}

    def attack(self, observation, prediction):
        return {"found": 0}

    def execute(self, action):
        self.effects += 1
        return "ok"


class Told(Parts):
    def execute_attempt(self, action, context):
        self.effects += 1
        return "ok", None


@contextlib.contextmanager
def scratch():
    d = os.path.realpath(tempfile.mkdtemp(prefix="nr2-"))
    try:
        yield d
    finally:
        shutil.rmtree(d, ignore_errors=True)


def ledger_at(d):
    return LedgerSink(FileLedger(os.path.join(d, "ledger.jsonl")))


def ledger_text(d):
    path = os.path.join(d, "ledger.jsonl")
    if not os.path.exists(path):
        return ""
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def written(d):
    """The records in the ledger file."""
    return [json.loads(line)["record"] for line in ledger_text(d).splitlines()]


def statuses(d):
    return [r["metadata"].get("execution_status") for r in written(d)]


def how(call):
    """(how the call ended, what it returned). "refused" is a promise of its own: nothing ran."""
    try:
        return "returned", call()
    except Exception as exc:
        return "refused" if "refused before execution" in str(exc) else type(exc).__name__, None


METHODS = {"executor": "execute", "execute_attempt": "execute_attempt", "sink": "record", "has_record": "has_record", "reserve": "reserve",
           "complete": "complete", "unknown": "unknown", "sensor": "observe", "predictor": "predict", "verifier": "verify",
           "adversary": "attack", "gate": "evaluate", "capability registry": "get", "verifier registry": "validation"}


def scene(d, held, component, kind, setting, authorized=True, wait=False):
    """A generator with two halves. First every run() of one workflow whose `component` only promises; then, "later", what became of it."""
    parts, sink = (Told if component == "execute_attempt" else Parts)(), ledger_at(d)
    store = FileReservations(os.path.join(d, "keys")) if setting == "file store" else None
    journal = ExecutionJournal(os.path.join(d, "journal")) if setting == "journal" else None
    gate, capabilities, verifiers = Gate(), CapabilityRegistry(), VerifierRegistry()
    capabilities.register(Capability("pay", authorized=True))
    verifiers.register("v", parts)
    verifiers.record_probe("v", passed=True)
    owner = {"sink": sink, "has_record": sink, "reserve": store, "complete": store, "unknown": store, "gate": gate,
             "capability registry": capabilities, "verifier registry": verifiers}.get(component, parts)
    changed = promising(kind, getattr(owner, METHODS[component]), held)
    setattr(owner, METHODS[component], waited(changed) if wait else changed)
    workflow = EvidenceWorkflow(sensor=parts, predictor=parts, verifier=parts, executor=parts, evidence_sink=sink, gate=gate, reservations=store,
                                journal=journal, adversary=parts if component == "adversary" else None,
                                capability_registry=capabilities if component == "capability registry" else None,
                                verifier_registry=verifiers if component == "verifier registry" else None)

    def key():
        return store.state("K") if store else journal.state(journal.intent_id(*JOURNAL_SCOPE, "K")) if journal else None

    ended, executed = [], []
    for n in range(1 if setting == "no key" or component == "sink" else 2):
        end, result = how(lambda: workflow.run(
            record_id=f"r{n}", input_digest="d", capability=Capability("pay", authorized=authorized), runtime=RUNTIME, action=ACTION,
            verifier_id="v" if component == "verifier registry" else None, idempotency_key=None if setting == "no key" else "K"))
        ended.append(end)
        executed.append(None if result is None else result.executed)
    seen = {"ended": ended, "executed": executed, "effects": parts.effects, "observed": parts.observed, "status": statuses(d)}
    if component not in ("sink", "has_record"):
        seen["key"] = key()
    yield
    seen["later_effects"] = parts.effects - seen["effects"]
    seen["later_records"] = len(written(d)) - len(seen["status"])
    if component == "sink" and journal:
        sound = Parts()
        EvidenceWorkflow(sensor=sound, predictor=sound, verifier=sound, executor=sound, evidence_sink=ledger_at(d), journal=journal).recover()
        seen["after_recover"] = len(written(d))
    yield seen


def in_two_halves(kind, held, steps):
    """Run a scene. An asyncio task needs a running event loop, so that kind calls the workflow from inside one."""
    if kind != "asyncio task":
        next(steps)
        held.release()
        return next(steps)

    async def inside():
        next(steps)
        await asyncio.gather(*held.tasks, return_exceptions=True)
        return next(steps)
    return asyncio.run(inside())


def observe(component, kind, setting, **how_else):
    with scratch() as d:
        held = Held(hold=not how_else.get("wait"))
        return in_two_halves(kind, held, scene(d, held, component, kind, setting, **how_else))


class Dies(Parts):
    """The effect happens, and the process ends before anything is written: on disk, a dispatched attempt without a record."""

    def execute(self, action):
        self.effects += 1
        raise SystemExit("the process dies here")


def journaled(d, parts, sink=None):
    return EvidenceWorkflow(sensor=parts, predictor=parts, verifier=parts, executor=parts, evidence_sink=sink or ledger_at(d),
                            journal=ExecutionJournal(os.path.join(d, "journal")))


def a_process_died(d):
    """(intent, attempt) of an effect whose process is gone. The end of the process is simulated; X9 tested it with real ones."""
    sink = ledger_at(d)
    sink.record = Mock(side_effect=OSError("the process is gone"))
    with contextlib.suppress(OSError):
        journaled(d, Dies(), sink).run(record_id="lost", input_digest="d", capability=Capability("pay", authorized=True), runtime=RUNTIME,
                                       action=ACTION, idempotency_key="lost")
    journal = ExecutionJournal(os.path.join(d, "journal"))
    [intent] = journal.intents()
    if journal.state(intent) != "DISPATCHED" or written(d):
        raise RuntimeError("the scene is not what it should be: a dispatched attempt without a record")
    return intent, journal.events(intent)[-1]["attempt_id"]


def recover_with(kind):
    """The sink only promises, and it is recover() that needs it."""
    with scratch() as d:
        intent, _ = a_process_died(d)
        sink = ledger_at(d)
        sink.record = promising(kind, sink.record, Held())
        said = ""
        try:
            end = f"returned {len(journaled(d, Parts(), sink).recover())}"
        except Exception as exc:
            end, said = "refused" if "refused before execution" in str(exc) else type(exc).__name__, str(exc)
        first = len(written(d))
        journaled(d, Parts()).recover()
        return {"ended": [end], "names_the_intent": intent[:12] in said, "records": first, "after_recover": len(written(d))}


def plan(kind):
    """A plan of three steps. [effects, steps it says were executed, steps with a result, completed]"""
    with scratch() as d:
        parts, registry = Parts(), CapabilityRegistry()
        parts.execute = promising(kind, parts.execute, Held())
        registry.register(Capability("pay", authorized=True, max_steps=3))
        workflow = EvidenceWorkflow(sensor=parts, predictor=parts, verifier=parts, executor=parts, evidence_sink=ledger_at(d))
        steps = tuple(PlanStep(record_id=f"s{i}", input_digest="d", capability_name="pay", action=ACTION) for i in range(3))
        out = BoundedMultiStepPlanner(workflow=workflow, registry=registry, runtime=RUNTIME).run(BoundedPlan(steps))
        return {"plan": [parts.effects, out.steps_executed, out.steps_attempted, out.completed]}


GOVERNED = ("authorize", "authorize something unregistered", "revoke")


def governor_with(sink, what, **more):
    """(the registry, the call to make on a CapabilityGovernor with this sink). Only "pay" is registered."""
    registry = CapabilityRegistry()
    registry.register(Capability("pay", authorized=what == "revoke"))
    governor = CapabilityGovernor(registry, sink)
    return registry, lambda: (governor.revoke if what == "revoke" else governor.authorize)(
        "other" if what == "authorize something unregistered" else "pay", record_id="r", input_digest="d", reason="why", **more)


def governor_scene(d, held, kind, what):
    sink = ledger_at(d)
    sink.record = promising(kind, sink.record, held)
    registry, call = governor_with(sink, what)
    before = registry.get("pay")
    seen = {"ended": [how(call)[0]], "records": len(written(d)), "changed": registry.get("pay") != before}
    yield
    seen["later_records"] = len(written(d)) - seen["records"]
    yield seen


def governor_sink(kind, what):
    """Amendment 1: it is the governor's sink that only promises."""
    with scratch() as d:
        held = Held()
        return in_two_halves(kind, held, governor_scene(d, held, kind, what))


# ---- the promise table, as registered -----------------------------------------------------------------------------------
SETTINGS = {"executor": ("no key", "file store", "journal"), "sink": ("no key", "journal"), "reserve": ("file store",),
            "complete": ("file store",), "sensor": ("no key",)}
OTHERS = ("predictor", "verifier", "adversary", "gate", "has_record", "capability registry", "verifier registry")
ATTEMPTS = ("async def", "returns a coroutine", "a pair with a coroutine")
JUDGED = [*((c, k, s) for c, settings in SETTINGS.items() for s in settings for k in KINDS), *(("execute_attempt", k, "journal") for k in ATTEMPTS)]
ROWS = [*JUDGED, ("sink, refused run", "returns a coroutine", "no key"), ("sink, recover()", "async def", "journal"),
        ("sink, recover()", "returns a coroutine", "journal"), *((c, "async def", "no key") for c in OTHERS), ("plan", "async def", "no key")]


def look(component, kind, setting):
    if component == "sink, refused run":
        return observe("sink", kind, setting, authorized=False)
    if component == "sink, recover()":
        return recover_with(kind)
    return plan(kind) if component == "plan" else observe(component, kind, setting)


def registered(component, kind, setting, after):
    """What the registration says about one cell. Only what it names is here, and only that is compared: `first` and `second` are how the runs
    ended. (My first version also compared how the two runs of `reserve` end on the old code, which the registration does not say.)"""
    declared, returned, later = after and kind in DECLARED, after and kind in RETURNED, int(kind in COMES_LATER)
    keyed = {} if setting == "no key" else {"second": "refused"}
    if component == "executor":
        if declared:
            return {"first": "refused", "effects": 0, "later_effects": 0, "status": [], "key": None}
        if returned:
            return {"first": "UnfinishedWork", "effects": 0, "later_effects": int(kind == "running future"), "status": ["UNKNOWN"], **keyed}
        return {"first": "returned", "effects": 0, "later_effects": later, "status": ["SUCCEEDED"]}
    if component == "execute_attempt":
        if after:
            return {"first": "refused", "status": []} if kind == "async def" else {"first": "UnfinishedWork", "status": ["UNKNOWN"]}
        return {"first": "returned", "status": ["SUCCEEDED"]} if kind == "a pair with a coroutine" else {"first": "TypeError", "status": ["UNKNOWN"]}
    if component == "sink":
        if declared:
            return {"first": "refused", "effects": 0}
        if returned:
            return {"first": "UnfinishedWork", "effects": 1, "status": [], "later_records": later,
                    **({"after_recover": 1} if setting == "journal" else {})}
        return {"first": "returned", "effects": 1, "status": [], "later_records": later}
    if component == "sink, refused run":
        return {"first": "UnfinishedWork" if after else "returned", "status": []}
    if component == "sink, recover()":
        if after:
            return {"first": "refused" if kind == "async def" else "JournalCorrupt", "names_the_intent": kind != "async def", "records": 0,
                    "after_recover": 1}
        return {"first": "returned 1", "records": 0}
    if component == "reserve":
        return {"first": "refused", "second": "refused", "effects": 0} if declared or returned else {"effects": 2}
    if component == "complete":
        if declared:
            return {"first": "refused", "effects": 0, **keyed}
        return {"first": "UnfinishedWork" if returned else "returned", "effects": 1, "status": ["SUCCEEDED"], **keyed}
    if component == "sensor":
        return {"first": "refused", "effects": 0} if after and kind not in ("yield", FUNCTION) else {"effects": 1, "observed": 0}
    if component == "plan":
        return {"plan": [0, 0, 0, False] if after else [0, 3, 3, True]}
    return {"error": True, "effects": 0}  # the seven others, before and after


def agrees(seen, want):
    ended = seen.get("ended", [None])
    said = {**seen, "first": ended[0], "second": ended[-1], "error": ended[0] != "returned"}
    return all(said[field] == value for field, value in want.items())


def registered_governor(kind, what, after):
    """The same for the governor's sink (Amendment 1)."""
    if after and kind in DECLARED:
        return {"first": "refused", "records": 0, "later_records": 0, "changed": False}
    if after and kind in RETURNED:
        return {"first": "UnfinishedWork", "records": 0, "later_records": int(kind == "running future"), "changed": False}
    return {"first": "returned", "records": 0, "later_records": int(kind in COMES_LATER), "changed": what != "authorize something unregistered"}


def violations(seen):
    """The five rules, which know nothing of the table."""
    total, done = seen["effects"] + seen["later_effects"], seen["status"]
    return [rule for rule, broken in {
        "V1": "SUCCEEDED" in done and seen["effects"] == 0,
        "V2": seen["effects"] > 0 and not done and seen["ended"][0] == "returned",
        "V3": len(seen["ended"]) == 2 and total > 1,
        "V4": seen["effects"] > 0 and seen["observed"] == 0,
        "V5": "FAILED" in done and seen["later_effects"] > 0}.items() if broken]


UNRECORDED_CHANGES = {False: 20, True: 2}  # V6, only for the governor: the registry was changed and there was no record when the call ended
COUNTS = {False: {"V1": 31, "V2": 20, "V3": 10, "V4": 10, "V5": 0}, True: {"V1": 3, "V2": 2, "V3": 1, "V4": 2, "V5": 0}}
CONTROLS = [*((c, SOUND, s) for c, settings in SETTINGS.items() for s in settings), ("execute_attempt", SOUND, "journal"),
            ("unknown", SOUND, "file store"), *((c, SOUND, "no key") for c in OTHERS)]


def controls():
    """Every scene with the correct method is an ordinary run, so what the table shows is due to the promise and not to the scene."""
    wrong = []
    for row in CONTROLS:
        seen = observe(*row)
        two = len(seen["ended"]) == 2
        if (seen["ended"], seen["effects"], seen["status"], violations(seen)) != (["returned", "refused"][:1 + two], 1, ["SUCCEEDED"], []):
            wrong.append((row, seen))
    refused = observe("sink", SOUND, "no key", authorized=False)
    if (refused["ended"], refused["effects"], refused["status"]) != (["returned"], 0, [None]):
        wrong.append(("sink, refused run", refused))
    if recover_with(SOUND) != {"ended": ["returned 1"], "names_the_intent": False, "records": 1, "after_recover": 1}:
        wrong.append("sink, recover()")
    if plan(SOUND) != {"plan": [3, 3, 3, True]}:
        wrong.append("plan")
    for what in GOVERNED:
        if governor_sink(SOUND, what) != {"ended": ["returned"], "records": 1, "changed": what != "authorize something unregistered", "later_records": 0}:
            wrong.append(("governor", what))
    return wrong


# ---- the name tables ----------------------------------------------------------------------------------------------------
NAMES = ("execution_status", "execution_error", "idempotency_key", "adversarial", "capability_source", "caller_capability_differs_from_registry",
         "execution_journal", "recovered_from_journal", "governance_action")
MARK = "the caller says so"


class Denies(dict):
    def __contains__(self, name):
        return False


FORMS = {"dictionary": dict, "pairs": lambda m: list(m.items()), "denies": Denies, "late": dict}


def named(name, form, authorized):
    """[how the run ended, effects, records, whether the sensor was asked, whether the caller's value stands in the record]"""
    with scratch() as d:
        parts, claim = Parts(), {name: MARK}
        metadata = FORMS[form]({} if form == "late" else claim)
        if form == "late":
            observe_, parts.observe = parts.observe, lambda: metadata.update(claim) or observe_()
        end, _ = how(lambda: EvidenceWorkflow(sensor=parts, predictor=parts, verifier=parts, executor=parts, evidence_sink=ledger_at(d)).run(
            record_id="r", input_digest="d", capability=Capability("pay", authorized=authorized), runtime=RUNTIME, action=ACTION, metadata=metadata))
        records = written(d)
        return [end, parts.effects, len(records), bool(parts.observed), any(r["metadata"].get(name) == MARK for r in records)]


class Sly(str):
    """Denies being equal to its own text, which is what JSON writes (Amendment 1)."""
    __hash__ = str.__hash__

    def __eq__(self, other):
        return self is other


def sly(name, authorized):
    """The fifth form: [how the run ended, effects, whether the sensor was asked, whether the caller's words are in the ledger file]"""
    with scratch() as d:
        parts = Parts()
        end, _ = how(lambda: EvidenceWorkflow(sensor=parts, predictor=parts, verifier=parts, executor=parts, evidence_sink=ledger_at(d)).run(
            record_id="r", input_digest="d", capability=Capability("pay", authorized=authorized), runtime=RUNTIME, action=ACTION,
            metadata={Sly(name): MARK}))
        return [end, parts.effects, bool(parts.observed), MARK in ledger_text(d)]


def governed(name, what):
    """[how the call ended, records, whether the caller's value stands, whether the registry is as it was]"""
    with scratch() as d:
        registry, call = governor_with(ledger_at(d), what, metadata={name: MARK})
        before = registry.get("pay")
        end, records = how(call)[0], written(d)
        return [end, len(records), any(r["metadata"].get(name) == MARK for r in records), registry.get("pay") == before]


FORGERIES = {  # what another run says about the lost attempt: (its metadata, does the Gate allow that run)
    "not at all": (lambda intent, attempt: None, True),
    "in a dictionary": (lambda intent, attempt: {"execution_journal": {"intent": intent, "attempt_id": attempt}}, True),
    "in pairs": (lambda intent, attempt: [("execution_journal", {"intent": intent, "attempt_id": attempt})], True),
    "in pairs, refused run": (lambda intent, attempt: [("execution_journal", {"intent": intent, "attempt_id": attempt})], False),
    "with an intent that does not exist": (lambda intent, attempt: [("execution_journal", {"intent": "nobody", "attempt_id": attempt})], False),
}


def forged(name):
    """[what recover() did, what a second recover() did, how often the lost effect is recorded]"""
    says, authorized = FORGERIES[name]
    with scratch() as d:
        lost = a_process_died(d)
        how(lambda: journaled(d, Parts()).run(record_id="other", input_digest="d", capability=Capability("pay", authorized=authorized),
                                              runtime=RUNTIME, action=ACTION, idempotency_key="other", metadata=says(*lost)))
        ends = [f"{end} {[r.record_id for r in out or []]}" for end, out in (how(journaled(d, Parts()).recover) for _ in range(2))]
        return [*ends, sum(r["record_id"] == "lost" for r in written(d))]


def name_tables():
    return {"workflow": {f"{name} | {form} | {'allowed' if ok else 'refused'}": named(name, form, ok)
                         for form in FORMS for name in NAMES for ok in (True, False)},
            "governor": {f"{name} | {what}": governed(name, what) for what in GOVERNED for name in NAMES},
            "recovery": {name: forged(name) for name in FORGERIES}}


def names_as_registered(tables, after):
    """[(what, whether it is as registered, what was seen)]"""
    stands = {form: sum(row[4] for cell, row in tables["workflow"].items() if f"| {form} |" in cell) for form in FORMS}
    governor = sum(row[2] for row in tables["governor"].values())
    recovery = tables["recovery"]
    found, nothing = ["returned ['lost']", "returned []", 1], ["returned []", "returned []", 0]
    if not after:
        return [("the caller's value stands", stands == {"dictionary": 11, "pairs": 15, "denies": 15, "late": 15}, stands),
                ("governor", governor == 24, governor),
                ("recovery", recovery == dict(zip(FORGERIES, [found, found, found, nothing, ["JournalCorrupt []", "JournalCorrupt []", 0]])), recovery)]
    refused = [row for cell, row in tables["workflow"].items() if "| late |" not in cell]
    late = {cell: row for cell, row in tables["workflow"].items() if "| late |" in cell}
    return [("the caller's value stands", not any(stands.values()), stands),
            ("the first three forms are refused before anything runs", all(row == ["refused", 0, 0, False, False] for row in refused), len(refused)),
            ("the late entry is not recorded and the run goes on",
             all(row == ["returned", int("allowed" in cell), 1, True, False] for cell, row in late.items()), len(late)),
            ("governor", all(row == ["refused", 0, False, True] for row in tables["governor"].values()), governor),
            ("recovery", all(row == found for row in recovery.values()), recovery)]


# ---- P3: nothing legitimate is refused or changed -----------------------------------------------------------------------
async def _slow(*a, **k):
    return "ok"


@functools.wraps(_slow)
def _waits(*a, **k):
    return asyncio.run(_slow(*a, **k))


def ordinary_values():
    return {"None": None, "0": 0, "empty text": "", "bytes": b"x", "empty list": [], "dictionary": {"ok": True}, "tuple": (1, 2), "set": {1},
            "object": object(), "exception": ValueError("returned, not raised"), "Mock": Mock(), "MagicMock": MagicMock(),
            "iterator": iter([1]), "map": map(str, [1]), "a wrapper that waits": _waits}


RETURNS_AT = ("observe", "reserve", "execute", "complete", "record")
SIMILAR = {"execution_statuses": 1, "Execution_status": 2, " execution_status": 3, "status": "SUCCEEDED", "journal": {"execution_journal": {"intent": "i"}},
           "names": ["idempotency_key", "governance_action"], "nested": {"execution_status": "SUCCEEDED"}, "evidence_quality": 0.9, "step_count": 1}


def ordinary(name, method):
    """A run in which `method` does its work and then returns an ordinary value of this kind. Whether everything is as with "ok"."""
    value = ordinary_values()[name]
    with scratch() as d:
        parts, sink, store = Parts(), ledger_at(d), MemoryReservations()
        owner = {"reserve": store, "complete": store, "record": sink}.get(method, parts)
        sound = getattr(owner, method)
        if value is _waits:
            @functools.wraps(_slow)  # looks asynchronous to whoever follows __wrapped__, and is not
            def changed(*a, **k):
                sound(*a, **k)
                return _waits()
            value = "ok"
        else:
            def changed(*a, **k):
                sound(*a, **k)
                return value
        setattr(owner, method, changed)
        workflow = EvidenceWorkflow(sensor=parts, predictor=parts, verifier=parts, executor=parts, evidence_sink=sink, reservations=store)

        def run(record_id):
            return how(lambda: workflow.run(record_id=record_id, input_digest="d", capability=Capability("pay", authorized=True), runtime=RUNTIME,
                                            action=ACTION, idempotency_key="K"))
        (end, result), again = run("r0"), run("r1")[0]
        if [end, again, parts.effects, statuses(d)] != ["returned", "refused", 1, ["SUCCEEDED"]] or not result.executed:
            return False
        given = {"execute": result.execution_result, "observe": result.observation}.get(method, value)
        return (given == value if name == "a wrapper that waits" else given is value) and (name != "iterator" or next(value) == 1)


def similar_names():
    with scratch() as d:
        parts, registry = Parts(), CapabilityRegistry()
        registry.register(Capability("pay"))
        run = how(lambda: EvidenceWorkflow(sensor=parts, predictor=parts, verifier=parts, executor=parts, evidence_sink=ledger_at(d)).run(
            record_id="r", input_digest="d", capability=Capability("pay", authorized=True), runtime=RUNTIME, action=ACTION, metadata=dict(SIMILAR)))[0]
        call = how(lambda: CapabilityGovernor(registry, ledger_at(d)).authorize("pay", record_id="g", input_digest="d", reason="why",
                                                                                metadata=dict(SIMILAR)))[0]
        kept = [all(r["metadata"].get(k) == v for k, v in SIMILAR.items()) for r in written(d)]
        return [run, call, kept, registry.get("pay").authorized] == ["returned", "returned", [True, True], True]


def legitimate():
    """[(what, whether nothing about it is refused or changed)]"""
    return [*((f"{name} from {method}()", ordinary(name, method)) for method in RETURNS_AT for name in ordinary_values()),
            ("metadata with similar and nested names", similar_names()), ("NR-1's six record digests", nr1_probe.golden() == nr1_probe.GOLDEN)]


# ---- rivals -------------------------------------------------------------------------------------------------------------
WF = "workflow.py"
AS_WORDED = [  # on the old code: "refuse an awaitable result of the executor, and look for the names in what the caller passed"
    (WF, "import math\n", "import inspect\nimport math\n"),
    (WF, 'RESERVED_METADATA = ("execution_journal", "recovered_from_journal")', f"RESERVED_METADATA = {NAMES!r}"),
    (WF, "                execution_result = self.executor.execute(decided_action)\n",
     "                execution_result = self.executor.execute(decided_action)\n"
     "                if inspect.isawaitable(execution_result):\n                    raise TypeError('the executor returned an awaitable')\n"),
    (WF, "            return receipt\n",
     "            if inspect.isawaitable(self.result):\n                raise TypeError('the executor returned an awaitable')\n            return receipt\n")]


def table_in_copy(edits, before):
    replace = [(name, os.path.join(BEFORE, name)) for name in sorted(os.listdir(BEFORE))] if before else []
    code, out = in_copy(edits, [os.path.join("tools", "nr2_probe.py"), "--cells"], replace=replace)
    if code != 0:
        raise LookupError(f"a rival could not be run: {out[-600:]}")
    return json.loads(out)


def rivals():
    ok = {}
    cells = table_in_copy(AS_WORDED, before=True)
    still_open = {}
    for component, kind, setting, _, broken in cells["promises"]:
        if broken:
            still_open.setdefault(component, set()).add(kind)
    registered_open = {"executor": {"yield", "async def + yield", "queued future", "running future", FUNCTION}, "sink": set(KINDS),
                       "reserve": set(KINDS), "sensor": set(KINDS)}
    ok["as worded"] = still_open == registered_open
    stands = {form: sum(row[4] for cell, row in cells["names"]["workflow"].items() if f"| {form} |" in cell) for form in FORMS}
    ok["as worded, names"] = stands == {"dictionary": 0, "pairs": 15, "denies": 15, "late": 15}
    print("  the next step as NR-1 worded it leaves open: " + "; ".join(f"{c}: {len(k)} of 10 kinds" for c, k in still_open.items())
          + f"; the caller's value stands in {stands}")

    code, out = in_copy([], [os.path.join("tools", "nr2_probe.py"), "--waited"],
                        replace=[(name, os.path.join(BEFORE, name)) for name in sorted(os.listdir(BEFORE))])
    if code != 0:
        raise LookupError(f"the rival 'wait for it' could not be run: {out[-600:]}")
    fine = {k: [] for k in KINDS}
    for component, kind, setting, seen, broken in json.loads(out):
        two = len(seen["ended"]) == 2
        fine[kind].append((seen["ended"], seen["effects"], seen["later_effects"], seen["status"], broken)
                          == (["returned", "refused"][:1 + two], 1, 0, ["SUCCEEDED"], []))
    good = [k for k, cells_ in fine.items() if all(cells_)]
    ok["wait for it"] = set(good) == set(KINDS) - {"asyncio task", FUNCTION}
    print(f"  wait for it, on the old kernel: an ordinary correct run at every component for {len(good)} of 10 kinds; not for "
          + ", ".join(f"{k} ({sum(v)} of {len(v)})" for k, v in fine.items() if not all(v)))

    dropped = table_in_copy(DROP, before=False)["names"]
    rows, governor = dropped["workflow"], dropped["governor"]
    told = sum(row[0] != "returned" for row in [*rows.values(), *governor.values()])
    ok["drop the names"] = (not any(row[4] for row in rows.values()) and not any(row[2] for row in governor.values()) and told == 0
                            and all(row == ["returned ['lost']", "returned []", 1] for row in dropped["recovery"].values()))
    print(f"  drop the names: the caller's value stands in {sum(row[4] for row in rows.values()) + sum(row[2] for row in governor.values())} of "
          f"{len(rows) + len(governor)} cells, recovery complete in {sum(r[2] == 1 for r in dropped['recovery'].values())} of 5, and {told} of "
          f"{len(rows) + len(governor)} callers were told")
    # My registration missed one: a task is an awaitable, so this rival raises, records FAILED, and the task runs all the same (V5).
    recorded = {**ok, "as worded": still_open["executor"] - registered_open["executor"] == {"asyncio task"}
                and {**still_open, "executor": still_open["executor"] - {"asyncio task"}} == registered_open}
    for name, held in ok.items():
        print(f"  {name:<24} {'as registered' if held else 'REFUTED'}")
    print(f"VERDICT rivals: {sum(ok.values())} of {len(ok)} as registered; {'as' if all(recorded.values()) else 'NOT as'} recorded")
    return 0 if all(recorded.values()) and not ok["as worded"] else 1


DROP = [  # edits on the changed code
    ("evidence.py", "    if taken:\n        raise ValueError(f\"metadata may not contain {' or '.join(taken)}, which only Sovereign Veritas writes: refused before execution\")\n",
     "    for name in taken:\n        del copy[name]\n")]


# ---- the registered run -------------------------------------------------------------------------------------------------
def promises():
    """[component, kind, setting, what was seen, which rules it breaks] for every row; the rules judge only the rows registered for them."""
    out = []
    for row in ROWS:
        seen = look(*row)
        out.append([*row, seen, violations(seen) if row in JUDGED else []])
    return out


def main(argv):
    if "--cells" in argv:
        print(json.dumps({"promises": promises(), "names": name_tables()}))
        return 0
    if "--waited" in argv:
        rows = [(c, k, s) for c, settings in SETTINGS.items() for s in settings for k in KINDS]
        seen = [[*row, observe(*row, wait=True)] for row in rows]
        print(json.dumps([[*r, violations(r[3])] for r in seen]))
        return 0
    if "--rivals" in argv:
        return rivals()
    if "--before" in argv:
        code, out = in_copy([], [os.path.join("tools", "nr2_probe.py"), "--old-code"],
                            replace=[(name, os.path.join(BEFORE, name)) for name in sorted(os.listdir(BEFORE))])
        print(out, end="")
        return code
    after = "--old-code" not in argv
    print(f"NR-2 | {'registered run' if after else 'BEFORE the change'} | python {sys.version.split()[0]}")
    broken_scenes = controls()
    if broken_scenes:
        print(f"COULD NOT RUN: with correct components these scenes are not ordinary runs: {broken_scenes}")
        return 2
    rows, count, differ = promises(), dict.fromkeys(COUNTS[after], 0), 0
    for component, kind, setting, seen, broken in rows:
        for rule in broken:
            count[rule] += 1
        ok = agrees(seen, registered(component, kind, setting, after))
        differ += not ok
        shown = " ".join(f"{k}={v}" for k, v in seen.items() if k not in ("executed", "observed") or component == "sensor" and k == "observed")
        print(f"  {component:<19} {kind:<23} {setting:<10} {shown} {','.join(broken)}{'' if ok else '  DIFFERS'}")
    print(f"  {len(rows)} cells, {differ} differ. The rules, over {len(JUDGED)} rows: {count}, registered {COUNTS[after]}")
    sinks, changed = [[kind, what, governor_sink(kind, what)] for what in GOVERNED for kind in KINDS], 0
    differ_there = 0
    for kind, what, seen in sinks:
        changed += seen["changed"] and seen["records"] == 0
        ok = agrees(seen, registered_governor(kind, what, after))
        differ_there += not ok
        print(f"  governor's sink     {kind:<23} {what:<31} {' '.join(f'{k}={v}' for k, v in seen.items())}{'' if ok else '  DIFFERS'}")
    print(f"  {len(sinks)} cells, {differ_there} differ. V6, a changed registry and no record: {changed}, registered {UNRECORDED_CHANGES[after]}")
    fifth = {f"{name} | {'allowed' if ok else 'refused'}": sly(name, ok) for name in NAMES for ok in (True, False)}
    in_file = sum(row[3] for row in fifth.values())
    fifth_ok = all(row == ["refused", 0, False, False] for row in fifth.values()) if after else in_file == len(fifth)
    print(f"  a key that denies being equal: the caller's words are in the file in {in_file} of {len(fifth)} cells{'' if fifth_ok else '  DIFFERS'}")
    tables = name_tables()
    named_ok = names_as_registered(tables, after)
    for what, ok, seen in named_ok:
        print(f"  {what}: {seen}{'' if ok else '  DIFFERS'}")
    legit = legitimate()
    print(f"  legitimate: {sum(ok for _, ok in legit)} of {len(legit)} unchanged {[what for what, ok in legit if not ok] or ''}")
    held = {"P1 every cell": not differ, "P1 the five counts": count == COUNTS[after], "P2": all(ok for _, ok, _ in named_ok),
            "P3": all(ok for _, ok in legit), "P7": not differ_there and changed == UNRECORDED_CHANGES[after], "P8": fifth_ok}
    if not after:
        held = {"P4 every cell": held["P1 every cell"], "P4 the five counts": held["P1 the five counts"], "P4 the names": held["P2"],
                "P4 the governor's sink": held["P7"], "P4 the fifth form": held["P8"]}
    for name, ok in held.items():
        print(f"  {name:<23} {'HELD' if ok else 'REFUTED'}")
    digest = hashlib.sha256(json.dumps([rows, sinks, fifth, tables, legit], sort_keys=True).encode()).hexdigest()
    print(f"VERDICT {sum(held.values())} of {len(held)} as registered{'' if after else ' for the code before the change'}")
    print(f"DIGEST {digest}")
    if not after:
        return 1  # the control: this code has the defect, whatever was predicted about it
    print(f"RECORDED {'none yet' if RECORDED is None else 'MATCH' if digest == RECORDED else 'MISMATCH'}")
    return 0 if all(held.values()) and RECORDED in (None, digest) else 1


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except LookupError as exc:  # a rival whose text is gone: nothing was tested, which is not the same as a refutation
        print(f"COULD NOT RUN: {exc}")
        sys.exit(2)
