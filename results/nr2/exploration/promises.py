"""Exploration before NR-2 was registered: a component whose call returns before its work is done (`async def`, `yield`, a future).

  python results/nr2/exploration/promises.py        (run from the repository root)

One row per component and kind. The second run uses the same idempotency key where there is one. Effects are counted in the executor."""
import asyncio, concurrent.futures, inspect, os, sys, tempfile, threading, warnings
from unittest.mock import AsyncMock
sys.path.insert(0, os.getcwd()); sys.dont_write_bytecode = True
from sovereign_veritas.capability import Capability, CapabilityRegistry
from sovereign_veritas.decision import Gate
from sovereign_veritas.evidence import Ledger, LedgerSink
from sovereign_veritas.execution import ExecutionJournal
from sovereign_veritas.idempotency import MemoryReservations
from sovereign_veritas.interfaces.contracts import ActionProposal, Prediction
from sovereign_veritas.runtime import RuntimeState
from sovereign_veritas.verifier_registry import VerifierRegistry
from sovereign_veritas.workflow import EvidenceWorkflow


class Parts:
    """Every role in one object, all synchronous and correct."""
    def __init__(self): self.effects, self.observed = [], []
    def observe(self): self.observed.append(1); return "o"
    def predict(self, observation): return Prediction(value=1, uncertainty=0.1)
    def verify(self, observation, prediction): return {"status": "PASS"}
    def attack(self, observation, prediction): return {"found": 0}
    def execute(self, action): self.effects.append(1); return "ok"


def as_async(f):
    async def call(*a, **k): return f(*a, **k)
    return call

def wrapper(f):  # an ordinary function that returns a coroutine
    inner = as_async(f)
    return lambda *a, **k: inner(*a, **k)

def generator(f):
    def call(*a, **k): yield f(*a, **k)
    return call

def async_generator(f):
    async def call(*a, **k): yield f(*a, **k)
    return call

def pool_future(f):  # handed to a worker that has not started yet: a pool whose only thread is busy
    def call(*a, **k):
        gate, pool = threading.Event(), concurrent.futures.ThreadPoolExecutor(1)
        pool.submit(gate.wait, 5); future = pool.submit(f, *a, **k); LATER.append((gate, pool)); return future
    return call

def async_mock(f): return AsyncMock(side_effect=f)

class AsyncCallable:
    def __init__(self, f): self.f = f
    async def __call__(self, *a, **k): return self.f(*a, **k)

def thunk(f): return lambda *a, **k: (lambda: f(*a, **k))

LATER = []
KINDS = {"async def": as_async, "returns a coroutine": wrapper, "yield": generator, "async def + yield": async_generator,
         "thread-pool future": pool_future, "AsyncMock": async_mock, "async __call__": AsyncCallable, "returns a function": thunk}
ROLES = {"executor": "execute", "sink": "record", "store": "reserve", "sensor": "observe", "predictor": "predict", "verifier": "verify",
         "adversary": "attack"}


def run(role, name, kind, journal=False, store=None):
    parts, ledger = Parts(), Ledger()
    sink = LedgerSink(ledger)
    store = store if store is not None else MemoryReservations() if role == "store" else None
    owner = {"sink": sink, "store": store}.get(role, parts)
    if kind is not None:
        setattr(owner, name, KINDS[kind](getattr(owner, name)))
    keyed = store is not None or journal
    d = tempfile.mkdtemp()
    said = []
    try:
        workflow = EvidenceWorkflow(sensor=parts, predictor=parts, verifier=parts, executor=parts, evidence_sink=sink, reservations=store,
                                    adversary=parts if role == "adversary" else None, journal=ExecutionJournal(os.path.join(d, "j")) if journal else None)
    except Exception as exc:
        return f"refused at construction: {type(exc).__name__}: {exc}"
    for n in range(2 if keyed else 1):
        try:
            result = workflow.run(record_id=f"r{n}", input_digest="d", capability=Capability("p", authorized=True), runtime=RuntimeState("x", "3"),
                                  action=ActionProposal("p", "t", {}), idempotency_key="K" if keyed else None)
            said.append(f"returned executed={result.executed}")
        except BaseException as exc:
            said.append(f"{type(exc).__name__}: {str(exc)[:60]}")
    before_release = len(parts.effects)
    for gate, pool in LATER: gate.set(); pool.shutdown()
    LATER.clear()
    late = len(parts.effects) - before_release
    return (f"effects {before_release}{f' (+{late} later)' if late else ''}, records {len(ledger.all())} "
            f"{[r.metadata.get('execution_status') for r in ledger.all()]}, sensor ran {len(parts.observed)}x; " + " | ".join(said))


warnings.simplefilter("ignore")
print(f"python {sys.version.split()[0]}")
print(f"{'all synchronous':<42} {run('executor', 'execute', None)}")
for role, name in ROLES.items():
    for kind in KINDS:
        print(f"{role + '.' + name:<18} {kind:<23} {run(role, name, kind)}")
print("with an execution journal:")
for kind in KINDS:
    print(f"{'executor.execute':<18} {kind:<23} {run('executor', 'execute', kind, journal=True)}")
for kind in ("async def", "thread-pool future"):
    print(f"{'sink.record':<18} {kind:<23} {run('sink', 'record', kind, journal=True)}")
for name in ("complete", "unknown"):
    print(f"{'store.' + name:<18} {'async def':<23} {run('store', name, 'async def')}")
print(f"{'sink.has_record':<18} {'async def':<23} {run('sink', 'has_record', 'async def')}")
