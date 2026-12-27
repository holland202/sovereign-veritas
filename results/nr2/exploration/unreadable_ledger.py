"""Found while NR-2 was being built, NOT fixed by it: does every accepted record read back as the same record? If it does not, the ledger says
"tampered" from then on and refuses every later run.

  python results/nr2/exploration/unreadable_ledger.py        (run from the repository root; the same result on v0.2.0 and on main 03a158d)"""
import json, os, sys, tempfile
sys.path.insert(0, os.getcwd()); sys.dont_write_bytecode = True
from sovereign_veritas.anchored_file_ledger import AnchoredFileLedger
from sovereign_veritas.capability import Capability
from sovereign_veritas.evidence import LedgerSink
from sovereign_veritas.file_ledger import FileLedger
from sovereign_veritas.interfaces.contracts import ActionProposal, Prediction
from sovereign_veritas.runtime import RuntimeState
from sovereign_veritas.workflow import EvidenceWorkflow

class Sly(str):
    __hash__ = lambda self: 0
    __eq__ = lambda self, other: self is other

class Mind:
    def __init__(self, value=1): self.effects, self.value = 0, value
    def observe(self): return "o"
    def predict(self, observation): return Prediction(value=self.value, uncertainty=0.1)
    def verify(self, observation, prediction): return {"status": "PASS"}
    def execute(self, action): self.effects += 1; return "ok"

def attempt(ledger_type, mind, rid, path, **kw):
    try:
        w = EvidenceWorkflow(sensor=mind, predictor=mind, verifier=mind, executor=mind, evidence_sink=LedgerSink(ledger_type(path)))
        w.run(record_id=rid, input_digest="d", capability=Capability("p", authorized=True), runtime=RuntimeState("x", "3"),
              action=ActionProposal("p", "t", kw.get("parameters", {})), metadata=kw.get("metadata"))
        return "returned"
    except Exception as exc:
        return f"{type(exc).__name__}: {str(exc)[:80]}"

CASES = {
    "ordinary": {},
    "parameters {9: a, 10: b}": {"parameters": {"level": {9: "a", 10: "b"}}},
    "metadata {9: a, 10: b}": {"metadata": {"level": {9: "a", 10: "b"}}},
    "prediction {9: a, 10: b}": {"value": {9: "a", 10: "b"}},
    "parameters {1: a, 2: b}": {"parameters": {"level": {1: "a", 2: "b"}}},
    "parameters {1.5: a, 1e30: b}": {"parameters": {"level": {1.5: "a", 1e30: "b"}}},
    "parameters {True: a, False: b}": {"parameters": {"level": {True: "a", False: "b"}}},
    "a tuple": {"parameters": {"level": (1, 2)}},
    "NaN": {"parameters": {"level": float("nan")}},
    "-0.0 and 1e400": {"parameters": {"a": -0.0, "b": 1e400}},
    "a key that denies being equal": {"metadata": {Sly("execution_status"): "the caller says so"}},
}
for ledger_type in (FileLedger, AnchoredFileLedger):
    print(ledger_type.__name__)
    for name, kw in CASES.items():
        d = tempfile.mkdtemp(); path = os.path.join(d, "ledger.jsonl")
        first = Mind(kw.get("value", 1)); end = attempt(ledger_type, first, "r1", path, **kw)
        second = Mind(); later = attempt(ledger_type, second, "r2", path)
        lines = open(path, encoding="utf-8").read().count("\n") if os.path.exists(path) else 0
        print(f"  {name:<34} first run: effect {first.effects}, {end}; a harmless later run by a new process: effect {second.effects}, {later}; lines {lines}")
