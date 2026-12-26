# NR-1, Amendment 3: the ledger file changes underneath a run

**Committed before the change exists.** 2026-12-26, at `da122ca` plus documents. Found by looking for a "tenth way" after NR-1's results were written.
[`NR1_PREREG.md`](NR1_PREREG.md) and Amendments [1](NR1_AMENDMENT1.md) and [2](NR1_AMENDMENT2.md) are unchanged.

## What was seen (exploration, `results/nr1/exploration/changed_ledger.py`)

Run r0 is recorded. While r1 is in its executor, the ledger file changes. Nothing fails and nothing is interrupted.

| Change | `FileLedger` | `AnchoredFileLedger` |
|---|---|---|
| the file is deleted | r1 and r2 return `executed=True`. **The ledger cannot be opened again** | r1 and r2 return. **The ledger opens with r1 and r2. r0 is gone and nothing says so** |
| the file is emptied | the same | the same |
| a second ledger object on the same path writes a record, for example an executor that keeps records itself | r1 and r2 return. **The ledger cannot be opened again** (forked chain) | opens with all four records |

**The anchored ledger exists to notice exactly this, and it launders it.** It reads its anchor once, when it is opened. Every later write checks the file
against that old copy, or against nothing if the ledger was new, and then writes a fresh anchor that matches the shortened file. The published `v0.2.0`
and `main` behave the same way. All existing rollback tests open a new object after the damage, which is the one case that works.

## Change

**A ledger object never forgets what it has seen.**

1. Both ledgers: if the file is not as this object left it, it is read again. If it has grown, the chain continues from its end. If a record that this object has seen is
   missing or different, `append()` and `contains()` raise, and keep raising. So the next run is refused before its effect.
2. `AnchoredFileLedger` reads its anchor from disk every time it reads the ledger, under the same lock.

## Cases and predictions, both ledgers unless stated

| # | While r1 is in its executor | After |
|---|---|---|
| G1 | the ledger file is deleted | r1 raises (its record cannot be written); r2 is refused before its effect; the anchor is not rewritten |
| G2 | it is emptied | the same |
| G3 | it is cut back by one record, or an older copy is put back (three records before r1) | the same |
| G4 | another object writes one record | r1 and r2 return; the ledger opens with all records in one chain |
| G5 | anchored only: the ledger **and** its anchor are deleted | the same as G1: the object still knows |
| G6 | anchored only, two processes' worth of objects: B writes r1 after A was opened, the file is cut back to r0, A writes | A raises. Before: accepted, and the anchor then agreed |

Refuted if any cell differs. Unchanged: the NR-1, X9 and SQ-1 digests, Amendment 2's cases, FI (storage faults S1 to S6), the test suite.

## Limits

r1's own effect has no ledger record in G1 to G3, but its caller is told; that is case O1 again, and the journal covers it (X9). A change that keeps the file's size
is seen only by `AnchoredFileLedger`, or at the next opening. After a restart, `FileLedger` still cannot tell a deleted ledger from a new one. Writers that
are really simultaneous stay unsupported for `FileLedger`.

Provenance: Claude (Anthropic, Opus 5.6) → human validation: not performed → human direction and responsibility: Chad Holland. Review level:
direction only.
