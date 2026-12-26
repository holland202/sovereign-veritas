"""Exploration for NR-1 Amendment 2: a ledger write fails once (disk full), the process goes on, and later runs are recorded behind the damage.
For each way the write can fail: what the later run says, and whether the ledger can be opened again."""
import errno, os, sys, tempfile
sys.path.insert(0, os.getcwd()); sys.dont_write_bytecode = True
from sovereign_veritas.anchored_file_ledger import AnchoredFileLedger
from sovereign_veritas.capability import Capability
from sovereign_veritas.evidence import LedgerSink
from sovereign_veritas.file_ledger import FileLedger
from sovereign_veritas.interfaces.contracts import ActionProposal, Prediction
from sovereign_veritas.runtime import RuntimeState
from sovereign_veritas.workflow import EvidenceWorkflow

REAL = os.fsync
def half(fd): os.ftruncate(fd, os.fstat(fd).st_size - 40); raise OSError(errno.ENOSPC, "No space left on device")
def unsynced(fd): raise OSError(errno.EIO, "Input/output error")
def interrupted(fd): REAL(fd); raise KeyboardInterrupt()

for cls in (FileLedger, AnchoredFileLedger):
    for name, fault in (("half of the line is written", half), ("the line is written, its sync fails", unsynced), ("Ctrl-C right after the sync", interrupted)):
        path, effects = os.path.join(tempfile.mkdtemp(), "ledger.jsonl"), []
        class M:
            def observe(self): return "o"
            def predict(self, o): return Prediction(value=1)
            def verify(self, o, p): return {"status": "PASS"}
            def execute(self, a): effects.append(1); return "ok"
        wf = EvidenceWorkflow(sensor=M(), predictor=M(), verifier=M(), executor=M(), evidence_sink=LedgerSink(cls(path)))
        def run(rid):
            try: return f"returned, executed={wf.run(record_id=rid, input_digest='d', capability=Capability('p', authorized=True), runtime=RuntimeState('x', '3'), action=ActionProposal('p', 't', {})).executed}"
            except BaseException as e: return f"{type(e).__name__}: {str(e)[:40]}"
        run("r0"); os.fsync = fault; first = run("r1"); os.fsync = REAL; second = run("r2")
        try: again = f"opens, records {[r.record_id for r in cls(path).all()]}"
        except ValueError as e: again = f"cannot be opened: {e}"
        print(f"{cls.__name__:<19} {name:<37} r1 -> {first:<48} r2 -> {second:<62} effects {len(effects)}; {again}")
