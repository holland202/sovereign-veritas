# Blind review of EX-1 (execution journal and effect receipts)

`REPORT.md` is the reviewer's report, verbatim. The reviewer was a Claude subagent started by the
session that wrote the code: same vendor, separate context, no access to `docs/EX1_RESULTS.md` or
`results/ex1/`. That separates the context, not the judgment, so this is **not** an independent
review. The target was commit `b7d072b`.

## What is here, and what was lost

This record was written on 2026-10-07 and not committed. The container that held it was replaced.
On 2026-12-25 it was recovered from the session transcript, which contained the text of the files.

| Item | State |
|---|---|
| `REPORT.md` | Recovered verbatim. sha256 `06dda32307fa7ac57c977f5c83051c60340baabaaacb34bd847912a01e5633dc` |
| `pocs/`, 18 scripts | Recovered verbatim from terminal output. Each has the line count recorded by `wc -l` before the loss, and each parses |
| `pocs/`, 11 more scripts | **Lost**: `f3_torn_read_false_corrupt`, `f3b_torn_read_single_big_append`, `f3c_torn_read_coordinator_only`, `h1_concurrency_crash_stress`, `h2_receipt_identity_tricks`, `h3_intent_id`, `h4_table_properties`, `i2_campaign_fault_never_fires`, `i4_mutant_attribution`, `instrument_mutation_matrix`, `probe_depth_window` |
| Reviewer's `outputs/`, `baseline/`, target checksums | **Lost**. `REPORT.md` quotes the outputs it relies on |
| `head_repro/` | The author's re-run of 17 PoCs at `230f3e4`, recovered from terminal output with long lines cut (see each file's header) |
| Re-run of the `no-lock` flake count (I-4) | **Lost**: started, result never read |

So the held claims that rest on a lost script (the 240-round concurrency stress, the receipt
identity cases, the table properties, the 26-mutant instrument matrix) can be read in `REPORT.md`
but not re-run from this directory. They count as *reported by the reviewer*, not as reproducible.

The scripts end in `.py.txt` so that this repository's own test and lint tools do not treat them as
its code. They name paths of the lost container (`/home/user/review_ex1`), which must be edited to
run them.

What was done about each finding is in `docs/EX1_RESULTS.md`, addendum 2.
