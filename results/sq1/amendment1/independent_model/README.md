# Check SQ-1 with your own rule model

1. Read only `docs/SQ1_PREREG.md` (faults, arms, client rule), Amendment 1, and `trial_inputs.json`. Do not open
   `tools/sq1_sequence_fuzz.py`, `docs/SQ1_RESULTS.md` or `observed_n.json`.
2. For each arm (FILE, MEM, NOKEY, FRESH, SAB) and each trial, in file order, predict the number of effects.
3. Publish your predictions, or their sha256, before the next step.
4. Compare with `observed_n.json` (`{arm: [N, ...]}`) and report every mismatch.

One clarification found on dev seeds: in MEM, B1 kills the process only if the key is free. If the key is held, the attempt
is refused first. `same_id` true means every attempt reuses one record_id.

The registration contains the author's own rule model. For a stronger test, derive yours from `sovereign_veritas/` first.
