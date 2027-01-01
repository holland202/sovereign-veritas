# NR-2 results: a promise is not a result

Registration `0f6f1e5`, Amendment 1 `8e3cde9`. Self-tested. 2027-01-01.

## What failed or was wrong, first

1. **Two of my earlier claims were too strong.** C39 (NR-1): an `async` evidence sink left an effect with no record. C38 (X9): metadata passed as pairs could hide a lost
   effect from `recover()`. Both are corrected.
2. **A registered prediction about a rival is REFUTED.** I predicted that "refuse an awaitable result of the executor" leaves five of ten kinds open. It leaves **six**: an
   `asyncio` task is refused and recorded as `FAILED`, and its work happens afterwards (V5). The rival is worse than I had predicted.
3. **The registration was incomplete.** It missed the governor's sink (Amendment 1, registered before the change).
4. **My harness first compared more than was registered** (how two runs of `reserve` end on the old code); 10 cells differed. Corrected before the change existed.
5. **Two checks could not fail at first.** Stopping a promised `complete()` was noticed by no test; one was added. NR-1's mutant "executed ignores the decision" survived,
   because its only case is now refused; the guard is now asked directly.
6. **Found, not fixed:** a dictionary with the keys 9 and 10 makes the ledger unreadable for good (T42).

## Outcome

| ID | Outcome |
|---|---|
| P1, P2, P3, P7, P8 | HELD, 6 of 6 checks, same digest on Python 3.10 to 3.14 (`results/nr2/run_registered.txt`) |
| P4 control | HELD, 5 of 5 on the old code, exit 1 (`results/nr2/run_before.txt`) |
| P5 | the test suite: only NR-1's C3 changed, as planned. The other CI steps are checked by CI, not by a full local run |
| P6 | HELD after the added test: 48 of 48 mutants killed (`results/nr2/run_mutants.txt`) |
| Rivals | 3 of 4 as registered (`results/nr2/run_rivals.txt`) |

Over the 83 judged rows, before and after: a false `SUCCEEDED` 31 and 3; an effect without a record 20 and 2; two effects under one key 10 and 1; an effect without the
sensor's reading 10 and 2; `FAILED` with a later effect 0 and 0. Governor, registry changed without a record: 20 and 2 of 30. What remains is the returned function, which
nothing recognises, and for the sensor also `yield`, which is accepted on purpose.

**For somebody who knows that a component is asynchronous, a small adapter that waits for it is better than this refusal:** the action then really runs (8 of 10 kinds).

## Limits

As registered. `SUCCEEDED` means "the executor returned a finished value", not "the effect happened". **NOT VALIDATED on the S25.** No outside review. Not in `v0.2.0` or on `main`.

## Unrun next step

Does the verifier see what the predictor saw? And T42, which needs its own registration.

## Provenance

Claude (Anthropic, Opus 5.6) → human validation: not performed → human direction and responsibility: Chad Holland. Review level: direction only.
