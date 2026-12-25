"""Exploration for Amendment 1: a deeply nested record that was written fine makes a LATER, harmless run lose its record, when that run starts
from a slightly deeper stack. Counts, per ledger class, the extra stack depths at which run 2 has an effect and no record."""
import os, sys, tempfile
sys.path.insert(0, os.getcwd()); sys.dont_write_bytecode = True
from sovereign_veritas.anchored_file_ledger import AnchoredFileLedger
from sovereign_veritas.capability import Capability
from sovereign_veritas.evidence import Ledger, LedgerSink
from sovereign_veritas.file_ledger import FileLedger
from sovereign_veritas.interfaces.contracts import ActionProposal, Prediction
from sovereign_veritas.runtime import RuntimeState
from sovereign_veritas.workflow import EvidenceWorkflow

class S:
    def observe(self): return "o"
    def predict(self, o): return Prediction(value=1)
    def verify(self, o, p): return {"status": "PASS"}

def deeper(n, fn): return fn() if n == 0 else deeper(n - 1, fn)

def nested(d):
    v = 1
    for _ in range(d): v = {"k": v}
    return v

def trial(make, depth, extra):
    d = tempfile.mkdtemp(); eff = []
    class E:
        def execute(self, a): eff.append(1); return "ok"
    ledger = make(d)
    wf = EvidenceWorkflow(sensor=S(), predictor=S(), verifier=S(), executor=E(), evidence_sink=LedgerSink(ledger))
    def run(rid, params):
        wf.run(record_id=rid, input_digest="d", capability=Capability("p", authorized=True), runtime=RuntimeState("x", "3"),
               action=ActionProposal("p", "t", params))
    try: run("r1", {"n": nested(depth)})
    except RecursionError: return None
    before = len(eff)
    try: deeper(extra, lambda: run("r2", {"amount": 1}))
    except RecursionError: pass
    return len(eff) > before and not any(r.record_id == "r2" for r in ledger._records)

for name, make in (("Ledger", lambda d: Ledger()), ("FileLedger", lambda d: FileLedger(os.path.join(d, "l"))), ("AnchoredFileLedger", lambda d: AnchoredFileLedger(os.path.join(d, "l")))):
    for depth in (50, 400, 480):
        hits = [x for x in range(0, 700, 5) if trial(make, depth, x)]
        print(sys.version.split()[0], f"{name:<19} first run nested {depth}: second run loses its record at extra stack depths {hits[:1]}..{hits[-1:]} ({len(hits)} of 140 tried)")
