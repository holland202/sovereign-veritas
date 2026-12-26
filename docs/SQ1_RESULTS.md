# SQ-1 results: with a stable key and the file store, no sequence gave a second effect; the price is effects that never happen or are never recorded (17 of 17 as registered, plus D4 and D4c)

Registration: [`SQ1_PREREG.md`](SQ1_PREREG.md), committed alone and pushed at `7851894` before any code. Harness
`d760424`, scored run at that commit, digest pinned afterwards. `sovereign_veritas/` is unchanged. Linux x86_64
container, Python 3.13.18. **NOT VALIDATED on the S25.**

## What could have gone wrong, and what is bad news, first

- **"17 of 17 as registered" does not mean the system passed.** P2 to P5, P8, P9, T1 to T3 and D2 are predictions of
  failure or of a limit.
- **Self-tested.** Claude (Opus 5.6) registered, built, ran and judged this. P7 compares the harness with a rule model by
  the same author, so a shared mistake would agree with itself.
- **No arm is exactly-once.** The safest arm (FILE) left 130 of 400 intents with no effect at all.
- **Of FILE's 270 single effects, 160 have no evidence record.** The process died, or the write failed, between the
  effect and the record, and the key then refused every retry. The reservation is the only trace (known from RK-2 R6; the
  sequences show how many of the generated fault patterns end there).
- **A completed key can be reopened (T1, T2). Not found recorded before.** `complete()` then `unknown()` moves a key from
  COMPLETED back to UNKNOWN, with the holder's own token or with none. `release()` is then accepted and a retry gives 2
  effects. `_move` has no check on the state it moves from. **Not reached through `EvidenceWorkflow`** (P10: 0 of 400);
  it needs a caller with direct access to the store.
- **`complete()` on a key nobody reserved creates a COMPLETED entry in the file store (T3)** and blocks the first real
  run. The memory store raises `TypeError` instead, so the two stores differ.
- **One deviation, made on dev seeds before any scored run.** The registration contradicted itself for the memory store:
  the fault table put B1 "before the claim", while the rule model refuses a held key first. The first dev run showed one
  mismatch from this (MEM, faults B4 E3 B1 N: 3 effects against 2). The harness now lets B1 fire only when the claim would
  succeed, which is how the file store already behaves. The registration text is unchanged.
- **Percentages here are not field rates.** Faults were drawn uniformly.

## Output, scored run (verbatim, `results/sq1/run_registered.txt`)

```
SQ-1 | registered run | 400 trials per arm
arm     N=0  N=1  N>1  max | N=1 no record | false FAILED | fired
FILE    130  270    0    1 |           160 |            0 | B0:107 B1:38 B2:46 B3:38 B4:30 B5:47 B6:39 E1:46 E2:38 E3:45
MEM      57  178  165    4 |            46 |            0 | B0:107 B1:61 B2:80 B3:68 B4:63 B5:78 B6:74 E1:79 E2:70 E3:72
NOKEY    25  196  179    4 |             0 |           69 | B0:88 B1:0 B2:72 B3:66 B4:0 B5:77 B6:77 E1:85 E2:69 E3:72
FRESH    28  125  247    4 |             0 |            0 | B0:107 B1:76 B2:92 B3:80 B4:79 B5:97 B6:88 E1:101 E2:83 E3:85
SAB      28  125  247    4 |             0 |            0 | B0:107 B1:76 B2:92 B3:80 B4:79 B5:97 B6:88 E1:101 E2:83 E3:85
file   T1=['COMPLETED', 'UNKNOWN', 'accepted', 'accepted', 2]  T2=['COMPLETED', 'UNKNOWN', 'accepted', 'accepted', 2]  T3=['accepted', 'COMPLETED', 'ReservationRefused', 0]  T4=['COMPLETED', 'COMPLETED', 'ValueError', 'ReservationRefused', 1]
memory T1=['COMPLETED', 'UNKNOWN', 'accepted', 'accepted', 2]  T2=['COMPLETED', 'UNKNOWN', 'accepted', 'accepted', 2]  T3=['TypeError', None, 'accepted', 1]  T4=['COMPLETED', 'COMPLETED', 'ValueError', 'ReservationRefused', 1]
dirs   {'as_is': {'fsync_file': 1, 'fsync_dir': 0, 'effects': 2}, 'dirsync': {'fsync_file': 1, 'fsync_dir': 1, 'effects': 1}}
  P1   HELD
  P2   HELD
  P3   HELD
  P4   HELD
  P5   HELD
  P6   HELD
  P7   HELD
  P8   HELD
  P9   HELD
  P10  HELD
  T1   HELD
  T2   HELD
  T4   HELD
  T3   HELD
  D1   HELD
  D2   HELD
  D3   HELD
VERDICT 17 of 17 as registered (D4 and D5: tools/sq1_block_image.py)
DIGEST 04a71da6b728222136bc17cc9e38da27705c237b4e4c602f3903dbdf5224a79c
exit 0
```

