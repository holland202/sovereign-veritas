"""Exploration for NR-1 Amendment 3: the ledger file changes while a run is in its executor. Nothing fails, nothing is interrupted.
What does the run say, and can the ledger be opened again?"""
import os, sys, tempfile
sys.path.insert(0, os.getcwd()); sys.dont_write_bytecode = True
from sovereign_veritas.anchored_file_ledger import AnchoredFileLedger
from sovereign_veritas.capability import Capability
from sovereign_veritas.evidence import EvidenceRecord, LedgerSink
from sovereign_veritas.file_ledger import FileLedger
from sovereign_veritas.interfaces.contracts import ActionProposal, Prediction
from sovereign_veritas.runtime import RuntimeState
from sovereign_veritas.workflow import EvidenceWorkflow

for cls in (FileLedger, AnchoredFileLedger):
    def deleted(path): os.unlink(path)
    def emptied(path): open(path, "w").close()
    def second_object(path): cls(path).append(EvidenceRecord(record_id="written by the executor", input_digest="d"))
    for name, change in (("the executor deletes the ledger file", deleted), ("the executor empties it", emptied), ("the executor records something in it", second_object)):
        path, effects, now = os.path.join(tempfile.mkdtemp(), "ledger.jsonl"), [], [None]
        class M:
            def observe(self): return "o"
            def predict(self, o): return Prediction(value=1)
            def verify(self, o, p): return {"status": "PASS"}
            def execute(self, a):
                effects.append(1)
                if now[0]: now[0](path)
                return "ok"
        wf = EvidenceWorkflow(sensor=M(), predictor=M(), verifier=M(), executor=M(), evidence_sink=LedgerSink(cls(path)))
        def run(rid):
            try: return f"returned, executed={wf.run(record_id=rid, input_digest='d', capability=Capability('p', authorized=True), runtime=RuntimeState('x', '3'), action=ActionProposal('p', 't', {})).executed}"
            except BaseException as e: return f"{type(e).__name__}: {str(e)[:44]}"
        run("r0"); now[0] = change; r1 = run("r1"); now[0] = None; r2 = run("r2")
        try: again = f"opens, records {[r.record_id for r in cls(path).all()]}"
        except ValueError as e: again = f"cannot be opened: {e}"
        print(f"{cls.__name__:<19} {name:<37} r1 -> {r1:<58} r2 -> {r2:<58} effects {len(effects)}; {again}")
