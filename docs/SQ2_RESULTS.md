# SQ-2 results: a finished key stays finished, a claim is synced to disk, and a lock error ends the wait

Registration: [`SQ2_PREREG.md`](SQ2_PREREG.md), committed alone and pushed at `33457ba`. Change and recorded runs at `837d0bb`. Linux x86_64
container; the real Windows test ran in CI. **NOT VALIDATED on the S25.**

## Limits and bad news first

- **A move without a token is still accepted on a key that is held.** Someone with the store in hand can mark a running holder's key UNKNOWN, release it, and let a
  second run start. It is now marked in the key's history, not prevented: the store cannot tell an operator from a mistake. **Requiring the token is
  Chad's decision.** On its own it would not have been enough: with that rule alone, SQ-1's T1 still gives 2 effects (`results/sq2/run_rival.txt`).
- **Whoever can write the directory can free a key** by deleting its file. The store cannot notice that. With the journal, the ledger does ([X9](X9_RESULTS.md), J8).
- **No failure on a real file system was ever shown for the missing directory sync.** On ext4 nothing was lost without it (SQ-1 D4). The change is for
  file systems that promise less, and it was checked only in a model.
- **If Windows reports a permanent failure as `EDEADLOCK`, the wait still never ends.** Microsoft's text does not say, and it could not be produced.
- **Self-tested.** One mutant survived the first run (a release was not followed by a sync); the test was made stricter.

## The pasted review, point by point

The text names no author and says it ran nothing. Each point was checked before anything was changed.

| Point | Finding | Now |
|---|---|---|
| Windows retries without end | confirmed with a stand-in, for every error | only the two documented held-lock errors are retried |
| the wall clock can jump | a repeat stays refused in every state. Only the moment when a person may release a key moves | unchanged, pinned by a test |
| the directory is not synced | confirmed (SQ-1 D1, D2) | synced after every new name |
| the ownership token is optional | the workflow always shows it; others need not | COMPLETED is final, no entry from nowhere, untokened moves are marked |
| anyone with file access can edit entries | confirmed | a stated limit |
| a reservation is not proof of an effect | true, and the reason for X9 | see [X9](X9_RESULTS.md) |

## Result: 18 of 18 (`results/sq2/run_expect_fix.txt`)

```
FILE    130  270    0    1 |           160 |            0 | B0:107 B1:38 B2:46 B3:38 B4:30 B5:47 B6:39 E1:46 E2:38 E3:45
dirs   {'as_is': {'fsync_file': 1, 'fsync_dir': 1, 'effects': 1}, 'dirsync': {'fsync_file': 1, 'fsync_dir': 2, 'effects': 1}}
VERDICT 18 of 18 as registered in SQ-2 (D4 and D5: tools/sq1_block_image.py)
DIGEST e25859a8d4fdf693938d4f8b4af2dceabcafcbc58875edbfd7d08727c9a98321
```

| ID | Prediction | Result |
|---|---|---|
| S1, S2 | T1 and T2 give 1 effect; T3 creates nothing | HELD in both stores |
| S3 | one directory sync per claim; 1 effect in the power-loss model | HELD |
| S4 | the Windows wait | HELD: 6 stand-in cases, and on real Windows (Python 3.10, 3.12, 3.14, CI at `b980c20`) a lock held for 12 s was waited for |
| S5 | nine kinds of damaged entry read the same way | HELD |
| S6, S7 | untokened moves are marked; the clock never lets a repeat through | HELD |
| S8 | SQ-1's 2,000 counts are unchanged | HELD |
| S9 | the other store experiments are unchanged | HELD: RK-2, RK-3, MP-1, RL-1, KC-1, SEC-005, SEC-006. JG-2's digest moved because it lists source line numbers |
| S10 | each change reverted alone is noticed | HELD after the correction: 13 of 13 |

**Control.** 21 of the 34 new tests failed on the old store (`results/sq2/tests_before.txt`). A store that never refuses still fails P1. SQ-1's registered
mode now reports T1, T2, T3, D1 and D2 refuted and exits 1, as intended: they predicted defects that are gone.

**What did not change:** 130 of 400 intents still get no effect, and 160 effects still have no record. SQ-2 does not touch either.

## Unrun next step

The same check on F2FS on the S25, by the image method of `tools/sq1_block_image.py`.

## Provenance

Review: author not named, pasted by Chad Holland. Everything else: Claude (Anthropic, Opus 5.6) → human validation: not performed → human direction and
responsibility: Chad Holland. Review level: direction only.