Three repeats gave the same digest. `--sabotage` (FILE gets a store that never refuses): P1, P2, P7 and P8 REFUTED, FILE
goes to 247 of 400 with N > 1, exit 1 (`results/sq1/run_sabotage.txt`).

## Output, block image (verbatim, `results/sq1/run_block_image.txt`)

```
kernel 6.18.44-fc-v5705
ext4 {'files': ['.json', '.lock'], 'state': 'IN_FLIGHT', 'retry': 'ReservationRefused', 'effects': 1, 'unsynced_lost': True}
ext2 {'files': ['.json', '.lock'], 'state': 'IN_FLIGHT', 'retry': 'ReservationRefused', 'effects': 1, 'unsynced_lost': True}   (D5: not scored)
  D4   HELD
  D4c  HELD
exit 0
```

Four repeats gave the same lines.

## The three properties

| Arm | Safety, N ≤ 1 | Liveness, N ≥ 1 | Exactly once, N = 1 |
|---|---|---|---|
| FILE: stable key, file store | **400 of 400** | 270 of 400 | 270 of 400 |
| MEM: stable key, memory store | 235 of 400 | 343 of 400 | 178 of 400 |
| NOKEY: no key | 221 of 400 | 375 of 400 | 196 of 400 |
| FRESH: new key per attempt | 153 of 400 | 372 of 400 | 125 of 400 |
| SAB: negative control | 153 of 400 | 372 of 400 | 125 of 400 |

- **A fresh key per attempt did no better than a store that never refuses:** the two rows are identical.
- **NOKEY's partial protection** is the `record_id` check, which works only if the client reuses the id and the earlier
  record was written. NOKEY also recorded FAILED for 69 attempts whose effect had happened (known from RK-1 and XB-2 P4).
- **MEM** doubled only in trials with a process death (P3).

## Directory durability

- `reserve()` syncs the file and never the directory (D1). POSIX does not promise that the name survives power loss, and
  under the harshest reading a retry gives a second effect (D2, a model; D3 shows one directory fsync closes it there).
- On a real ext4 image copied at the moment of the effect, the reservation **did** survive, while an unsynced file in the
  same image was lost (D4, D4c). ext2 after `e2fsck` behaved the same (D5, not scored).
- So this is a **portability gap, not a demonstrated failure on ext4**. Other filesystems (F2FS, which Android often uses),
  mount options and drive caches were not tested.

## The review's additional findings, sorted

| Point raised | Status |
|---|---|
| Reservation store and key are optional | KNOWN (RK-2). A key without a store is refused before anything runs |
| Memory reservations do not survive a restart | Implied by the class's docstring; now measured (P3) |
| Different keys for one intent defeat deduplication | KNOWN (RK-2 R3); measured in sequences (P5) |
| Directory metadata is not synced | **NEW**: D1 to D4 |
| Holder tokens are optional | KNOWN (RK-3, SEC-005). **NEW** consequence: T1, T2, and T1 needs no missing token |
| Release authority is not authenticated | KNOWN (RL-1). Not rerun |
| Late holders need a fence at the target | KNOWN (RK-3 E1, OBS-1). Not rerun |

"NEW" means not found by a text search of this repository and open PR #131. It is not a claim about prior art elsewhere.

EX-1 in open PR #131 is the closest earlier work: a separate `ExecutionJournal` that writes DISPATCHED before the effect,
with its own crash campaign and state-machine fuzz. It is not on `main` and was not tested here.

## Baseline skips

The baseline at `980ded9` was 542 passed, 50 skipped. 49 skips needed `ssh-keygen` and 1 needed `pymavlink`. With both
installed in the same container: **592 passed, 0 skipped**. All 50 were missing tools, none a platform or known failure.

## Shows, and does not show

- **Shows (implementation, this fault set):** the keyed file path held at one effect or fewer in 400 random sequences with
  real process deaths, and an independent counter would have seen it fail.
