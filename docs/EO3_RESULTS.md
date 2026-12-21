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
