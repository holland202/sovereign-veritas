# SEC-1 port: relative ssh-keygen, unbounded package size, and FIFO hang in v0.2. Registered before the fix

**State:** REGISTERED. The fix is NOT written at the commit that adds this file.
**Found by:** a defensive review (2026-11-29), run by Claude (Anthropic) at Chad Holland's direction under his Cyber
Verification Program access, on the v0.3 development line. That review probed this repository at `7c9dcf9` and found
the first two defects present here. The third, F3, was found by ChatGPT (OpenAI) reviewing the first fix: a named pipe
with no writer still hangs the verifier. All three were fixed on the v0.3 line. This file ports the fixes to the public
v0.2 line, which the 2026-11-29 public write-up already described.
**Authors:** Claude (Anthropic, Opus 5.5), at Chad Holland's direction (2026-11-30). Human review level: direction
only. Self-tested (M10).

## Defects (read from the source at `7c9dcf9`)

- **F1. ssh-keygen resolved through PATH, relative results accepted.** `tools/verify_package.py`
  (`check_signature`) and `tools/sign_package.py` (`run`) call `shutil.which("ssh-keygen")` and run whatever it
  returns. With an empty PATH entry (`PATH=:/usr/bin`, a stray `:`) or a relative one, `which` returns
  `./ssh-keygen`. Run from inside a downloaded package directory, a planted `./ssh-keygen` that exits 0 makes a junk
  signature verify as `SIGNED`, and `sign_package.py` hands the planted binary the private key path.
- **F2. No size bound.** `verify_package.py` (`main`) and `tools/consumer.py` read the whole package with
  `fh.read()` before parsing. A 64 MiB package tied the verifier up for seconds (4.56 s, 275 MiB RSS, measured on the
  v0.3 line).
- **F3. Non-regular files.** A FIFO with no writer blocks `open()` forever, before any size check.

## Change

1. `tools/verify_package.py`: `resolve_ssh_keygen()` returns ssh-keygen only as an absolute path, otherwise
   `SignatureUnavailable` (COULD NOT LOOK, exit 2). `read_package_bytes(path)` opens non-blocking, checks the open
   descriptor with `fstat`, refuses anything that is not a regular file, refuses `st_size > MAX_PACKAGE_BYTES`
   (16 MiB) before reading, then reads with a bound. `main` and `check_signature` use them.
2. `tools/sign_package.py`: refuses a relative ssh-keygen with COULD NOT RUN (exit 2), before passing it any argument.
3. `tools/consumer.py`: reads the package through `read_package_bytes`.
4. Regression tests, `tests/test_sec1_port.py`, run by the existing `python -m pytest -q` job.

No Gate rule, contract text, vector or package format changes.

## Predictions

- **R1 (before fix).** On this branch before the fix, the new tests for F1 (planted binary, empty and relative PATH
  entries, sign_package), F2 (oversize verifier and consumer) and F3 (FIFO, character device, sparse file) fail.
  The FIFO tests fail by timeout.
- **R2.** After the fix, every new test passes.
- **R3 (controls, pass before and after).** With an absolute PATH, a junk signature is still checked by the real
  ssh-keygen and rejected (exit 1, `authenticity=NOT_PROVEN`). The genuine package
  `results/sv_fix_001/run1/packages/B0.json` still verifies `CONSISTENT`, directly and through a symlink. A package
  of exactly `MAX_PACKAGE_BYTES` is still read.
- **R4.** The full test suite passes.
- **R5.** Reverting the code change makes the new tests fail again.

Not covered (door): Windows. A planted binary is a `/bin/sh` script, and Windows resolves executables differently
(PATHEXT, and the current directory may be searched with no empty PATH entry). Those tests skip on Windows. Windows
resolution has not been probed. The `fstat` check closes the race between check and open, but a regular file that
grows after `fstat` is caught only by the bounded read.