- **Does not show:** races, lease expiry or late holders; real power loss; Windows or macOS; the S25; fault patterns not
  in the generator; independent validation.

## Candidate fixes (proposals only; nothing changed)

1. Refuse any move out of COMPLETED, and refuse `complete()` or `unknown()` on a key that was never reserved (T1 to T3).
2. Sync the directory after a claim (D2). Small, but it needs a Windows path.
3. Decide whether an ALLOW with no key may execute at all. This changes behaviour for every existing caller.
4. The missing record needs a durable write before the effect. EX-1 is a candidate, so review it before designing another.

## Unrun next step

Register fix 1 and rerun SQ-1, RK-2, RK-3 and SEC-005 against it.

## Provenance

Requirements: a read-only source review by ChatGPT (OpenAI), passed on by Chad Holland on 2026-12-25; it ran nothing.
Registration, harness, runs and this text: Claude (Anthropic, Opus 5.6) → human validation: not performed → human
direction and responsibility: Chad Holland. Review level: direction only.

---

## Update, 2026-12-25: two weaknesses in this harness, and a rerun on the new `main` (the text above is unchanged)

A source review of PR #132 by ChatGPT (OpenAI), at `f4ed15b`, raised the points below. It ran nothing.

**The first harness could hide a software failure (confirmed).** It treated every exception as an ordinary lost answer. With
a planted `TypeError`, the original scoring still said `17 of 17` with the same `DIGEST` and `RECORDED MATCH`. The hardened
harness reports 412 unexpected exceptions and exits 1. On the real code it finds **0**, so the first run's result stands,
but the first run alone could not have shown that.

**The digest left out the evidence measurements (confirmed).** `FULL_DIGEST` now covers every per-trial measurement and
every attempt outcome.

| ID | Prediction | Result |
|---|---|---|
| R1 | 0 unexpected exceptions in 2000 arm-trials | HELD |
| R2 | original result and `DIGEST` unchanged | HELD |
| R3 | the original scoring is blind to the planted bug | HELD (a defect in the harness) |
| R4 | the new check sees it in every arm, exit 1 | HELD |
| R5 | `FULL_DIGEST` identical in 4 runs | HELD |
| R6 | on `main` at `22d5b5b`: same result, both digests, 0 unexpected | HELD |
| R7 | T1, T2, T3 and D1 still present there | HELD |
| R8 | `--sabotage` and `--plant` still exit 1 there | HELD |

Registrations: [Amendment 1](SQ1_AMENDMENT1.md) (`71f72e7`), [Amendment 2](SQ1_AMENDMENT2.md) (`e6bc61a`), each pushed before
the work it covers. Raw output: `results/sq1/amendment1/`, `results/sq1/amendment2/`.

**Corrections to the text above**

- EX-1 was in PR #131 when this was written. It reached `main` with PR #130. `EvidenceWorkflow` does not use it yet; joining
  the two is registered there as X9 and unrun.
- The fixes listed above are proposals. **No fix has been written**, in this PR or elsewhere.

**Points that stay open**

- **Shared author.** The rule model and the harness are both Claude's.
  [`independent_model/`](../results/sq1/amendment1/independent_model/README.md) holds the inputs and the observed counts in
  separate files so someone else can check with their own model.
- **Power loss.** Killed processes and a copied disk image do not establish physical power-loss resilience.
- **The B1 deviation** stays on record above.

Provenance: review points by ChatGPT (OpenAI), source review only. Amendments, code, runs and this text: Claude (Anthropic,
Opus 5.6) → human validation: not performed → human direction and responsibility: Chad Holland. Review level: direction only.

---

## Update, 2026-12-26: fixes 1 and 2 are built, and fix 4 exists as an option (the text above is unchanged)

- **Fixes 1 and 2** are registered and built as [SQ-2](SQ2_RESULTS.md): T1, T2, T3, D1 and D2 no longer occur, and all 2,000 counts are the same. The registered run of this
  harness now reports those five as refuted and exits 1, because they predicted defects. Use `--expect-fix`.
- **Fix 4** exists as an option, `EvidenceWorkflow(journal=...)`: on the same 400 trials, 0 effects without a record and 106 intents without an effect, against 160 and 130 for the
  file store ([X9](X9_RESULTS.md)).
- **Fix 3,** whether an ALLOW without a key may run at all, is still the owner's decision.
- The question of an independent rule model stays open, and `independent_model/` is unchanged.
