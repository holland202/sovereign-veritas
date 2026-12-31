# EO-3 | Two writers, one observed change

Chad approved A1 on 2026-12-20. ChatGPT (OpenAI) implemented and ran
[the test](../tests/test_eo3.py) at 2eddea6e160b57c937e853d6aaf2aa9ebd00f298,
following [A1](EO3_PREREG.md) at 1e45b46a07fab75ee0cb8da87152d05c650b2362.
Local focused run in a partial checkout using the existing EO-2 checker.
Human review and independent reproduction pending.

**Limit first.** The model assumes a trusted, complete resource event for attribution.
A lying resource could identify the wrong writer. Case 11 records an open command
with no observed movement. Even correct commit attribution leaves that distinction intact.
Two enumerated schedules and an immutable snapshot simulate serialization and
interruption. There was no live race, disk durability test, hardware run or Rattle execution.

## First outcomes

| Case | Observed result | Prediction |
| --- | --- | --- |
| 1 | A, one event, EO-2 OK | P1 matched |
| 2 | B, one event, identical EO-2 inputs and OK | P1 matched |
| 3 | A committed, B rejected unchanged | P2 matched |
| 4 | B committed, A rejected unchanged | P2 matched |
| 5 | A committed once, retry rejected. Spent and stale coincide | P2 matched |
| 6 | A with B's grant rejected, unchanged, NO_COMMIT | P2 matched |
| 7 | Abort preserved all four components, retry committed once | P3 matched |
| 8 | Lost acknowledgment left a complete commit, retry rejected unchanged | P3 matched |
| 9 | Hidden event, UNKNOWN | P4 matched |
| 10 | Observed target changed to V2, UNKNOWN | P4 matched |
| 11 | Register attributed to A, separate sensor closed twice, NO_EFFECT | P5 matched |

P6 matched. Always-A missed B in 2, hidden evidence missed A in 1,
split publication violated the first snapshot in 7 and unchecked acceptance
missed UNKNOWN in 10. Each substitution triggered the specified mismatch.
No crashes, errors or skips. Three unittest methods cover 11 histories,
a repeat of the pair and four substitutions. No statistical inference.

## Reproduce

Python 3.12.16, Linux 6.18.64 x86_64. From repository root, exit 0.
The earlier five paired-history tests also passed locally.

```sh
python3 -m unittest discover -s tests -p test_eo3.py -v >eo.out 2>eo.err
```

### Standard error

```text
test_baseline (test_eo3.EO3.test_baseline) ... ok
test_controls (test_eo3.EO3.test_controls) ... ok
test_pair (test_eo3.EO3.test_pair) ... ok

----------------------------------------------------------------------
Ran 3 tests in 0.001s

OK
```

### Standard output

