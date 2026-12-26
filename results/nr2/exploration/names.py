"""Exploration before NR-2 was registered: what a caller's metadata can make the record claim, under the workflow's own field names.

  python results/nr2/exploration/names.py        (run from the repository root)"""
import os, sys, tempfile
sys.path.insert(0, os.getcwd()); sys.dont_write_bytecode = True
from sovereign_veritas.capability import Capability
from sovereign_veritas.evidence import Ledger, LedgerSink
from sovereign_veritas.execution import ExecutionJournal
from sovereign_veritas.interfaces.contracts import ActionProposal, Prediction
from sovereign_veritas.runtime import RuntimeState
from sovereign_veritas.workflow import EvidenceWorkflow

FIELDS = {"execution_status": "SUCCEEDED", "execution_error": "it failed", "idempotency_key": "K", "adversarial": {"found": 0},
          "capability_source": "registry", "caller_capability_differs_from_registry": False,
          "execution_journal": {"intent": "i", "attempt_id": "a"}, "recovered_from_journal": True}


class Mind:
    def __init__(self, during=None): self.effects, self.during = 0, during
    def observe(self):
        if self.during: self.during()
        return "o"
    def predict(self, observation): return Prediction(value=1, uncertainty=0.1)
    def verify(self, observation, prediction): return {"status": "PASS"}
    def execute(self, action): self.effects += 1; return "ok"


def run(metadata, authorized, during=None):
    mind, ledger = Mind(during), Ledger()
    try:
        EvidenceWorkflow(sensor=mind, predictor=mind, verifier=mind, executor=mind, evidence_sink=LedgerSink(ledger)).run(
            record_id="r", input_digest="d", capability=Capability("p", authorized=authorized), runtime=RuntimeState("x", "3"),
            action=ActionProposal("p", "t", {}), metadata=metadata)
    except Exception as exc:
        return mind.effects, f"{type(exc).__name__}: {exc}"
    [record] = ledger.all()
    return mind.effects, record.to_dict()["metadata"]


print("one name at a time: (effects, what the record's metadata says about it)")
for name, value in FIELDS.items():
    for authorized in (True, False):
        effects, said = run({name: value}, authorized)
        print(f"  {name:<40} {'ALLOW ' if authorized else 'REFUSE'} effects {effects}  "
              + (f"record says {name}={said.get(name)!r}" if isinstance(said, dict) else said[:90]))
print("the same names as a list of pairs, which dict() accepts and the check for reserved names does not see:")
for name in ("execution_journal", "recovered_from_journal"):
    effects, said = run([(name, FIELDS[name])], True)
    print(f"  {name:<40} ALLOW  effects {effects}  " + (f"record says {name}={said.get(name)!r}" if isinstance(said, dict) else said[:90]))
print("a component that writes into the caller's dictionary after the check:")
shared = {}
effects, said = run(shared, True, during=lambda: shared.update(execution_journal={"intent": "i", "attempt_id": "a"}))
print(f"  {'execution_journal':<40} ALLOW  effects {effects}  " + (f"record says {said.get('execution_journal')!r}" if isinstance(said, dict) else said[:90]))


def forged(metadata, authorized=True, named=True):
    """X9: a process dies after the effect of K1. Before recovery another caller's run, of K2, names K1's attempt in its metadata, with K1's
    intent (`named`) or with an intent that does not exist."""
    d = tempfile.mkdtemp()
    journal, ledger = ExecutionJournal(os.path.join(d, "j")), Ledger()
    class Dies(Mind):
        def execute(self, action): raise SystemExit("the process dies here")
    class Lost(LedgerSink):
        def record(self, record): raise OSError("the process is gone: nothing is recorded")
    def flow(mind, sink): return EvidenceWorkflow(sensor=mind, predictor=mind, verifier=mind, executor=mind, evidence_sink=sink, journal=journal)
    def go(w, rid, key, metadata=None, authorized=True): return w.run(record_id=rid, input_digest="d", capability=Capability("p", authorized=authorized),
        runtime=RuntimeState("x", "3"), action=ActionProposal("p", "t", {}), idempotency_key=key, metadata=metadata)
    try: go(flow(Dies(), Lost(ledger)), "r1", "K1")
    except BaseException as exc: print(f"    first process: {type(exc).__name__}, records {len(ledger.all())}")
    intent = journal.intents()[0]
    [attempt] = {e["attempt_id"] for e in journal.events(intent) if e["to"] == "DISPATCHED"}
    note = {"intent": intent if named else "someone-else", "attempt_id": attempt}
    try: go(flow(Mind(), LedgerSink(ledger)), "r2", "K2", metadata=metadata(note), authorized=authorized)
    except Exception as exc: print(f"    second run refused: {type(exc).__name__}: {str(exc)[:80]}")
    said = []
    for _ in range(2):
        try: said.append(f"recover() wrote {[r.record_id for r in flow(Mind(), LedgerSink(ledger)).recover()]}")
        except Exception as exc: said.append(f"recover() raised {type(exc).__name__}: {str(exc)[:110]}")
    return f"{said[0]}, then {said[1]}; the ledger holds {[r.record_id for r in ledger.all()]}"


print("X9 recovery, when another run names the lost attempt in its metadata:")
print("  not at all:      ", forged(lambda note: None))
print("  as a dictionary: ", forged(lambda note: {"execution_journal": note}))
print("  as pairs:        ", forged(lambda note: [("execution_journal", note)]))
print("  as pairs, in a run that the Gate refuses:                 ", forged(lambda note: [("execution_journal", note)], authorized=False))
print("  the same, naming an intent that does not exist:           ", forged(lambda note: [("execution_journal", note)], authorized=False, named=False))
