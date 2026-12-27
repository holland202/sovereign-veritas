"""After NR-2 was registered, before anything was built: do the two other places that call components take a promise for a result?

  python results/nr2/exploration/governor_and_coordinator.py        (run from the repository root)"""
import os, sys, tempfile, warnings
sys.path.insert(0, os.getcwd()); sys.dont_write_bytecode = True
warnings.simplefilter("ignore")
from sovereign_veritas.capability import Capability, CapabilityRegistry
from sovereign_veritas.evidence import Ledger, LedgerSink
from sovereign_veritas.execution import ExecutionCoordinator, ExecutionJournal
from sovereign_veritas.governance import CapabilityGovernor

def as_async(f):
    async def call(*a, **k): return f(*a, **k)
    return call

print("CapabilityGovernor with an async sink:")
for what in ("authorize", "revoke"):
    registry, ledger = CapabilityRegistry(), Ledger(); registry.register(Capability("p", authorized=what == "revoke"))
    sink = LedgerSink(ledger); sink.record = as_async(sink.record)
    try:
        getattr(CapabilityGovernor(registry, sink), what)("p", record_id="r", input_digest="d", reason="why"); end = "returned"
    except Exception as exc: end = f"{type(exc).__name__}: {exc}"
    print(f"  {what}: {end}; authorized is now {registry.get('p').authorized}; records {len(ledger.all())}")

class Good:
    def __init__(self): self.effects = 0
    def execute(self, command, context): self.effects += 1; return None
def allow(command): return "ALLOW", []
def judge(receipt, ctx): return False, "UNVERIFIED", ["no"]
print("ExecutionCoordinator (EX-1) used on its own, one part async at a time:")
for part in ("executor", "decide", "verify", "observer"):
    good = Good(); parts = {"executor": good, "decide": allow, "verify": judge, "observer": lambda command, ctx: True}
    if part == "executor": good.execute = as_async(good.execute)
    elif part == "verify":
        good.execute = lambda command, context: {"receipt": 1}; parts["verify"] = as_async(judge)
    else: parts[part] = as_async(parts[part])
    j = ExecutionJournal(tempfile.mkdtemp())
    try: end = ExecutionCoordinator(j, decide=parts["decide"], executor=parts["executor"], verify=parts["verify"], observer=parts["observer"] if part == "observer" else None).submit("d", "p", "k", {"a": 1}, "sha256:x")
    except Exception as exc: end = f"{type(exc).__name__}: {str(exc)[:60]}"
    print(f"  {part}: {end}; effects {good.effects}")