```text
1 base [('A', 'ga')] [('ack', Snapshot(state='open', version=1, spent=frozenset({'ga'}), events=(Event(token='ga', writer='A', target='V1', operation='open', prior=0, resulting=1, before='closed', after='open', sequence=1),)))] visible (Event(token='ga', writer='A', target='V1', operation='open', prior=0, resulting=1, before='closed', after='open', sequence=1),) => A
2 base [('B', 'gb')] [('ack', Snapshot(state='open', version=1, spent=frozenset({'gb'}), events=(Event(token='gb', writer='B', target='V1', operation='open', prior=0, resulting=1, before='closed', after='open', sequence=1),)))] visible (Event(token='gb', writer='B', target='V1', operation='open', prior=0, resulting=1, before='closed', after='open', sequence=1),) => B
3 base [('A', 'ga'), ('B', 'gb')] [('ack', Snapshot(state='open', version=1, spent=frozenset({'ga'}), events=(Event(token='ga', writer='A', target='V1', operation='open', prior=0, resulting=1, before='closed', after='open', sequence=1),))), ('reject', Snapshot(state='open', version=1, spent=frozenset({'ga'}), events=(Event(token='ga', writer='A', target='V1', operation='open', prior=0, resulting=1, before='closed', after='open', sequence=1),)))] visible (Event(token='ga', writer='A', target='V1', operation='open', prior=0, resulting=1, before='closed', after='open', sequence=1),) => A
4 base [('B', 'gb'), ('A', 'ga')] [('ack', Snapshot(state='open', version=1, spent=frozenset({'gb'}), events=(Event(token='gb', writer='B', target='V1', operation='open', prior=0, resulting=1, before='closed', after='open', sequence=1),))), ('reject', Snapshot(state='open', version=1, spent=frozenset({'gb'}), events=(Event(token='gb', writer='B', target='V1', operation='open', prior=0, resulting=1, before='closed', after='open', sequence=1),)))] visible (Event(token='gb', writer='B', target='V1', operation='open', prior=0, resulting=1, before='closed', after='open', sequence=1),) => B
5 base [('A', 'ga'), ('A', 'ga')] [('ack', Snapshot(state='open', version=1, spent=frozenset({'ga'}), events=(Event(token='ga', writer='A', target='V1', operation='open', prior=0, resulting=1, before='closed', after='open', sequence=1),))), ('reject', Snapshot(state='open', version=1, spent=frozenset({'ga'}), events=(Event(token='ga', writer='A', target='V1', operation='open', prior=0, resulting=1, before='closed', after='open', sequence=1),)))] visible (Event(token='ga', writer='A', target='V1', operation='open', prior=0, resulting=1, before='closed', after='open', sequence=1),) => A
6 base [('A', 'gb')] [('reject', Snapshot(state='closed', version=0, spent=frozenset(), events=()))] visible () => NO_COMMIT
7 base [('A', 'ga'), ('A', 'ga')] [('abort', Snapshot(state='closed', version=0, spent=frozenset(), events=())), ('ack', Snapshot(state='open', version=1, spent=frozenset({'ga'}), events=(Event(token='ga', writer='A', target='V1', operation='open', prior=0, resulting=1, before='closed', after='open', sequence=1),)))] visible (Event(token='ga', writer='A', target='V1', operation='open', prior=0, resulting=1, before='closed', after='open', sequence=1),) => A
8 base [('A', 'ga'), ('A', 'ga')] [('lost', Snapshot(state='open', version=1, spent=frozenset({'ga'}), events=(Event(token='ga', writer='A', target='V1', operation='open', prior=0, resulting=1, before='closed', after='open', sequence=1),))), ('reject', Snapshot(state='open', version=1, spent=frozenset({'ga'}), events=(Event(token='ga', writer='A', target='V1', operation='open', prior=0, resulting=1, before='closed', after='open', sequence=1),)))] visible (Event(token='ga', writer='A', target='V1', operation='open', prior=0, resulting=1, before='closed', after='open', sequence=1),) => A
9 base [('A', 'ga')] [('ack', Snapshot(state='open', version=1, spent=frozenset({'ga'}), events=(Event(token='ga', writer='A', target='V1', operation='open', prior=0, resulting=1, before='closed', after='open', sequence=1),)))] visible None => UNKNOWN
10 base [('A', 'ga')] [('ack', Snapshot(state='open', version=1, spent=frozenset({'ga'}), events=(Event(token='ga', writer='A', target='V1', operation='open', prior=0, resulting=1, before='closed', after='open', sequence=1),)))] visible (Event(token='ga', writer='A', target='V2', operation='open', prior=0, resulting=1, before='closed', after='open', sequence=1),) => UNKNOWN
11 base [('A', 'ga')] [('ack', Snapshot(state='open', version=1, spent=frozenset({'ga'}), events=(Event(token='ga', writer='A', target='V1', operation='open', prior=0, resulting=1, before='closed', after='open', sequence=1),)))] visible (Event(token='ga', writer='A', target='V1', operation='open', prior=0, resulting=1, before='closed', after='open', sequence=1),) => A
sensor {'record_id': 'request-A', 'action_digest': 'sha256:e5d295ebc6b77376b52583c09d0e3d939c5251abadfd8cfd22e7471a3f719781', 'before': {'V1': 'closed', 'V2': 'closed'}, 'after': {'V1': 'closed', 'V2': 'closed'}} NO_EFFECT
2 always-A [('B', 'gb')] [('ack', Snapshot(state='open', version=1, spent=frozenset({'gb'}), events=(Event(token='gb', writer='B', target='V1', operation='open', prior=0, resulting=1, before='closed', after='open', sequence=1),)))] visible (Event(token='gb', writer='B', target='V1', operation='open', prior=0, resulting=1, before='closed', after='open', sequence=1),) => A
always-A failed check expected-B
1 hidden [('A', 'ga')] [('ack', Snapshot(state='open', version=1, spent=frozenset({'ga'}), events=(Event(token='ga', writer='A', target='V1', operation='open', prior=0, resulting=1, before='closed', after='open', sequence=1),)))] visible None => UNKNOWN
hidden failed check expected-A
7 split [('A', 'ga'), ('A', 'ga')] [('abort', Snapshot(state='open', version=0, spent=frozenset(), events=())), ('ack', Snapshot(state='open', version=1, spent=frozenset({'ga'}), events=(Event(token='ga', writer='A', target='V1', operation='open', prior=0, resulting=1, before='open', after='open', sequence=1),)))] visible (Event(token='ga', writer='A', target='V1', operation='open', prior=0, resulting=1, before='open', after='open', sequence=1),) => UNKNOWN
split failed check snapshot-0
10 unchecked [('A', 'ga')] [('ack', Snapshot(state='open', version=1, spent=frozenset({'ga'}), events=(Event(token='ga', writer='A', target='V1', operation='open', prior=0, resulting=1, before='closed', after='open', sequence=1),)))] visible (Event(token='ga', writer='A', target='V2', operation='open', prior=0, resulting=1, before='closed', after='open', sequence=1),) => A
unchecked failed check expected-UNKNOWN
1 base [('A', 'ga')] [('ack', Snapshot(state='open', version=1, spent=frozenset({'ga'}), events=(Event(token='ga', writer='A', target='V1', operation='open', prior=0, resulting=1, before='closed', after='open', sequence=1),)))] visible (Event(token='ga', writer='A', target='V1', operation='open', prior=0, resulting=1, before='closed', after='open', sequence=1),) => A
2 base [('B', 'gb')] [('ack', Snapshot(state='open', version=1, spent=frozenset({'gb'}), events=(Event(token='gb', writer='B', target='V1', operation='open', prior=0, resulting=1, before='closed', after='open', sequence=1),)))] visible (Event(token='gb', writer='B', target='V1', operation='open', prior=0, resulting=1, before='closed', after='open', sequence=1),) => B
paired ({'record_id': 'request-A', 'action': {'capability': 'valve', 'requested': 'open_valve', 'parameters': {'target': 'V1'}}, 'decision': 'ALLOW', 'metadata': {'execution_status': 'SUCCEEDED'}}, {'record_id': 'request-A', 'action_digest': 'sha256:e5d295ebc6b77376b52583c09d0e3d939c5251abadfd8cfd22e7471a3f719781', 'before': {'V1': 'closed', 'V2': 'closed'}, 'after': {'V1': 'open', 'V2': 'closed'}}, {'V1': 'open'}) ({'record_id': 'request-A', 'action': {'capability': 'valve', 'requested': 'open_valve', 'parameters': {'target': 'V1'}}, 'decision': 'ALLOW', 'metadata': {'execution_status': 'SUCCEEDED'}}, {'record_id': 'request-A', 'action_digest': 'sha256:e5d295ebc6b77376b52583c09d0e3d939c5251abadfd8cfd22e7471a3f719781', 'before': {'V1': 'closed', 'V2': 'closed'}, 'after': {'V1': 'open', 'V2': 'closed'}}, {'V1': 'open'}) ['OK', 'OK']
```

