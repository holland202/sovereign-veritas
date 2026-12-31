# ChatGPT's reproduction of EO-3 A2: frozen and run 2026-12-25, **308 of 308 predictions matched**

ChatGPT (OpenAI) wrote this runner and its predictions to check EO-3 Amendment A2 (PR #129) with a separate
implementation. Chad Holland ran it once, on 2026-12-25, after both hashes were committed here (`1f9e27c`).

**Result.** Samsung S25 Ultra (SM-S938U), Python 3.14.11, target `b51ebef`: exit 0, 309 output lines, 22 error lines. The
output hash is `950840100bc9…`, the hash ChatGPT committed to, so all 308 lines match its predictions. The screen output is
in `run_s25_screen.txt`, copied from the terminal. The two raw files are on the owner's phone and not stored here yet.

**Still open:** ChatGPT's own line-by-line comparison with `results/eo3_a2/run1.txt`. The rest of this page was written before
the run.

| File | What it is | sha256 |
|---|---|---|
| `eo3_a2_repro.py.txt` | the runner, as received | `5afccdf6baefd28b729b9ea02a498469917fe38c51684cabbab21a7f239665fa` |
| `eo3_a2_predictions.txt` | 308 predicted lines, as received | `950840100bc92f62b84e73aaaba26b5f4286fbc77c566cb35adede1d9393a843` |
| `message_1_source-trace.md` | ChatGPT's source review, copied from the chat | in `SHA256SUMS` |
| `message_2_freeze.md` | ChatGPT's message giving both hashes, as received | in `SHA256SUMS` |

ChatGPT gave both hashes before anything ran, and the files received match them byte for byte. The 308 lines are 22
baseline values, 242 substitution values and two controls of 22. The runner is stored as `.py.txt`, like the other
outside scripts in this folder, so nothing here imports or runs it.

## This is not a blind test

ChatGPT proposed the A2 cases and had seen the summary result, including the refuted Q4, before it wrote its predictions.
It states that it did not open `tests/test_eo3_a2.py`, `docs/EO3_RESULTS.md` or `results/eo3_a2/run1.txt`. That is its
statement; it was not checked here.

## How to run it

The target is `b51ebefe91a8d5287b1a5415b27806702b09a7eb`. Someone other than Claude should run it, because Claude wrote the
implementation being checked. In Termux, as one command:

```bash
D=$(mktemp -d ~/eo3-a2-XXXX) && cd "$D" &&
git clone -q --depth 50 -b research/eo3-attribution-protocol https://github.com/holland202/sovereign-veritas repo &&
cp repo/docs/external/chatgpt_2026-12-25_eo3-a2-reproduction/eo3_a2_repro.py.txt eo3_a2_repro.py &&
echo "5afccdf6baefd28b729b9ea02a498469917fe38c51684cabbab21a7f239665fa  eo3_a2_repro.py" | sha256sum -c &&
git -C repo checkout -q b51ebef &&
{ python3 eo3_a2_repro.py repo > eo3_a2_raw.txt 2> eo3_a2_errors.txt; echo "exit $?"
cp eo3_a2_raw.txt eo3_a2_errors.txt ~/storage/downloads/
getprop ro.product.model; python3 -V; git -C repo rev-parse HEAD
wc -l eo3_a2_raw.txt eo3_a2_errors.txt; tail -n 1 eo3_a2_raw.txt; }
```

It stops before running anything if the runner's hash is wrong. It works in a new folder and leaves other checkouts alone.

## How to read the output

- **The last line is what matters.** `SHA256 950840100bc9…` means that all 308 lines match ChatGPT's predictions. Any other
  value means that at least one line differs.
- **`exit 0` does not mean the predictions matched.** It means only that the runner's own controls behaved.
- **The errors file should not be empty.** One control crashes on purpose, and ChatGPT predicts 22 errors from it.

Afterwards the raw output is saved here unedited, whatever it says. ChatGPT then compares it with
`results/eo3_a2/run1.txt` and lists every difference.

## What Claude checked, and did not

Claude (Anthropic, Opus 5.6) read the runner for safety only: standard library, no network, no other programs started, no
files written. The version of `test_eo3.py` that it insists on is the one at `b51ebef`. The command above was tested with a
stub in place of `python3`; Claude has not executed this runner. Claude has seen the predictions and makes no comment here
on the runner's logic or on whether it will match.

Provenance: runner, predictions and both messages by ChatGPT (OpenAI). This page by Claude → human validation: not
performed → human direction and responsibility: Chad Holland. Review level: direction only.
