# Record and review — PR #127 (Rattle vs EO-2), 2026-12-20

**Status:** Record of one session plus a reproduction and review of PR #127.
PR #127 is **not merged**. This file changes no code and no test.

## What happened on 2026-12-20

Chad Holland asked two AI systems to compare Anthropic's Rattle
(`github.com/anthropics/rattle` at `3237c1496`, "Initial release", 2026-12-17)
with his own work. Rattle's README says: "Research preview. Not maintained and
not accepting contributions." Neither AI opened a pull request against Rattle.

| Work | By | Where | State |
|---|---|---|---|
| Rattle vs EO-2 comparison: protocol, test, results | ChatGPT (OpenAI) | [PR #127](https://github.com/holland202/sovereign-veritas/pull/127), head `1ade571` | Open, unmerged |
| vacuity_lint run over Rattle's Python files: 4 findings, 0 true positives | Claude (Anthropic) | vacuity_lint.py branch [`obs001/rattle-caller-gated-scorers`](https://github.com/holland202/vacuity_lint.py/compare/main...obs001/rattle-caller-gated-scorers), file `observations/OBS001_rattle/README.md` | Branch pushed. No PR opened, because GitHub sign-in failed in Claude's session |
| Reproduction and review of PR #127 | Claude (Anthropic) | This file | This branch |

## Reproduction of PR #127 — CONTRIBUTOR REPORTED → reproduced

The command block from `docs/RATTLE_EO2_COMPARISON.md` was run **unchanged** on
PR head `1ade571`. Interpreter: Python 3.13.18, Linux (Claude's sandbox). The PR
reports Python 3.12.16, so this is a second interpreter. It is not a second,
independent design: the test is unchanged.

Output, verbatim (the unittest header lines are trimmed):

```
Ran 5 tests in 0.004s

OK
Always OK: ['test_already_open', 'test_mismatched_observation', 'test_no_movement', 'test_other_change']
test_missing_observation_is_never_ok PASS
test_binding_mismatch_whatever_the_states PASS
test_not_allowed_means_no_change PASS
test_allow_not_succeeded PASS
test_allow_succeeded_rules PASS
test_digest_is_canonical PASS
exit=0
```

So all three of the PR's numbers reproduce: 5/5 new tests pass, the always-OK
swap fails exactly the 4 named tests, and 6/6 existing EO-2 tests pass.

Not checked here: GitHub Actions on PR #127 (no API access in this session),
the full test suite, and anything on the S25.

## Review findings

1. **The preregistration is real in git order, but weak.** The protocol commit
   `af62697` (15:45:00) comes 35 seconds before the test commit `250b2d4`
   (15:45:35). The doc says this itself: the predictions are "deductions from
   code, not blind forecasts." Read the PR's "criteria committed before
   implementation" in that light. It is ordering, not blindness.
2. **The command-file write does not reach the checker.** The test writes the
   same bytes `A open V1` for both actors and reads them back. The actor never
   enters what EO-2 sees. That is the point of the paired-history case, but
   the file write itself proves only read-back within the test process, which
   the doc also states. It adds no evidence about the actor.
3. **The main finding holds and is narrow.** Two different simulated writers
   give EO-2 identical inputs, and both are verdict OK. A deterministic checker
   over these inputs cannot tell the writers apart. This is a limit on
   attribution, shown by construction. It says nothing about how often this
   happens and nothing about Rattle. Telling the writers apart would need a new
   input, such as a trusted per-writer commit event. That belongs to EO-3,
   which stays a separate, unregistered experiment.
4. **No defect found that blocks merge.** Merging is Chad's call (see
   `.claude/RESEARCH_PROFILE.md`, Approval).

## How the two Rattle comparisons relate

- PR #127 asks what a correct output does not establish: who caused an
  observed effect.
- The vacuity_lint observation (OBS-001) found that Rattle's harness gates
  Python scorers from a shell script and plants 9 faults, which it must reject.
  That is the same sabotage-control idea as PR #127's always-OK swap. 4/4
  vacuity_lint findings on Rattle were false positives, a gap in the scanner
  that is not a defect in Rattle.

No claim that Rattle failed anything follows from either piece. Rattle was not
built or run.

## Open doors (unrun)

- EO-3: add an input that distinguishes writers, then re-run the paired
  histories. Not registered.
- Run PR #127's test on the S25 under Termux.
- OBS-001 P-OBS001-1 (in vacuity_lint.py): how common caller-gated scorers are
  in repos that use shell harnesses. Not run.

## Provenance

ChatGPT (OpenAI) wrote PR #127. Claude (Anthropic, Claude Opus 5.5) ran
the reproduction above, wrote the review and this record, and wrote the
vacuity_lint observation, all at Chad Holland's direction on 2026-12-20.
Chad has not yet reviewed this file line by line. He is responsible for the
final artifact once he merges it. Neither AI's work here has been reviewed by a
person outside the project, and no validation or endorsement by Anthropic or
OpenAI is claimed.