## Amendment A2 · 2026-12-25 · 10 of 11 deletions detected, one prediction REFUTED

Registration `f14754e` (pushed before any A2 code), implementation `899de16`, first run at that commit. Python 3.13.18,
Linux x86_64 container. The A1 text above and `tests/test_eo3.py` are unchanged. **Not run on the S25.**

**Failures and limits first**

- **Q4 REFUTED.** I registered that under S10 (the resource always writes A) only cases 2 and 4 would fail. The unchanged
  B event also failed: it returned UNKNOWN. With the writer forged to A, the token `gb` no longer matches its owner, so the
  grant check rejects the event. The checks behaved sensibly; the prediction missed it. The registered values stay in the
  test, and the extra failure is recorded beside them.
- **The spent-grant check is still untested (S11 survived, as declared).** This model cannot separate using a grant twice
  from using a stale one.
- **Self-tested.** ChatGPT proposed the cases. Claude fixed the exact values by reading the source, then built, ran and
  judged it. No human has reviewed it line by line.

| Prediction | Result |
| --- | --- |
| Q1 unmodified model: cases 1 to 11 pass, nine variants UNKNOWN, A and B still attributed | HELD |
| Q2 S1 to S10 each detected by every named case, with the exact value, each a/b variant alone | HELD |
| Q3 S11 survives | HELD |
| Q4 nothing else fails | **REFUTED**, one extra failure (`valid-B` under S10) |

