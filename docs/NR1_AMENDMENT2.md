# NR-1, Amendment 2: one failed ledger write must not cost the records after it

**Committed before the change exists.** 2026-12-26, at `189516a`. [`NR1_PREREG.md`](NR1_PREREG.md) and
[Amendment 1](NR1_AMENDMENT1.md) are unchanged. The process keeps running throughout, so this belongs to NR-1's question.

## What was seen (exploration, `results/nr1/exploration/failed_write.py`)

Run r1's ledger write fails once. Then r2 runs normally.

| How r1's write fails | `FileLedger` | `AnchoredFileLedger` |
|---|---|---|
| half of the line is written (disk full) | r2 returns, `executed=True`. **The ledger cannot be opened again** | r2 is refused before its effect, and so is every later run |
| the line is written, its sync fails | r2 returns. **The ledger cannot be opened again** (forked chain) | opens: r0, r1, r2 |
| Ctrl-C right after the sync | r2 returns. **The ledger cannot be opened again** (forked chain) | opens: r0, r1, r2 |

In the first column every record after the failure is accepted and unreadable, and nobody is told until the next start. A text search
finds a torn last line after a crash on record (fail closed), but not a process that goes on after one.

## Change, in `FileLedger.append()`

If the write fails for any reason, look at what this call put at the end of the file. If the whole line is there, it is a record like any other, and
the chain continues from it. Otherwise cut the file back to where this call began. The failure is still raised. If that repair fails too, the ledger takes
nothing more, and `contains()` says so, so that a run is refused **before** its effect.

Only bytes written by the failed call are ever cut.

## Cases and predictions, both ledgers

| # | Situation | After |
|---|---|---|
| L1 | half of r1's line is written | r1 raises; r2 returns; the ledger opens with r0, r2 |
| L2 | r1's line is written, its sync fails once | r1 raises; r2 returns; the ledger opens with r0, r1, r2 |
| L3 | Ctrl-C right after r1's sync | the same as L2 |
| L4 | r1's write fails and so does the repair | r1 raises; r2 is refused before its effect; the file is not touched again |

Refuted if any cell differs. Unchanged: the NR-1 and X9 digests, SQ-1 in `--expect-fix`, the test suite.

## Rival

**Read the file again before every append,** as `AnchoredFileLedger` does. It closes L2 and L3, and it turns L1 into a stop: safe, but every later run is
refused until a person repairs the file. The exploration's right-hand column is that rival's result.

## Limits

A crash in the middle of a write still leaves a torn line, which still needs a person: after a restart nobody knows any more which bytes belong to the
unfinished write. One writer per `FileLedger`, as before. The disk is simulated full by an injected error.

Provenance: Claude (Anthropic, Opus 5.6) → human validation: not performed → human direction and responsibility: Chad Holland. Review level:
direction only.
