"""Exploration, not registered: ways today's EvidenceWorkflow has an effect and no ledger record WITHOUT a process death."""
import json, os, sys, tempfile
sys.path.insert(0, os.getcwd()); sys.dont_write_bytecode = True
from sovereign_veritas.capability import Capability
from sovereign_veritas.evidence import LedgerSink
from sovereign_veritas.file_ledger import FileLedger
from sovereign_veritas.idempotency import FileReservations
from sovereign_veritas.interfaces.contracts import ActionProposal, Prediction
from sovereign_veritas.runtime import RuntimeState
from sovereign_veritas.workflow import EvidenceWorkflow

class S:
    def observe(self): return "o"
    def predict(self, o): return Prediction(value=1, uncertainty=0.1)
    def verify(self, o, p): return {"status": "PASS"}

class BadStr(Exception):
    def __str__(self): raise RuntimeError("no text")

def nested(d):
    v = 1
    for _ in range(d): v = [v]
    return v

def run(params=None, meta=None, rid="r1", dig="d", boom=None, ret="ok", key="K", store_fault=None, chdir=False, rel=False):
    d = tempfile.mkdtemp(); effects = []
    os.chdir(d)
    class E:
        def execute(self, a):
            effects.append(1)
            if chdir: os.mkdir("elsewhere"); os.chdir("elsewhere")
            if boom is not None: raise boom
            return ret
    store = FileReservations(os.path.join(d, "res")) if key else None
    if store_fault:
        def complete(*a, **k): raise OSError("disk full")
        store.complete = complete
    led = "ledger.jsonl" if rel else os.path.join(d, "ledger.jsonl")
    wf = EvidenceWorkflow(sensor=S(), predictor=S(), verifier=S(), executor=E(), evidence_sink=LedgerSink(FileLedger(led)), reservations=store)
    out, executed = "returned", None
    try:
        r = wf.run(record_id=rid, input_digest=dig, capability=Capability("pay", authorized=True), runtime=RuntimeState("x", "3"),
                   action=ActionProposal("pay", "transfer", params or {}), metadata=meta, idempotency_key=key)
        executed = r.executed
    except BaseException as exc:
        out = type(exc).__name__
    os.chdir(d)
    p = os.path.join(d, "ledger.jsonl")
    recs = [json.loads(l)["record"] for l in open(p, encoding="utf-8")] if os.path.exists(p) else []
    return len(effects), len(recs), [r["metadata"].get("execution_status") for r in recs], out, executed

S1 = "\ud800"
cases = {
    "control: ordinary run": {},
    "a surrogate in parameters": {"params": {"n": S1}},
    "b surrogate in metadata": {"meta": {"n": S1}},
    "c surrogate in record_id": {"rid": "r" + S1},
    "d surrogate in input_digest": {"dig": "d" + S1},
    "e error text with a surrogate (non-UTF-8 file name)": {"boom": FileNotFoundError(2, "No such file", os.fsdecode(b"/x/\xff"))},
    "f exception whose text raises": {"boom": BadStr()},
    "g KeyboardInterrupt in the executor": {"boom": KeyboardInterrupt()},
    "h SystemExit in the executor": {"boom": SystemExit(3)},
    "i executor returns None": {"ret": None},
    "j reservations.complete raises OSError": {"store_fault": True},
    "k executor changes directory, relative ledger path": {"chdir": True, "rel": True},
}
for name, kw in cases.items():
    for key in ("K", None):
        if key is None and "complete" in name: continue
        e, n, st, out, ex = run(key=key, **kw)
        print(f"{name:<54} key={'yes' if key else 'no ':<3} effects={e} records={n} {str(st):<16} -> {out:<24} executed={ex}" + ("   <== EFFECT, NO RECORD" if e and not n else ""))
bad = []
for depth in range(50, 1000):
    e, n, st, out, ex = run(params={"n": nested(depth)}, key=None)
    if e and not n: bad.append((depth, out))
print("nesting depths with an effect and no record:", bad[:6], "count", len(bad))