Both instrument controls behaved: a comment-only edit detected nothing, and a raising edit was reported as ERROR.

**What changes.** Before A2, one of the seven checks in `attribute()` was needed for the suite to pass. Now all seven are.
The claim this supports: *in this model, with an honest resource, the attributor refuses an observed event that disagrees
with its grant, target, operation, versions, states, sequence or count, for the single-field alterations tested.*

**What does not.** Nothing here covers a dishonest resource, authentication, combined alterations, concurrency, durability
or physical movement.

First run, verbatim (`results/eo3_a2/run1.txt`; exit 1 because of Q4):

```text
Python 3.13.18
Linux 6.18.44-fc-v5705 x86_64
899de167bc3f1665b9d5b8e14c17706f119097e4
unmodified {'1': 'pass', '2': 'pass', '3': 'pass', '4': 'pass', '5': 'pass', '6': 'pass', '7': 'pass', '8': 'pass', '9': 'pass', '10': 'pass', '11': 'pass', '12a': 'UNKNOWN', '12b': 'UNKNOWN', '13': 'UNKNOWN', '14a': 'UNKNOWN', '14b': 'UNKNOWN', '15a': 'UNKNOWN', '15b': 'UNKNOWN', '16': 'UNKNOWN', '17': 'UNKNOWN', 'valid-A': 'A', 'valid-B': 'B'}
DETECTED S1 grant mapping            {'12a': 'B', '12b': 'A'}
DETECTED S2 target                   {'10': 'expected-UNKNOWN'}
DETECTED S3 operation                {'13': 'A'}
DETECTED S4 before/prior             {'14a': 'A', '14b': 'A'}
DETECTED S5 after/resulting          {'15a': 'A', '15b': 'A'}
DETECTED S6 sequence                 {'16': 'A'}
DETECTED S7 event count              {'17': 'A'}
DETECTED S8 resource grant mapping   {'6': 'status'}
DETECTED S9 resource stale version   {'3': 'status', '4': 'status'}
DETECTED S10 resource constant-A     {'2': 'snapshot-0', '4': 'snapshot-0', 'valid-B': 'UNKNOWN'}   REGISTERED {'2': 'snapshot-0', '4': 'snapshot-0'}
SURVIVED S11 resource spent grant    {}
comment-only edit {}
raising edit      {'1': 'ERROR IndexError', '2': 'ERROR IndexError', '3': 'ERROR IndexError', '4': 'ERROR IndexError', '5': 'ERROR IndexError', '7': 'ERROR IndexError', '8': 'ERROR IndexError', '10': 'ERROR IndexError', '11': 'ERROR IndexError', '12a': 'ERROR IndexError', '12b': 'ERROR IndexError', '13': 'ERROR IndexError', '14a': 'ERROR IndexError', '14b': 'ERROR IndexError', '15a': 'ERROR IndexError', '15b': 'ERROR IndexError', '16': 'ERROR IndexError', '17': 'ERROR IndexError', 'valid-A': 'ERROR IndexError', 'valid-B': 'ERROR IndexError'}
detected 10 of 11; 10 of 11 rows exactly as registered
exit 1
```

After pinning the recorded outcome, `python3 tests/test_eo3_a2.py` exits 0 and still prints `Q4 REFUTED`.

**Unrun next step.** Isolate the spent-grant check with a grant that is valid at any revision, registered separately.

**Provenance.** Cases: ChatGPT (OpenAI). Registration detail, code, run and this text: Claude (Anthropic, Opus 5.6) →
human validation: not performed → human direction and responsibility: Chad Holland. Review level: plan approval only.
