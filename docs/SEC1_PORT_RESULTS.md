# SEC-1 port: results

**Registration:** [SEC1_PORT_PREREG.md](SEC1_PORT_PREREG.md), committed before the fix.
**State:** all five predictions held, in a Linux x86_64 container with Python 3.13.18. NOT yet run on the S25 (C-DEVICE).
**Authors:** Claude (Anthropic, Opus 5.5), at Chad Holland's direction (2026-11-30). Human review level: direction
only. Self-tested (M10): Claude wrote the fix and the tests that check it. No independent human security review.

## What was wrong (failures first)

The public v0.2 line still had all three defects after the 2026-11-29 write-up described them as fixed. The fixes
existed only on the v0.3 development line. At `7c9dcf9`:

- **F1.** With an empty PATH entry, a planted `./ssh-keygen` that exits 0 turned a junk signature into
  `authenticity=SIGNED:sec1`. `sign_package.py` ran the planted binary and passed it the private key path.
- **F2.** A package over 16 MiB was read whole. The oversize test got `COULD NOT LOOK: KeyError: 'artifact'` (exit 2,
  after reading and parsing it all), not a size refusal. A 2 GiB sparse file under a 1 GiB memory cap ended with
  exit 1, not a size verdict.
- **F3.** A FIFO with no writer hung both the verifier and the consumer until the 30 s test timeout killed them.

## Predictions

| ID | Prediction | Result | Evidence |
|---|---|---|---|
| R1 | New F1/F2/F3 tests fail before the fix; FIFO tests by timeout | **Held.** 9 failed, 5 passed; both FIFO tests `TimeoutExpired` | [before_fix.txt](../results/sec1_port/before_fix.txt) |
| R2 | Every new test passes after the fix | **Held.** 14 passed | [after_fix.txt](../results/sec1_port/after_fix.txt) |
| R3 | Controls pass before and after (absolute PATH still rejects junk; B0 verifies directly and via symlink; a package of exactly 16 MiB is read) | **Held.** The 5 controls passed in both runs | both files |
| R4 | Full suite passes | **Held.** 586 passed, 1 skipped | this run |
| R5 | Reverting the code change makes the new tests fail again | **Held.** `tools/` stashed: 9 failed, 5 passed; restored: 14 passed | this run |

## Change

`tools/verify_package.py` (`resolve_ssh_keygen`, `read_package_bytes`, `MAX_PACKAGE_BYTES = 16 MiB`),
`tools/sign_package.py` (refuses a relative ssh-keygen) and `tools/consumer.py` (reads through
`read_package_bytes`). No Gate rule, contract text, vector or package format changed.

## Device run (S25, 2026-11-30, appended after merge)

Chad Holland ran the new tests on the Galaxy S25 Ultra (Termux, aarch64) at `119e955`: **1 failed, 13 passed.**
`test_f2_huge_sparse_file_is_refused_without_reading_it` got exit −6 with no output. A diagnostic, predicted
before it ran, found the cause in the test, not the fix. Under a 1 GiB `RLIMIT_AS`, Python itself aborts on the
device (`python -c pass` exits −6). Uncapped, the verifier refuses the 2 GiB sparse file with exit 2 and
`package exceeds the verifier limit of 16777216 bytes`. Raw lines: [s25_device.txt](../results/sec1_port/s25_device.txt).

The test now asserts the uncapped size verdict on every Linux/Android host. It runs the capped "without reading it"
half only where Python starts under the cap, and skips that half otherwise. On the S25, then, that half is
untested: the device shows the refusal, not that the file was never read.

## Open doors

- Windows: executable resolution was not probed, and the F1 tests skip there.
- ~~A device run on the S25 (Termux) of `python -m pytest -q tests/test_sec1_port.py`.~~ Done 2026-11-30, above.
  Re-run on the S25 after the test fix (`1c7509f`, 2026-11-30): **13 passed, 1 skipped**, the skip naming the
  cap, as predicted. Still open: a way to show "without reading it" on the device without `RLIMIT_AS`.
- An independent human security review of this fix and of the verifier.
