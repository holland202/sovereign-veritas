# NR-1, Amendment 1: a nesting limit, because one deep record can make later runs lose theirs

**Committed before the change to `sovereign_veritas/` exists.** 2026-12-25. The harness exists, uncommitted, and has been run only
on the old code. [`NR1_PREREG.md`](NR1_PREREG.md) is unchanged; this file adds to it.

## What was seen (exploration, `results/nr1/exploration/later_run.py`)

Every append re-checks all earlier records. If one of them is nested deeply, that check needs a deep stack, and a **later, harmless
run** that starts from a slightly deeper stack fails after its effect:

| Python | First run nested | A later run loses its record from this many extra calls on |
|---|---|---|
| 3.11 | 480 | 20 |
| 3.11 | 400 | 180 |
| 3.13 | 480 | 505 |
| 3.11, 3.12, 3.13 | 50 | never, in 0 to 695 |

`Ledger` and `FileLedger` are affected. `AnchoredFileLedger` is not: it re-reads the file before the effect. So change 1 as registered is not enough. It
checks this run's record, and the record that breaks the ledger can be an earlier one, whose content a planner chose.

## Added to change 1

- **A record nested more than 50 levels deep is refused before execution,** the record itself counted as the first level. The package
  verifier reads at most 64 levels (`MAX_JSON_DEPTH`) and a package wraps the record in a few of its own, so a deeper record could
  never be verified anyway.
- **150 stack frames to spare, not 50:** enough to re-check any earlier record of at most 50 levels.

## Added cases and predictions

| # | Situation | Before | After |
|---|---|---|---|
| N1 | as registered, and the depths that run are now reported | a window | no window; every depth that is not refused has its record; depth 5 runs, depth 200 is refused |
| N2 | first run nested 480, 200, 46 or 5; then a harmless second run from every extra stack depth from 0 to 950 | some second run has an effect and no record | **none** |

P1 covers both. The mutant check (P6) treats the limit and the spare frames as two separate reverts.

## Two clarifications

- **INCONCLUSIVE rule.** "Any store failure" can only mean `complete()` and `unknown()`. A failing `reserve()` comes before the effect, so it can
  never be seen after one.
- **Change 6 also needs the decision to be ALLOW.** A caller's own metadata can already put `execution_status: SUCCEEDED` on a refused record
  (read in the code, not changed here; the package verifier rejects such a record). `executed` must not repeat that claim.

## Limits

An earlier record deeper than 50 levels that is already in a ledger, or was appended without the workflow, still has the old effect.

Provenance: Claude (Anthropic, Opus 5.6) → human validation: not performed → human direction and responsibility: Chad Holland. Review level:
direction only.
