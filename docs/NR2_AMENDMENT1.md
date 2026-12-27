# NR-2, Amendment 1: the governor calls a sink too

**Status: REGISTERED. Nothing is built.** 2026-12-27, after the harness and its control (`b5e66ea`), before any change to the package. Extends `docs/NR2_PREREG.md`
(`0f6f1e5`), which stays as it is.

## Why

The registration checks what a component returns "at `observe`, `reserve`, `execute`, `complete` and `record`". I had looked at the workflow only. `CapabilityGovernor` calls a
sink's `record()` as well. Seen on the unchanged code (`results/nr2/exploration/governor_and_coordinator.py`):

- **With an `async` sink, `authorize()` grants the capability and `revoke()` withdraws it, both return normally, and nothing is recorded.** The class promises "only after
  recording evidence".
- `ExecutionCoordinator` (EX-1), used on its own, does not have the problem: it believes only a receipt that it can read and an answer that is exactly `True`. Nothing changes there.

While writing the check for names I also found a fifth way past it: a text key that denies being equal to its own text. `name in metadata` is false, and the name is written all the same.

## What is added to the change

6. `authorize()` and `revoke()` refuse a sink whose `record` is declared `async` or with `yield`, before anything is written or changed. If `record` returns a promise, they raise
   `UnfinishedWork` and leave the registry as it was. Here the promise **is** stopped where possible: the change it would describe is not going to happen.
7. The copy of the caller's metadata has plain text keys, so that the check sees what will be written.

## Tables, derived

- **Governor's sink:** the ten kinds × (authorize, authorize something unregistered, revoke). Before: returns, 0 records when the call ends, and the registry is changed (not for
  the unregistered one); later 1 record for the futures and the task. After, declared: refused, 0 records, also later, registry unchanged. Returned: `UnfinishedWork`, registry
  unchanged, later 1 record for the running future only. A function: as before, open.
  Rule **V6**, "the registry was changed and there was no record when the call ended": 20 cells before, 2 after.
- **Fifth form of metadata:** nine names × (Gate allows, Gate refuses). Before: the caller's words are in the ledger file in 18 of 18 cells. After: refused before anything runs, 18 of 18.

| ID | Prediction | Refuted if |
|---|---|---|
| P7 | every "After" cell of the governor's sink, and V6 | any differs |
| P8 | every "After" cell of the fifth form | any differs |

P4 (control on the old code) and P6 (each change reverted alone is noticed) apply to these as well.

## Found at the same time, and not part of this

**A record can be accepted and then not be readable.** A dictionary whose keys are the numbers 9 and 10, anywhere in the parameters, the metadata or the prediction, is written in the
order 9, 10 and read back in the order "10", "9". Its digest no longer matches, the ledger says `ledger content tampered`, and every later run is refused
(`results/nr2/exploration/unreadable_ledger.py`; the same in `v0.2.0` and on `main` at `03a158d`). It needs its own registration. **It stays open here.**

## Provenance

Claude (Anthropic, Opus 5.6) → human validation: not performed → human direction and responsibility: Chad Holland. Review level: direction only.
