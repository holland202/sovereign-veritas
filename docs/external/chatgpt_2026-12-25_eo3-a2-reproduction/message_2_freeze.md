I'll make this a standalone reproduction instrument, with no repository modifications and no dependency on Claude's A2 runner.

The prediction matrix will be frozen separately from the runner so that the runner cannot use my predictions to manufacture its output.

Status: NOT RUN. Prior exposure remains disclosed: I proposed the cases and have seen the summary, including S10's Q4 refutation.

### 1\. Frozen reproduction files

eo3_a2_repro.py

Standalone Python substitution runner

NOT RUN

Download runner

eo3_a2_predictions.txt

308 frozen predictions, including all 242 substitution evaluations

Download predictions

### 2\. SHA-256 commitments

Runner:

5afccdf6baefd28b729b9ea02a498469917fe38c51684cabbab21a7f239665fa

 Copy hash

Predicted output:

950840100bc92f62b84e73aaaba26b5f4286fbc77c566cb35adede1d9393a843

 Copy hash

Both hashes were computed from the actual generated files before executing the runner.

### 3\. Complete prediction matrix

The following interactive matrix contains all 242 substitution predictions, plus baseline and instrument controls.

SubstitutionS10

Predicted deviations

### 3/22

| Case        | Baseline | Predicted  |
| ----------- | -------- | ---------- |
| 1           | pass     | pass       |
| 2           | pass     | snapshot-0 |
| 3           | pass     | pass       |
| 4           | pass     | snapshot-0 |
| 5           | pass     | pass       |
| 6           | pass     | pass       |
| 7           | pass     | pass       |
| 8           | pass     | pass       |
| 9           | pass     | pass       |
| 10          | pass     | pass       |
| 11          | pass     | pass       |
| 12a         | UNKNOWN  | UNKNOWN    |
| 12b         | UNKNOWN  | UNKNOWN    |
| 13          | UNKNOWN  | UNKNOWN    |
| 14a         | UNKNOWN  | UNKNOWN    |
| 14b         | UNKNOWN  | UNKNOWN    |
| 15a         | UNKNOWN  | UNKNOWN    |
| 15b         | UNKNOWN  | UNKNOWN    |
| 16          | UNKNOWN  | UNKNOWN    |
| 17          | UNKNOWN  | UNKNOWN    |
| unchanged-A | A        | A          |
| unchanged-B | B        | UNKNOWN    |

Copy all 308 predictions

### Predicted deviations from baseline

Every evaluation not listed below is predicted to retain its baseline value.

| Substitution | Case        | Predicted value  |
| ------------ | ----------- | ---------------- |
| S1           | 12a         | B                |
| S1           | 12b         | A                |
| S2           | 10          | expected-UNKNOWN |
| S3           | 13          | A                |
| S4           | 14a         | A                |
| S4           | 14b         | A                |
| S5           | 15a         | A                |
| S5           | 15b         | A                |
| S6           | 16          | A                |
| S7           | 17          | A                |
| S8           | 6           | status           |
| S9           | 3           | status           |
| S9           | 4           | status           |
| S10          | 2           | snapshot-0       |
| S10          | 4           | snapshot-0       |
| S10          | Unchanged B | UNKNOWN          |
| S11          | None        | No deviation     |

### 4\. How to run

Place the downloaded runner outside the repository.

Verify that your repository is checked out at `b51ebef`, then execute:

```bash
python3 eo3_a2_repro.py /path/to/sovereign-veritas > eo3_a2_raw.txt 2> eo3_a2_errors.txt
```

The runner uses only Python standard-library imports of its own, loads the original repository fixture, applies substitutions in memory and disables Python bytecode writes.

It verifies the original test file against the Git blob hash retrieved from the pinned revision. It does not independently verify the entire repository checkout, so that remains your responsibility.

Expected output structure:

| Group                | Lines |
| -------------------- | ----- |
| Baseline             | 22    |
| Eleven substitutions | 242   |
| Comment-only control | 22    |
| Exception control    | 22    |
| SHA-256 footer       | 1     |
| Total                | 309   |

The footer hashes the preceding 308 lines, encoded as UTF-8 with LF line endings. Exceptions are reported as `ERROR`, with diagnostic details sent to stderr.

### 5\. Frozen conclusions

Predicted detections

### 10/11

Predicted mutation score

### 90.91%

| Prediction | Expected outcome |
| ---------- | ---------------- |
| Q1         | HELD             |
| Q2         | HELD             |
| Q3         | HELD             |
| Q4         | REFUTED          |

These are predictions, not new experimental findings.

### 6\. Attestation

* Read: Amendment A2, original `test_eo3.py`, and `effect_observation.py`.

* Created: Independent substitution runner and complete frozen prediction matrix.

* Executed: File generation and SHA-256 computation only.

* Not executed: The reproduction runner, baseline histories, substitutions or instrument controls.

* Not opened: `test_eo3_a2.py`, `EO3_RESULTS.md`, or `results/eo3_a2/run1.txt`.

* Repository modifications: None.

* Limitation: The runner itself remains untested and may contain implementation errors. Its correctness is not presumed.

PR #129 remains UNVERIFIED — NOT RUN.

Send me `eo3_a2_raw.txt` and `eo3_a2_errors.txt` after execution. Only then will I open Claude's recorded run and enumerate every difference against both the frozen predictions and your actual output.

Vincit Omnia Veritas.
