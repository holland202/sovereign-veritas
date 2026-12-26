"""Exploration before NR-2 was registered: the promise cases on an older version of the package.

  git archive v0.2.0 sovereign_veritas | tar -x -C DIR
  python results/nr2/exploration/old_versions.py DIR v0.2.0"""
import sys, warnings
sys.dont_write_bytecode = True; sys.path.insert(0, sys.argv[1]); warnings.simplefilter("ignore")
import sovereign_veritas
from sovereign_veritas.capability import Capability
from sovereign_veritas.evidence import Ledger, LedgerSink
from sovereign_veritas.interfaces.contracts import ActionProposal, Prediction
from sovereign_veritas.runtime import RuntimeState
from sovereign_veritas.workflow import EvidenceWorkflow
try: from sovereign_veritas.idempotency import MemoryReservations
except ImportError: MemoryReservations = None
class Mind:
    def __init__(self): self.effects = 0
    def observe(self): return "o"
    def predict(self, o): return Prediction(value=1, uncertainty=0.1)
    def verify(self, o, p): return {"status": "PASS"}
    def execute(self, a): self.effects += 1; return "ok"
class AsyncExecutor(Mind):
    async def execute(self, a): self.effects += 1; return "ok"
class AsyncSink(LedgerSink):
    async def record(self, r): return super().record(r)
def go(mind, sink, store=None, runs=1):
    w = EvidenceWorkflow(sensor=mind, predictor=mind, verifier=mind, executor=mind, evidence_sink=sink, **({} if store is None else {"reservations": store}))
    out = []
    for n in range(runs):
        r = w.run(record_id=f"r{n}", input_digest="d", capability=Capability("p", authorized=True), runtime=RuntimeState("x", "3"), action=ActionProposal("p", "t", {}),
                  **({} if store is None else {"idempotency_key": "K"}))
        out.append(f"returned executed={r.executed}")
    return f"effects {mind.effects}, records {[r.metadata.get('execution_status') for r in sink.ledger.all()]}, {out}"
print(sys.argv[2])
print("  async executor:", go(AsyncExecutor(), LedgerSink(Ledger())))
print("  async sink:    ", go(Mind(), AsyncSink(Ledger())))
if MemoryReservations:
    class AsyncStore(MemoryReservations):
        async def reserve(self, *a, **k): return super().reserve(*a, **k)
    print("  async store:   ", go(Mind(), LedgerSink(Ledger()), AsyncStore(), 2))
else: print("  no reservation store in this version")
