"""Exploration: can the nesting depth of the parameters be chosen so that the effect happens and the record then fails? One Python version per run."""
import os, sys, tempfile
sys.path.insert(0, os.getcwd()); sys.dont_write_bytecode = True
from sovereign_veritas.capability import Capability
from sovereign_veritas.evidence import LedgerSink
from sovereign_veritas.file_ledger import FileLedger
from sovereign_veritas.interfaces.contracts import ActionProposal, Prediction
from sovereign_veritas.runtime import RuntimeState
from sovereign_veritas.workflow import EvidenceWorkflow
class S:
    def observe(self): return "o"
    def predict(self, o): return Prediction(value=1)
    def verify(self, o, p): return {"status": "PASS"}
def nested(d, kind):
    v = 1
    for _ in range(d): v = [v] if kind == "list" else {"k": v}
    return v
bad, last_ok = [], {}
for kind in ("list", "dict"):
    for depth in range(100, 1000):
        d = tempfile.mkdtemp(); eff = []
        class E:
            def execute(self, a): eff.append(1); return "ok"
        led = os.path.join(d, "l.jsonl")
        try:
            EvidenceWorkflow(sensor=S(), predictor=S(), verifier=S(), executor=E(), evidence_sink=LedgerSink(FileLedger(led))).run(
                record_id="r", input_digest="d", capability=Capability("p", authorized=True), runtime=RuntimeState("x", "3"),
                action=ActionProposal("p", "t", {"n": nested(depth, kind)}))
            last_ok[kind] = depth
        except RecursionError as e: pass
        except Exception as e: pass
        if eff and not os.path.exists(led): bad.append((kind, depth))
print(sys.version.split()[0], "deepest that works", last_ok, "| effect without a record at depths", bad)
