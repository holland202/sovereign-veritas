#!/usr/bin/env python3
"""NR-2, P6 (docs/NR2_PREREG.md): each part of the change, removed alone, must make a test in tests/test_nr2_unfinished_work.py fail.

  python tools/nr2_mutants.py      exit 0 every mutant killed | 1 one survived | 2 could not run
"""
import sys

from mutant_copies import check
from nr2_probe import NAMES

WF, EV, GOV, CON = "workflow.py", "evidence.py", "governance.py", "interfaces/contracts.py"
METADATA, SINK = "        meta = caller_metadata(metadata)\n", '        refuse_async(self.sink, "record")\n'
AUTHORIZE = METADATA + SINK + "        before = self.registry.get(name)\n        if before is None:\n"
REVOKE = METADATA + SINK + "        before = self.registry.get(name)\n        meta.update(\n"

MUTANTS = {
    # 1: declared methods are refused before anything runs
    "a declared executor is called": [(WF, "        refuse_async(self.executor, _called_with(self.executor, self.journal))\n", "")],
    "a declared sink is used": [(WF, '        refuse_async(self.evidence_sink, "record")\n        if idempotency_key', "        if idempotency_key")],
    "a declared complete() is used": [(WF, 'refuse_async(self.reservations, "complete", "unknown")', 'refuse_async(self.reservations, "unknown")')],
    "a declared unknown() is used": [(WF, 'refuse_async(self.reservations, "complete", "unknown")', 'refuse_async(self.reservations, "complete")')],
    "the store is judged without a key too": [(WF, "        if idempotency_key is not None:\n            refuse_async(", "        if self.reservations is not None:\n            refuse_async(")],
    "recover() uses a declared sink": [(WF, 'nothing to recover from")\n        refuse_async(self.evidence_sink, "record")\n', 'nothing to recover from")\n')],
    "the wrong method is judged with a journal": [(WF, "refuse_async(self.executor, _called_with(self.executor, self.journal))", 'refuse_async(self.executor, "execute")')],
    "the wrong method is judged without one": [(WF, "refuse_async(self.executor, _called_with(self.executor, self.journal))", 'refuse_async(self.executor, "execute", "execute_attempt")')],
    "`async def` is not seen": [(CON, "inspect.iscoroutinefunction(method) or ", "")],
    "`yield` is not seen": [(CON, "inspect.isgeneratorfunction(method) or ", "")],
    "`async def` with `yield` is not seen": [(CON, " or inspect.isasyncgenfunction(method)", "")],
    # 2: what comes back is checked
    "the sensor's promise is an observation": [(WF, 'finished(self.sensor.observe(), "observe", before_effect=True, stream=True)', "self.sensor.observe()")],
    "a stream of readings is refused": [(WF, "before_effect=True, stream=True)", "before_effect=True)")],
    "a promised reservation is a reservation": [(WF, 'finished(self.reservations.reserve(idempotency_key, lease_s), "reserve", before_effect=True)',
                                                 "self.reservations.reserve(idempotency_key, lease_s)")],
    "a promised effect is an effect": [(WF, 'finished(self.executor.execute(decided_action), "execute")', "self.executor.execute(decided_action)")],
    "a promised effect is an effect, with a journal": [(WF, "self.result = finished(result, self.method)", "self.result = result")],
    "a promised pair is unpacked": [(WF, "finished(self.executor.execute_attempt(action, context), self.method)", "self.executor.execute_attempt(action, context)")],
    "a promised complete() is ignored": [(WF, 'finished(self.reservations.complete(idempotency_key, token=holder_token), "complete", stop=False)',
                                          "self.reservations.complete(idempotency_key, token=holder_token)")],
    "a promised record is a record": [(WF, 'finished(self.evidence_sink.record(record), "record", stop=False)', "self.evidence_sink.record(record)")],
    "an awaitable is a result": [(CON, "inspect.isawaitable(value) or inspect.isgenerator(value)", "inspect.isgenerator(value)")],
    "a generator is a result": [(CON, "inspect.isawaitable(value) or inspect.isgenerator(value)", "inspect.isawaitable(value)")],
    "an async generator is a result": [(CON, " or inspect.isasyncgen(value)", "")],
    "a future is a result": [(CON, " or isinstance(value, concurrent.futures.Future)", "")],
    "a refusal before the effect is not called one": [(CON, '": refused before execution" if before_effect else', '"" if before_effect else')],
    # 3: what a promise is recorded as, and whether it is stopped
    "a promise without a key is FAILED": [(WF, " and not isinstance(exc, UnfinishedWork)", "")],
    "a promise is not stopped": [(CON, '("cancel", "close") if stop', '() if stop')],
    "a future is not cancelled": [(CON, '("cancel", "close") if stop', '("close",) if stop')],
    "a promise that will not stop is let through": [(CON, "contextlib.suppress(Exception)", "contextlib.suppress(AttributeError)")],
    "a promised record is stopped": [(WF, '"record", stop=False)', '"record")')],
    "a promised complete() is stopped": [(WF, '"complete", stop=False)', '"complete")')],
    # 4 and 5: the caller's metadata
    "the caller's own object is recorded": [(WF, "            metadata=noted,\n", "            metadata=dict(metadata or {}),\n")],
    "the caller's object is checked, not the copy": [(EV, "if name in copy]", "if name in (metadata or {})]")],
    "the keys stay as the caller made them": [(EV, "str.__str__(key) if isinstance(key, str) else key", "key")],
    **{f"{name} may be written by the caller": [(EV, "if name in copy]", f"if name in copy and name != {name!r}]")] for name in NAMES},
    "authorize() takes any metadata": [(GOV, AUTHORIZE, AUTHORIZE.replace("caller_metadata(metadata)", "dict(metadata or {})"))],
    "revoke() takes any metadata": [(GOV, REVOKE, REVOKE.replace("caller_metadata(metadata)", "dict(metadata or {})"))],
    # 6: the governor's sink
    "authorize() uses a declared sink": [(GOV, AUTHORIZE, AUTHORIZE.replace(SINK, ""))],
    "revoke() uses a declared sink": [(GOV, REVOKE, REVOKE.replace(SINK, ""))],
    "the registry changes on a promise": [(GOV, 'finished(self.sink.record(evidence), "record")', "self.sink.record(evidence)")],
    "the governor leaves the promise running": [(GOV, 'finished(self.sink.record(evidence), "record")', 'finished(self.sink.record(evidence), "record", stop=False)')],
}

if __name__ == "__main__":
    sys.exit(check(MUTANTS, ["test_nr2_unfinished_work.py"]))
