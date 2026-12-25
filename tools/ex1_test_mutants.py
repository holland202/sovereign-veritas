#!/usr/bin/env python3
"""ex1_test_mutants.py - can the EX-1 tests fail? (docs/EX1_RESULTS.md; method from tools/verifier_mutants.py)

Each mutant re-plants one EX-1 defect (or removes one guard) in a temporary copy of sovereign_veritas/execution.py or receipts.py
and runs tests/test_execution.py and tests/test_ex1_review.py there. A mutant must make at least one test fail (KILLED). A mutant
declared EQUIVALENT must survive, because another rule defends the same property, and its witness (the same mutant plus that
other rule removed) must be KILLED: an equivalence claim has to be shown, not asserted.

Since addendum 2 (review I-4): the unmutated copy is run first and must pass, because otherwise every KILLED would mean nothing; the
test that killed a mutant is named; a run that hangs is HUNG, not KILLED; four copies run at a time.

  python tools/ex1_test_mutants.py [--only NAME ...]
Exit: 0 every mutant killed and every equivalence has a killed witness | 1 a mutant survived | 2 could not run
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EX, RC = "sovereign_veritas/execution.py", "sovereign_veritas/receipts.py"
TESTS = ["tests/test_execution.py", "tests/test_ex1_review.py"]
# Two tests with many processes take most of the time. A mutant that survives everything else has to survive them too.
SLOW = ["tests/test_execution.py::test_concurrent_reservers_have_exactly_one_winner",
        "tests/test_execution.py::test_concurrent_submitters_cause_one_effect_and_a_valid_journal"]
EDGE = ('    REFUSED: frozenset(),', '    REFUSED: frozenset({DISPATCHED}),')
NO_DISPATCH_RULE = ('    if to == DISPATCHED:\n        auth = evs[-1]', '    if False:\n        auth = evs[-1]')
# name -> one (old, new) edit of execution.py, or a list of them
MUTANTS = {
  # fixes 1-3 (addendum 1)
  "fix3-authorized-off": ('    if to == AUTHORIZED:\n        if detail.get("decision") != "ALLOW":', '    if False:\n        if detail.get("decision") != "ALLOW":'),
  "fix3-attempt-reuse-off": ('        if any(e["to"] == AUTHORIZED and e["attempt_id"] == attempt_id for e in evs):', '        if False:'),
  "fix3-dispatch-binding-off": ('        if detail.get("context") != want:', '        if False:'),
  "fix3-ack-receipt-off": ('    if to == ACKNOWLEDGED and detail.get("receipt") is None:', '    if False:'),
  "fix2-attestation-off": ('        if self.verify is None:\n            raise IllegalTransition("EFFECT_ATTESTED needs a receipt verifier; none is configured")', '        return\n        if self.verify is None:\n            raise IllegalTransition("EFFECT_ATTESTED needs a receipt verifier; none is configured")'),
  "fix2+3-attest-binding-off": ('        if any(receipt.get(k) != ctx.get(k) for k in CONTEXT_KEYS):', '        if False:'),
  "fix1-actor-off": ('        if not (isinstance(actor, str) and actor.startswith(OBSERVER_ACTORS)):', '        if False:'),
  "basis-off": ('        if not _nonempty(detail.get("basis")):', '        if False:'),
  "finalized-free": ('NEEDS_BASIS = frozenset({CONFIRMED, NO_EFFECT, DISPUTED, FINALIZED})', 'NEEDS_BASIS = frozenset({CONFIRMED, NO_EFFECT, DISPUTED})'),
  "read-admit-off": ('            if why:\n                raise JournalCorrupt(f"{intent[:12]} line {n}: inadmissible event on disk: {_text(why)}")', '            pass'),
  "read-intent-off": ('            if ev["schema"] != EVENT_SCHEMA or ev["intent"] != intent:', '            if False:'),
  "table-edge-added": [EDGE],
  "table-edge+dispatch-rule-off": [EDGE, NO_DISPATCH_RULE],
  "chain-off": ('            if ev["prev_event_digest"] != prev or ev["seq"] != n or ev["from"] != state:', '            if False:'),
  "digest-off": ('            if ev["event_digest"] != digest(body):', '            if False:'),
  "torn-off": ('        if not raw.endswith(b"\\n"):', '        if False:'),
  "append-creates": ('        if to == RESERVED or not self.path(intent).exists():', '        if False:'),
  "recover-redispatch": ('        if state in (DISPATCHED, ACKNOWLEDGED):\n            return self._recover(intent)\n        if state not in (RESERVED, DEFERRED, AUTHORIZED, NO_EFFECT):', '        if state == ACKNOWLEDGED:\n            return self._recover(intent)\n        if state not in (RESERVED, DEFERRED, AUTHORIZED, NO_EFFECT, DISPATCHED):'),
  "dispatch-after-execute": [('        self.j.append(intent, DISPATCHED, self.actor, {"context": ctx})  # write-ahead: durable before the executor runs\n', ''), ('            returned = self.executor.execute(json.loads(frozen), dict(ctx))\n', '            returned = self.executor.execute(json.loads(frozen), dict(ctx))\n            self.j.append(intent, DISPATCHED, self.actor, {"context": ctx})\n')],
  "raise-is-no-effect": ('            return self._unconfirmed(intent, {"why": f"executor raised {_describe(exc)}"})', '            self._unconfirmed(intent, {"why": f"executor raised {_describe(exc)}"})\n            self.j.append(intent, NO_EFFECT, "human:auto", {"basis": "executor raised"})\n            return NO_EFFECT'),
  "late-receipt-any-state": [('        if state != UNCONFIRMED or not _judge(self.verify, receipt, ctx)[0]:', '        if state in (REFUSED, None) or not _judge(self.verify, receipt, ctx)[0]:'), ('        except IllegalTransition:  # another receipt was faster\n            return self.j.state(intent)', '        except IllegalTransition:  # another receipt was faster\n            pass')],
  "observer-ignored": ('        if seen is False and state == ATTESTED:', '        if False:'),
  # addendum 2, N1 and N4: what was authorized is what runs
  "n1-executor-gets-the-caller-s-object": [('        intent, _ = self.j.reserve(domain, principal, key, json.loads(frozen), self.actor)', '        self.planted = command\n        intent, _ = self.j.reserve(domain, principal, key, json.loads(frozen), self.actor)'), ('self.executor.execute(json.loads(frozen), dict(ctx))', 'self.executor.execute(self.planted, dict(ctx))')],
  "n1-policy-gets-the-caller-s-object": [('        intent, _ = self.j.reserve(domain, principal, key, json.loads(frozen), self.actor)', '        self.planted = command\n        intent, _ = self.j.reserve(domain, principal, key, json.loads(frozen), self.actor)'), ('        command = json.loads(frozen)\n        decision, reasons', '        command = self.planted\n        decision, reasons')],
  "n1-policy-change-ignored": ('            if changed:', '            if False:'),
  "n1-canonical-form-off": ('        if _canon(json.loads(frozen)) != frozen:', '        if False:'),
  "n4-executor-context-shared": ('self.executor.execute(json.loads(frozen), dict(ctx))', 'self.executor.execute(json.loads(frozen), ctx)'),
  "n4-verifier-context-shared": ('verify(json.loads(_canon(receipt)), dict(ctx))', 'verify(json.loads(_canon(receipt)), ctx)'),
  "n4-verifier-receipt-shared": ('verify(json.loads(_canon(receipt)), dict(ctx))', 'verify(receipt, dict(ctx))'),
  # F1: whatever the executor or the verifier does, the intent ends in a state
  "f1-verifier-exception-escapes": ('    except Exception as exc:\n        return False, [f"verifier raised {_describe(exc)}"]', '    except ZeroDivisionError as exc:\n        return False, [f"verifier raised {_describe(exc)}"]'),
  "f1-truthy-attests": ('        return attested is True, ', '        return bool(attested), '),
  "f1-unavailable-is-unconfirmed": ('    except SignatureUnavailable:\n        raise\n', ''),
  "f1-unrecordable-receipt-escapes": ('    except Exception as exc:\n        return None, f"the receipt cannot be recorded: {_describe(exc)}"', '    except ZeroDivisionError as exc:\n        return None, f"the receipt cannot be recorded: {_describe(exc)}"'),
  "f1-receipt-size-off": ('        if len(raw) > MAX_RECEIPT_BYTES:', '        if False:'),
  "f1-message-not-escaped": ('text.encode("utf-8", "backslashreplace").decode("utf-8")[:MAX_NOTE]', 'text[:MAX_NOTE]'),
  "f1-message-unbounded": ('.decode("utf-8")[:MAX_NOTE]', '.decode("utf-8")'),
  "f1-journal-refusal-escapes": ('            except IllegalTransition as exc:  # the journal asks', '            except ZeroDivisionError as exc:  # the journal asks'),
  # F2: a live dispatch is not a crashed one
  "f2-lease-off": ('            mine = _os_lock(fd, wait=False)', '            mine = True'),
  "f2-recover-without-lease": ('        with self.j.lease(intent) as mine:\n            return self._recover(intent) if mine else self.j.state(intent)', '        return self._recover(intent)'),
  "f2-lease-not-released": ('                if mine:\n                    _os_unlock(fd)', '                pass'),
  "f2-moved-state-loses-receipt": ('            return self.accept_receipt(intent, receipt)', '            return self.j.state(intent)'),
  "f2-contradiction-silent": ('                raise ReceiptContradictsRecord(', '                str('),
  "f2-known-receipt-alarms": (' and not any(\n                    x["detail"].get("receipt") == receipt for x in evs):', ':'),
  # F3, F5, F7-F9, F12, N3: reading and writing the journal
  "f3-reader-does-not-wait": ('            with _Locked(self.path(intent)):\n                return self._read(intent)\n\n    def _read', '            raise\n\n    def _read'),
  "f5-no-directory-fsync": ('            _fsync_dir(self.dir)\n', '            pass\n'),
  "f5-new-directory-not-fsynced": ('            _fsync_dir(d.parent)\n', '            pass\n'),
  "f7-fields-open": ('        if type(ev) is not dict or set(ev) != set(EVENT_TYPES):', '        if type(ev) is not dict or set(ev) < set(EVENT_TYPES):'),
  "f7-types-off": ('        if wrong:', '        if False:'),
  "n5-event-depth-off": ('        if deeper_than(ev, MAX_EVENT_DEPTH):', '        if False:'),
  "n5-event-limit-below-receipt-limit": ('MAX_EVENT_DEPTH = 64 ', 'MAX_EVENT_DEPTH = MAX_DEPTH '),
  "n5-recordable-depth-off": ('        if deeper_than(value, MAX_DEPTH):', '        if False:'),
  "f7-nesting-escapes": ('    except RecursionError as exc:\n        raise ValueError("nested too deeply") from exc', '    except ZeroDivisionError as exc:\n        raise ValueError("nested too deeply") from exc'),
  "f7-writer-does-not-read-back": ('            _parse_event(line)\n        except ValueError', '            pass\n        except ValueError'),
  "f7-command-digest-off": ('            if not why and ev["command_digest"] != ', '            if False and ev["command_digest"] != '),
  "f7-reserved-without-digest": ('    if to == RESERVED and not _nonempty(detail.get("command_digest")):', '    if False:'),
  "f8-spelling-off": ('        if _canon(ev) != line:', '        if False:'),
  "f9-empty-is-no-journal": ('        if not raw:\n            raise JournalCorrupt(f"{intent[:12]}: the journal is empty (it is published with its first event)")', '        if not raw:\n            return []'),
  "f12-intent-unchecked": ('        if not isinstance(intent, str) or not INTENT.fullmatch(intent):', '        if False:'),
  "n3-hard-link": ('            os.replace(tmp, path)', '            os.link(tmp, path)'),
  # I-4: locks
  "no-lock": ('            _os_lock(self.fd, wait=True)', '            pass'),
  "no-lock-in-append": ('        with _Locked(self.path(intent)):\n            evs = self._read(intent)', '        if True:\n            evs = self._read(intent)'),
  "no-lock-in-reserve": ('        with _Locked(path):\n            created', '        if True:\n            created'),
}
# the same for receipts.py
RECEIPT_MUTANTS = {
  "n2-relative-program": ('    if not os.path.isabs(exe):', '    if False:'),
  "f1-receipt-check-raises": ('    except (TypeError, ValueError) as exc:  #', '    except ZeroDivisionError as exc:  #'),
  "n5-receipt-depth-off": ('    if deeper_than(receipt, MAX_DEPTH):', '    if False:'),
  "f1-receipt-too-big-verified": ('    if size > MAX_RECEIPT_BYTES:', '    if False:'),
  "f1-executor-id-unchecked": ('    if isinstance(receipt.get("executor_id"), str) and not EXECUTOR_ID', '    if False and not EXECUTOR_ID'),
  "f1-signature-not-ascii": ('    elif not receipt["signature"].isascii():', '    elif False:'),
  "receipt-fields-open": ('    if keys != FIELDS:', '    if False:'),
  "receipt-schema-off": ('    if receipt.get("schema") != SCHEMA:', '    if False:'),
  "receipt-binding-off": ('        if receipt[k] != expected.get(k):', '        if False:'),
  "receipt-signature-off": ('    if p.returncode != 0:\n        msg', '    if False:\n        msg'),
  "receipt-failed-attests": ('    if receipt["effect_result"] != "ATTESTED":', '    if False:'),
  "receipt-namespace-shared": ('NAMESPACE = "sv-effect-receipt"', 'NAMESPACE = "sv-package"'),
}
# name -> (why it survives, its witness)
EQUIVALENT = {"table-edge-added": ("fix 3: a DISPATCHED needs an AUTHORIZED event just before it to bind to",
                                   "table-edge+dispatch-rule-off")}
TIMEOUT = 240


def run(path, edits):
    """(verdict, detail) for one mutant; no edits is the unmutated baseline."""
    with open(os.path.join(ROOT, path), encoding="utf-8") as fh:
        text = fh.read()
    for old, new in edits:
        if text.count(old) != 1:
            return "NOT APPLIED", f"pattern count {text.count(old)}: {old[:60]!r}"
        text = text.replace(old, new)
    d, passed = tempfile.mkdtemp(prefix="sv_ex1_mutant_"), 0
    try:
        for item in ("sovereign_veritas", "tests"):
            shutil.copytree(os.path.join(ROOT, item), os.path.join(d, item), ignore=shutil.ignore_patterns("__pycache__"))
        with open(os.path.join(d, path), "w", encoding="utf-8") as fh:
            fh.write(text)
        for part in ([*TESTS, *(f"--deselect={t}" for t in SLOW)], SLOW):
            p = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-rfs", "-p", "no:cacheprovider", *part], cwd=d,
                               capture_output=True, encoding="utf-8", errors="replace", timeout=TIMEOUT,
                               env=dict(os.environ, PYTHONPATH=d, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8:backslashreplace"))
            passed += sum(int(n) for n in re.findall(r"(\d+) passed", p.stdout))
            if p.returncode != 0 or " skipped" in p.stdout:
                break
    except subprocess.TimeoutExpired:
        return "HUNG", f"no result after {TIMEOUT} s"
    finally:
        shutil.rmtree(d, ignore_errors=True)
    last = (p.stdout.strip().splitlines() or ["?"])[-1]
    failed = re.search(r"^FAILED (\S+)", p.stdout, re.M)
    if p.returncode == 1 and failed:
        return "KILLED", failed.group(1).split("::", 1)[-1]
    if p.returncode == 0:
        if " skipped" in last:
            return "UNDECIDED", last  # a skipped test might have killed it
        return "SURVIVED", f"{passed} tests passed"
    return "ERROR", f"pytest exit {p.returncode}: {last}"


def main():
    jobs = {n: (EX, e if isinstance(e, list) else [e]) for n, e in MUTANTS.items()}
    jobs.update({n: (RC, e if isinstance(e, list) else [e]) for n, e in RECEIPT_MUTANTS.items()})
    if sys.argv[1:2] == ["--only"]:
        unknown = [n for n in sys.argv[2:] if n not in jobs]
        if unknown or not sys.argv[2:]:
            print(f"COULD NOT RUN: no such mutant: {unknown}")
            return 2
        jobs = {n: jobs[n] for n in sys.argv[2:]}
    elif sys.argv[1:]:
        print("usage: python tools/ex1_test_mutants.py [--only NAME ...]")
        return 2
    t0 = time.time()
    verdict, detail = run(EX, [])
    print(f"  {'(unmutated)':<40} {verdict:<11} {detail}")
    if verdict not in ("SURVIVED", "UNDECIDED"):
        print("COULD NOT RUN: the tests fail without a mutant, so KILLED would mean nothing")
        return 2
    with ThreadPoolExecutor(4) as pool:
        results = dict(zip(jobs, pool.map(lambda j: run(*j), jobs.values())))
    for k, (verdict, detail) in results.items():
        note = f"   EQUIVALENT ({EQUIVALENT[k][0]}); witness: {EQUIVALENT[k][1]}" if k in EQUIVALENT else ""
        print(f"  {k:<40} {verdict:<11} {detail[:150]}{note}")
    equivalent = {k: w for k, (_, w) in EQUIVALENT.items() if k in results}
    bad = [k for k, (v, _) in results.items() if v != "KILLED" and k not in equivalent]
    bad += [k for k, w in equivalent.items() if results[k][0] != "SURVIVED" or results.get(w, ("",))[0] != "KILLED"]
    killed = sum(v == "KILLED" for v, _ in results.values())
    print(f"VERDICT  {killed} of {len(results)} killed; {len(equivalent)} declared equivalent with a killed witness"
          f"  ({time.time() - t0:.0f} s)" if not bad else
          f"VERDICT  NOT ESTABLISHED: {', '.join(bad)}  ({killed} of {len(results)} killed)")
    broken = {"NOT APPLIED", "ERROR", "HUNG", "UNDECIDED"}
    return 0 if not bad else 2 if any(results[k][0] in broken for k in bad) else 1


if __name__ == "__main__":
    sys.exit(main())
