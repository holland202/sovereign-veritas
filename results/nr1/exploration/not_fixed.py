"""Seen while working on NR-1 and not changed: two records that claim an execution which did not happen."""
import os, sys, tempfile, warnings
sys.path.insert(0, os.getcwd()); sys.dont_write_bytecode = True; warnings.simplefilter("ignore")
from sovereign_veritas.capability import Capability
from sovereign_veritas.evidence import LedgerSink
from sovereign_veritas.file_ledger import FileLedger
from sovereign_veritas.interfaces.contracts import ActionProposal, Prediction
from sovereign_veritas.runtime import RuntimeState
from sovereign_veritas.workflow import EvidenceWorkflow

effects = []
class Mind:
    def observe(self): return "o"
    def predict(self, o): return Prediction(value=1)
    def verify(self, o, p): return {"status": "PASS"}
class Async(Mind):
    async def execute(self, action): effects.append(1)
class Plain(Mind):
    def execute(self, action): effects.append(1); return "ok"

def run(mind, authorized=True, metadata=None):
    effects.clear()
    path = os.path.join(tempfile.mkdtemp(), "l")
    r = EvidenceWorkflow(sensor=mind, predictor=mind, verifier=mind, executor=mind, evidence_sink=LedgerSink(FileLedger(path))).run(
        record_id="r", input_digest="d", capability=Capability("p", authorized=authorized), runtime=RuntimeState("x", "3"), action=ActionProposal("p", "t", {}), metadata=metadata)
    [record] = FileLedger(path).all()
    return f"effects {len(effects)}, decision {record.decision}, execution_status {record.metadata.get('execution_status')}, executed {r.executed}"

print("an `async def execute`, never awaited:                    ", run(Async()))
print("a refused run whose caller put the status in its metadata:", run(Plain(), authorized=False, metadata={"execution_status": "SUCCEEDED"}))
