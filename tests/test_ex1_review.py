"""EX-1 addendum 2: regressions for the blind review's findings (F*, I-*) and for four found afterwards (N1-N4).

docs/EX1_RESULTS.md, addendum 2. On the code before the fix 58 of the first 72 cases failed (results/ex1/addendum2/before_fix.txt).
The 14 that passed are the CONTROL tests, the recorded limits (test_limit_*), the environment check, and six parameter cases the
old code already refused: signature_huge, executor_id_option, too_big, a_list, blank_line, not_utf8. Tests marked ADDED were
written after the fix, for guards that no test defended; each kills a mutant in tools/ex1_test_mutants.py. The verifier is
test_execution.py's named stand-in unless a test says otherwise.
"""
import json
import os
import shutil
import subprocess
import sys
import threading
import time

import pytest

from sovereign_veritas import execution as ex
from sovereign_veritas import receipts
from tests.test_execution import (AUTH, CMD, OTHER, ROOT, Executor, _line, authorized, coordinator, needs_ssh, receipt,
                                  stand_in_verify, submit, unconfirmed)

KEY = ("payments", "client:alice", "invoice-7")
WAIT = 30  # upper bound for a thread that should finish; never a measurement


def _events(j):
    return j.events(j.intent_id(*KEY))


class Fn:
    """An executor made from a function."""

    def __init__(self, fn):
        self.fn, self.calls = fn, 0

    def execute(self, command, ctx):
        self.calls += 1
        return self.fn(command, ctx)


# --- N1: what was authorized is what runs -------------------------------------------------------------------------------

@pytest.mark.parametrize("point", ["after_authorize", "before_execute", "after_append:DISPATCHED"])
def test_n1_changing_the_command_after_authorization_does_not_change_what_runs(tmp_path, point):
    """The executor used to receive the caller's own object, so another thread of the caller could change it after the durable
    DISPATCHED record named the digest of the original."""
    command, got = dict(CMD), []

    def fault(p):
        if p == point:
            command["amount"] = 999999

    co, j = coordinator(tmp_path, executor=Fn(lambda c, ctx: got.append(c)), fault=fault)
    submit(co, command)
    assert command["amount"] == 999999  # the change did happen
    assert [ex.digest(c) for c in got] == [_events(j)[0]["detail"]["command_digest"]]


def test_n1_a_policy_that_edits_the_command_does_not_get_it_dispatched(tmp_path):
    """A policy that clamps the amount and says ALLOW allowed the clamped command, not the reserved one."""
    j, e = ex.ExecutionJournal(tmp_path / "journal"), Executor()

    def decide(c):
        c["amount"] = 1
        return "ALLOW", []

    co = ex.ExecutionCoordinator(j, decide=decide, executor=e, verify=stand_in_verify)
    command = dict(CMD)
    assert submit(co, command) == ex.DEFERRED
    assert e.calls == [] and command == CMD
    assert "changed the command" in " ".join(_events(j)[-1]["detail"]["reasons"])


def test_n1_a_command_without_one_canonical_form_is_refused_before_it_is_reserved(tmp_path):
    co, j = coordinator(tmp_path)
    with pytest.raises(ValueError):
        submit(co, {10: "a", 9: "b"})  # as integers 9 sorts first, as the JSON strings they become "10" does
    assert j.intents() == []


# --- N4 / F1: nothing the executor returns can leave the intent stuck ---------------------------------------------------

def test_n4_an_executor_that_edits_its_context_cannot_bind_a_receipt_to_the_edit(tmp_path):
    seen = []

    def execute(command, ctx):
        ctx["command_digest"] = ex.digest(OTHER)
        return receipt(ctx)

    co, j = coordinator(tmp_path, executor=Fn(execute), observer=lambda c, ctx: seen.append(dict(ctx)))
    assert submit(co) == ex.UNCONFIRMED
    assert [e["to"] for e in _events(j)][-2:] == [ex.ACKNOWLEDGED, ex.UNCONFIRMED]
    assert seen == [_events(j)[2]["detail"]["context"]]  # ADDED: the observer is asked about the attempt that was dispatched


UNRECORDABLE = {
    "not_json": lambda ctx: {"a": object()}, "a_set": lambda ctx: {1, 2}, "nan": lambda ctx: receipt(ctx, effect_reference=float("nan")),
    "surrogate": lambda ctx: receipt(ctx, effect_reference="\ud800"), "mixed_keys": lambda ctx: {1: "a", "b": 2},
    "huge": lambda ctx: receipt(ctx, effect_reference="x" * (1 << 20)),
    "deep": lambda ctx: receipt(ctx, effect_reference=nested(200)),  # ADDED (N5)
}


@pytest.mark.parametrize("kind", UNRECORDABLE)
def test_f1_a_receipt_that_cannot_be_recorded_is_unconfirmed_not_an_exception(tmp_path, kind):
    """The effect may have happened, so submit() must end in a state, and the next submit() must not run it again."""
    e = Fn(lambda c, ctx: UNRECORDABLE[kind](ctx))
    co, j = coordinator(tmp_path, executor=e)
    assert submit(co) == ex.UNCONFIRMED
    assert submit(co) == ex.UNCONFIRMED and e.calls == 1
    assert _events(j)[-1]["to"] == ex.UNCONFIRMED
    assert j.path(j.intent_id(*KEY)).stat().st_size < receipts.MAX_RECEIPT_BYTES  # ADDED: a huge receipt is not journaled


def test_f1_a_verifier_that_changes_its_mind_does_not_leave_the_intent_stuck(tmp_path):
    """ADDED. The coordinator asks, then the journal asks again; the trust store can change in between."""
    answers = [True, False]
    co, j = coordinator(tmp_path, verify=lambda r, ctx: (answers.pop(0), "", ["asked"]))
    assert submit(co) == ex.UNCONFIRMED and answers == []
    assert _events(j)[-1]["to"] == ex.UNCONFIRMED


def test_n4_a_verifier_that_edits_what_it_is_given_changes_nothing_else(tmp_path):
    """ADDED. The verifier gets copies: the journal keeps the receipt the executor returned, and the observer the real context."""
    seen = []

    def verify(r, ctx):
        answer = stand_in_verify(r, ctx)
        r["effect_reference"] = ctx["command_digest"] = "edited by the verifier"
        return answer

    co, j = coordinator(tmp_path, verify=verify, observer=lambda c, ctx: seen.append(dict(ctx)))
    assert submit(co) == ex.ATTESTED
    dispatched, kept = _events(j)[2]["detail"]["context"], _events(j)[-1]["detail"]["receipt"]
    assert seen == [dispatched] and kept == receipt(dispatched)


@pytest.mark.parametrize("exc", [ValueError, TypeError, UnicodeEncodeError, RuntimeError])
def test_f1_a_verifier_that_raises_has_not_attested(tmp_path, exc):
    """Before: the exception left the intent in EXECUTOR_ACKNOWLEDGED, and every later recover() raised it again."""
    def verify(r, ctx):
        raise exc("ascii", "\ud800", 0, 1, "test") if exc is UnicodeEncodeError else exc("cannot judge this")

    co, j = coordinator(tmp_path, verify=verify)
    assert submit(co) == ex.UNCONFIRMED
    assert "verifier raised" in " ".join(_events(j)[-1]["detail"]["receipt_check"])


def test_f1_control_an_unavailable_verifier_still_stops_and_can_be_retried(tmp_path):
    """CONTROL: ssh-keygen missing is not a judgement on the receipt. It raises, the receipt is kept, and recover() can judge it."""
    def verify(r, ctx):
        raise receipts.SignatureUnavailable("ssh-keygen not found")

    e = Executor()
    co, j = coordinator(tmp_path, executor=e, verify=verify)
    with pytest.raises(receipts.SignatureUnavailable):
        submit(co)
    assert _events(j)[-1]["to"] == ex.ACKNOWLEDGED
    co, _ = coordinator(tmp_path, executor=e)
    assert submit(co) == ex.ATTESTED and len(e.calls) == 1


@pytest.mark.parametrize("answer", ["yes", 1, [True], object()])
def test_f1_only_true_attests(tmp_path, answer):
    co, _ = coordinator(tmp_path, verify=lambda r, ctx: (answer, ex.ATTESTED, []))
    assert submit(co) == ex.UNCONFIRMED


def test_f1_an_executor_error_that_cannot_be_encoded_is_still_recorded(tmp_path):
    def execute(c, ctx):
        raise OSError("bank\udcff said no" + "x" * 100000)

    co, j = coordinator(tmp_path, executor=Fn(execute))
    assert submit(co) == ex.UNCONFIRMED
    assert len(_events(j)[-1]["detail"]["why"]) < 2000


BAD_RECEIPT = {
    "signature_not_ascii": {"sig": "é"}, "signature_huge": {"sig": "A" * (1 << 20)}, "executor_id_nul": {"executor_id": "a\x00b"},
    "executor_id_option": {"executor_id": "-Overify-time=1"}, "surrogate": {"effect_reference": "\ud800"},
    "nan": {"effect_reference": float("nan")}, "too_big": {"effect_reference": "x" * (1 << 20)},
}


@needs_ssh
@pytest.mark.parametrize("kind", BAD_RECEIPT)
def test_f1_the_real_verifier_answers_on_every_receipt(tmp_path, kind):
    """receipts.verify_receipt itself, with real bindings: it must return, and never attest."""
    ctx = {"record_id": "r" * 64, "attempt_id": "a1", "command_digest": ex.digest(CMD), "authorization_digest": AUTH}
    (tmp_path / "signers").write_text("")
    attested, status, reasons = receipts.verify_receipt(receipt(ctx, **BAD_RECEIPT[kind]), expected=ctx,
                                                        allowed_signers=str(tmp_path / "signers"))
    assert (attested, status) == (False, ex.UNCONFIRMED) and reasons
    if kind in ("signature_huge", "too_big"):  # ADDED: refused by its size, before a program is started on it
        assert "over the limit" in reasons[0]


def test_f1_a_receipt_with_odd_keys_is_a_problem_not_a_crash():
    assert receipts.problems({1: "a", "b": 2, None: 3})


# --- N5: the verdict belongs to the bytes, not to the Python that reads them ------------------------------------------------

def nested(depth):
    value = "x"
    for _ in range(depth):
        value = [value]
    return value


@pytest.mark.parametrize("depth", [200, 100000])
def test_n5_a_deeply_nested_receipt_is_a_problem_on_every_python(depth):
    """ADDED. Depth 1500 was a problem on Python 3.11 and none on 3.12 (results/ex1/addendum2/n5_depth_before_fix.txt). 200 is
    within every version's own limit, so only a limit of our own refuses it; 100000 exceeds them all and must not raise."""
    ctx = {"record_id": "r", "attempt_id": "a1", "command_digest": "c", "authorization_digest": "b"}
    assert receipts.problems(receipt(ctx, effect_reference=nested(8))) == []  # CONTROL
    assert "nested" in " ".join(receipts.problems(receipt(ctx, effect_reference=nested(depth))))


def test_n5_a_deeply_nested_event_is_neither_written_nor_read(tmp_path):
    """ADDED. The same journal was valid on 3.12 and corrupt on 3.11."""
    j = ex.ExecutionJournal(tmp_path)
    intent, _ = j.reserve(*KEY, CMD, "c")
    with pytest.raises(ex.IllegalTransition, match="nested"):
        j.append(intent, ex.DEFERRED, "c", {"reasons": nested(200)})
    ev = j._event(intent, j.events(intent), ex.DEFERRED, "c", {"reasons": nested(200)}, None)
    with open(j.path(intent), "ab") as fh:
        fh.write(ex._canon(ev) + b"\n")
    with pytest.raises(ex.JournalCorrupt, match="nested"):
        j.events(intent)


def test_n5_the_largest_receipt_that_may_be_recorded_can_be_read_back(tmp_path):
    """ADDED. The receipt's limit is below the event's, so no receipt that passes makes its own journal unreadable."""
    co, j = coordinator(tmp_path, executor=Fn(lambda c, ctx: receipt(ctx, effect_reference=nested(receipts.MAX_DEPTH - 1))))
    assert submit(co) == ex.ATTESTED
    assert j.state(j.intent_id(*KEY)) == ex.ATTESTED


# --- N2: the program that judges signatures -----------------------------------------------------------------------------

@pytest.mark.skipif(os.name != "posix", reason="the planted program is a shell script")
@pytest.mark.parametrize("path", ["", "."])
def test_n2_a_planted_ssh_keygen_in_the_current_directory_is_not_run(tmp_path, monkeypatch, path):
    """verify_package.py got this fix in SEC-1; receipts.py had its own copy of the lookup without it."""
    fake = tmp_path / "ssh-keygen"
    fake.write_text("#!/bin/sh\nexit 0\n")
    fake.chmod(0o755)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PATH", path + os.pathsep + os.environ["PATH"])
    ctx = {"record_id": "r" * 64, "attempt_id": "a1", "command_digest": ex.digest(CMD), "authorization_digest": AUTH}
    try:
        attested = receipts.verify_receipt(receipt(ctx, sig="junk"), expected=ctx, allowed_signers="/nonexistent")[0]
    except receipts.SignatureUnavailable:
        attested = False
    assert attested is False


# --- N3: Android forbids hard links -------------------------------------------------------------------------------------

def test_n3_reserving_does_not_need_hard_links(tmp_path, monkeypatch):
    """Android's SELinux policy denies link(2) to apps, Termux included. os.link raising EACCES stands in for the device."""
    def denied(*a, **k):
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(os, "link", denied, raising=False)
    j = ex.ExecutionJournal(tmp_path)
    assert j.reserve(*KEY, CMD, "c")[1] is True
    assert j.reserve(*KEY, CMD, "c")[1] is False
    with pytest.raises(ex.ConflictingIntent):
        j.reserve(*KEY, OTHER, "c")


# --- F2: a live dispatch is not a crashed one -----------------------------------------------------------------------------

class Slow:
    """An executor that is running until the test lets it finish."""

    def __init__(self):
        self.started, self.finish, self.calls = threading.Event(), threading.Event(), 0

    def execute(self, command, ctx):
        self.calls += 1
        self.started.set()
        assert self.finish.wait(WAIT)
        return receipt(ctx)


@pytest.mark.parametrize("second", ["submit", "recover"])
def test_f2_a_live_dispatch_is_left_alone(tmp_path, second):
    """Before: the second caller recorded EFFECT_UNCONFIRMED under the running executor, whose receipt was then refused."""
    e, result = Slow(), []
    co, j = coordinator(tmp_path, executor=e)
    t = threading.Thread(target=lambda: result.append(submit(co)))
    t.start()
    assert e.started.wait(WAIT)
    try:
        other, j2 = coordinator(tmp_path, executor=e)
        seen = submit(other) if second == "submit" else other.recover(j2.intent_id(*KEY))
        assert seen == ex.DISPATCHED
        assert [x["to"] for x in _events(j2)] == [ex.RESERVED, ex.AUTHORIZED, ex.DISPATCHED]
    finally:
        e.finish.set()
        t.join(WAIT)
    assert result == [ex.ATTESTED] and e.calls == 1


HOLDER = r"""
import os, sys
sys.path.insert(0, sys.argv[1])
from sovereign_veritas import execution as ex
class E:
    def execute(self, command, ctx):
        os._exit(9)  # the process dies while the executor runs
co = ex.ExecutionCoordinator(ex.ExecutionJournal(sys.argv[2]), decide=lambda c: ("ALLOW", []), executor=E(),
                             verify=lambda r, ctx: (False, "", []))
co.submit("payments", "client:alice", "invoice-7", {"op": "transfer", "amount": 100}, "sha256:auth")
"""


def test_f2_control_a_dead_submitter_is_recovered(tmp_path):
    """CONTROL: the lease must not outlive its holder, or a crash would freeze the intent."""
    p = subprocess.run([sys.executable, "-c", HOLDER, ROOT, str(tmp_path / "journal")], capture_output=True, text=True)
    assert p.returncode == 9, p.stderr
    e = Executor()
    co, _ = coordinator(tmp_path, executor=e)
    assert submit(co) == ex.UNCONFIRMED and e.calls == []


@pytest.mark.skipif(not hasattr(os, "fork"), reason="needs os.fork")
def test_f2_a_child_forked_by_the_executor_does_not_keep_the_lease(tmp_path):
    """ADDED. A forked child inherits the locked file; submit() must release the lease itself, not only close its copy."""
    child = []

    def execute(command, ctx):
        pid = os.fork()
        if pid == 0:
            time.sleep(WAIT)
            os._exit(0)
        child.append(pid)
        return receipt(ctx)

    co, j = coordinator(tmp_path, executor=Fn(execute))
    try:
        assert submit(co) == ex.ATTESTED
        with j.lease(j.intent_id(*KEY)) as mine:
            assert mine is True
    finally:
        os.kill(child[0], 9)
        os.waitpid(child[0], 0)


def test_f2_a_receipt_is_not_lost_if_the_state_moved_under_the_executor(tmp_path):
    """Second barrier, for a lease that does not hold (a file system without locks): the receipt is still judged."""
    j = ex.ExecutionJournal(tmp_path / "journal", verify=stand_in_verify)

    def execute(command, ctx):
        j.append(ctx["record_id"], ex.UNCONFIRMED, "someone else", {"why": "recovered too early"})
        return receipt(ctx)

    co = ex.ExecutionCoordinator(j, decide=lambda c: ("ALLOW", []), executor=Fn(execute), verify=stand_in_verify)
    assert submit(co) == ex.ATTESTED


@pytest.mark.parametrize("later", ["nothing", "a_new_attempt"])
def test_f2_a_receipt_for_an_attempt_recorded_as_no_effect_is_an_alarm(tmp_path, later):
    """A person recorded that nothing happened, and then a valid receipt says it did: a possible double effect. It used to be
    dropped without a word."""
    co, j = coordinator(tmp_path, executor=Executor("none"))
    assert submit(co) == ex.UNCONFIRMED
    intent = j.intent_id(*KEY)
    ctx = [e for e in j.events(intent) if e["to"] == ex.DISPATCHED][0]["detail"]["context"]
    co.reconcile_no_effect(intent, "human:operator", "the bank shows no transfer")
    if later == "a_new_attempt":
        co, _ = coordinator(tmp_path)
        assert submit(co) == ex.ATTESTED
    before = j.path(intent).read_bytes()
    with pytest.raises(ex.ReceiptContradictsRecord, match=ctx["attempt_id"]):
        co.accept_receipt(intent, receipt(ctx))
    assert j.path(intent).read_bytes() == before  # an alarm, not an edit
    assert co.accept_receipt(intent, receipt(ctx, sig="forged")) == j.state(intent)  # CONTROL: a junk receipt is no alarm


def test_f2_a_receipt_the_journal_already_holds_is_no_alarm(tmp_path):
    """ADDED. The person who recorded "no effect" had this receipt in front of them; delivering it again is not news."""
    co, j = coordinator(tmp_path, observer=lambda c, ctx: False)
    assert submit(co) == ex.DISPUTED
    intent = j.intent_id(*KEY)
    known = _events(j)[-2]["detail"]["receipt"]
    co.reconcile_no_effect(intent, "human:operator", "the receipt is false: the bank shows no transfer")
    assert co.accept_receipt(intent, known) == ex.NO_EFFECT


# --- F3, F5, F7-F9, F12: reading and writing the journal ------------------------------------------------------------------

def test_f3_a_reader_waits_for_an_append_instead_of_calling_it_corrupt(tmp_path):
    j = ex.ExecutionJournal(tmp_path)
    intent, ctx = authorized(j)
    line = ex._canon(j._event(intent, j.events(intent), ex.DISPATCHED, "c", {"context": ctx}, None)) + b"\n"
    got = []

    def read():
        try:
            got.append(ex.ExecutionJournal(tmp_path).state(intent))
        except ex.JournalCorrupt as exc:
            got.append(exc)

    with ex._Locked(j.path(intent)):  # a writer in the middle of its append
        with open(j.path(intent), "ab") as fh:
            fh.write(line[:40])
            fh.flush()
            t = threading.Thread(target=read)
            t.start()
            t.join(0.5)
            fh.write(line[40:])
    t.join(WAIT)
    assert got == [ex.DISPATCHED]


@pytest.mark.skipif(os.name != "posix", reason="Windows cannot fsync a directory")
def test_f5_the_reservation_s_name_is_durable_before_the_executor_runs(tmp_path, monkeypatch):
    """By trace, not by a power cut: the directory is fsynced after the journal gets its name and before anything executes."""
    log, real = [], os.fsync

    def fsync(fd):
        st = os.fstat(fd)
        log.append("dir" if st.st_ino == os.stat(tmp_path / "journal").st_ino else "file")
        return real(fd)

    monkeypatch.setattr(os, "fsync", fsync)
    co, j = coordinator(tmp_path, executor=Fn(lambda c, ctx: log.append("execute")),
                        fault=lambda p: log.append(p) if p.endswith("reserve_publish") else None)
    submit(co)
    assert "dir" in log[log.index("before_reserve_publish"):log.index("execute")], log


@pytest.mark.skipif(os.name != "posix", reason="Windows cannot fsync a directory")
def test_f5_a_new_journal_directory_is_durable_too(tmp_path, monkeypatch):
    """ADDED. The journal's own directory is a new name in its parent, and so on up to the first one that existed."""
    synced, real = set(), os.fsync
    monkeypatch.setattr(os, "fsync", lambda fd: (synced.add(os.fstat(fd).st_ino), real(fd))[1])
    ex.ExecutionJournal(tmp_path / "a" / "b")
    assert {tmp_path.stat().st_ino, (tmp_path / "a").stat().st_ino} <= synced


def test_f7_nothing_is_written_that_the_reader_would_refuse(tmp_path):
    """ADDED. A direct caller's detail that does not survive JSON (integer keys sort differently from strings) used to be
    written, and would now make the journal unreadable."""
    j = ex.ExecutionJournal(tmp_path)
    intent, _ = j.reserve(*KEY, CMD, "c")
    before = j.path(intent).read_bytes()
    with pytest.raises(ex.IllegalTransition, match="cannot be recorded"):
        j.append(intent, ex.DEFERRED, "c", {"reasons": {10: "a", 9: "b"}})
    assert j.path(intent).read_bytes() == before


def test_f7_append_cannot_make_a_journal_even_with_a_well_formed_reservation(tmp_path):
    """ADDED. Only reserve() creates a journal, under its lock and with an atomic publish."""
    j = ex.ExecutionJournal(tmp_path)
    intent = j.intent_id(*KEY)
    with pytest.raises(ex.IllegalTransition, match="only reserve"):
        j.append(intent, ex.RESERVED, "c", {"command_digest": ex.digest(CMD)})
    assert not j.path(intent).exists()


def _malformed(j, intent):
    """name -> the journal's bytes. Each digest is right, so only the reader's own checks can object."""
    good = _line(intent, [], ex.RESERVED, {"command_digest": ex.digest(CMD)})[0]

    def rehash(**change):
        body = {k: v for k, v in dict(good, **change).items() if k != "event_digest" and v is not Ellipsis}
        return ex._canon(dict(body, event_digest=ex.digest(body))) + b"\n"

    text = ex._canon(good)
    return {
        "to_is_a_list": rehash(to=["RESERVED"]), "to_is_an_object": rehash(to={}), "missing_actor": rehash(actor=...),
        "extra_field": rehash(note="hello"), "seq_is_false": rehash(seq=False), "seq_is_a_float": rehash(seq=0.0),
        "attempt_is_a_number": rehash(attempt_id=7), "no_command_digest": rehash(detail={}),
        "command_digests_differ": rehash(command_digest="sha256:other"),
        "deep": b'{"a":' * 100000 + b"1" + b"}" * 100000 + b"\n", "not_utf8": b"\xff\xfe\n", "a_list": b"[]\n",
        "a_space": text.replace(b'":', b'": ', 1) + b"\n", "duplicate_key": text[:-1] + b',"to":"RESERVED"}\n',
        "nan": text.replace(b'"seq":0', b'"seq":NaN') + b"\n", "infinity": text.replace(b'"seq":0', b'"seq":1e999') + b"\n",
        "carriage_return": text + b"\r\n", "blank_line": text + b"\n\n", "empty_file": b"",
    }


MALFORMED = sorted(_malformed(None, "0" * 64))


@pytest.mark.parametrize("kind", MALFORMED)
def test_f7_f8_f9_a_malformed_journal_is_corrupt_and_nothing_else(tmp_path, kind):
    j = ex.ExecutionJournal(tmp_path)
    intent = j.intent_id(*KEY)
    j.path(intent).write_bytes(ex._canon(_line(intent, [], ex.RESERVED, {"command_digest": ex.digest(CMD)})[0]) + b"\n")
    assert j.state(intent) == ex.RESERVED  # CONTROL: the event they are all made from reads fine
    j.path(intent).write_bytes(_malformed(j, intent)[kind])
    with pytest.raises(ex.JournalCorrupt):
        j.events(intent)


@pytest.mark.parametrize("intent", ["../outside", "", "A" * 64, "0" * 63, "/etc/passwd", None])
def test_f12_an_intent_that_is_not_a_digest_is_refused(tmp_path, intent):
    with pytest.raises(ValueError):
        ex.ExecutionJournal(tmp_path).path(intent)


# --- the instruments' own gaps --------------------------------------------------------------------------------------------

def test_i1_a_raising_executor_is_called_exactly_once(tmp_path):
    """CONTROL for the classic double effect: retrying inside one dispatch. No test noticed it (review, I-1)."""
    e = Executor("raise")
    co, _ = coordinator(tmp_path, executor=e)
    assert submit(co) == ex.UNCONFIRMED and submit(co) == ex.UNCONFIRMED
    assert len(e.calls) == 1


def test_i4_two_appends_cannot_interleave(tmp_path):
    """CONTROL, deterministic: one append is held between reading the journal and writing to it. The test that should have
    caught a missing lock depended on scheduling (review, I-4: the no-lock mutant survives some runs)."""
    inside, go = threading.Event(), threading.Event()

    def fault(point):
        if point == "before_append:DEFERRED":
            inside.set()
            assert go.wait(WAIT)

    j = ex.ExecutionJournal(tmp_path, fault=fault)
    intent, _ = j.reserve(*KEY, CMD, "c")
    first = threading.Thread(target=j.append, args=(intent, ex.DEFERRED, "first", {"decision": "DEFER"}))
    first.start()
    assert inside.wait(WAIT)
    second = threading.Thread(target=ex.ExecutionJournal(tmp_path).append,
                              args=(intent, ex.DEFERRED, "second", {"decision": "DEFER"}))
    second.start()
    second.join(1.0)  # without the lock it finishes here, and the first append then writes a stale event
    go.set()
    first.join(WAIT)
    second.join(WAIT)
    assert [e["actor"] for e in j.events(intent)] == ["c", "first", "second"]


def test_i4_two_reservations_cannot_interleave(tmp_path):
    """ADDED, deterministic: the first reservation is held just before it is published. Without the lock a second caller publishes
    another command in the meantime, and the first one then overwrites it."""
    inside, go = threading.Event(), threading.Event()

    def fault(point):
        if point == "before_reserve_publish":
            inside.set()
            assert go.wait(WAIT)

    got = {}

    def reserve(name, j, command):
        try:
            got[name] = j.reserve(*KEY, command, name)[1]
        except ex.ConflictingIntent:
            got[name] = "conflict"

    first = threading.Thread(target=reserve, args=("first", ex.ExecutionJournal(tmp_path, fault=fault), CMD))
    first.start()
    assert inside.wait(WAIT)
    second = threading.Thread(target=reserve, args=("second", ex.ExecutionJournal(tmp_path), OTHER))
    second.start()
    second.join(1.0)
    go.set()
    first.join(WAIT)
    second.join(WAIT)
    assert got == {"first": True, "second": "conflict"}


# --- limits, recorded so that a change is noticed ---------------------------------------------------------------------------

def test_limit_f4_a_journal_without_its_last_events_reads_as_valid(tmp_path):
    """A recorded limit. The chain has no outside anchor, so cutting events off the end leaves a valid shorter history, and an
    intent cut back to before DISPATCHED runs again. If heads are ever anchored outside the journal, replace this test."""
    e = Executor()
    co, j = coordinator(tmp_path, executor=e)
    assert submit(co) == ex.ATTESTED
    path = j.path(j.intent_id(*KEY))
    path.write_bytes(b"".join(path.read_bytes().splitlines(keepends=True)[:1]))
    assert submit(co) == ex.ATTESTED and len(e.calls) == 2


def test_limit_f6_any_listed_executor_can_attest(tmp_path):
    """A recorded limit: DISPATCHED does not name the executor, so a receipt from another trusted executor attests."""
    co, _ = coordinator(tmp_path, executor=Fn(lambda c, ctx: receipt(ctx, executor_id="executor-2", executor_key_id="not-checked")))
    assert submit(co) == ex.ATTESTED


def test_limit_f10_a_torn_last_line_needs_a_person(tmp_path):
    """A recorded limit: a crash in the middle of an append fails closed for good. Nothing repairs it automatically."""
    j = ex.ExecutionJournal(tmp_path)
    intent, _ = authorized(j)
    with open(j.path(intent), "ab") as fh:
        fh.write(b'{"actor":"coor')
    for _ in range(2):
        with pytest.raises(ex.JournalCorrupt, match="torn"):
            j.append(intent, ex.REFUSED, "c", {"decision": "REFUSE"})


def test_the_environment_can_run_these_tests():
    """Counts what a skip would hide: on CI's Linux jobs ssh-keygen must be there."""
    if os.environ.get("CI") and sys.platform == "linux":
        assert shutil.which("ssh-keygen")
    assert json.loads(ex._canon({"t": time.time()}))["t"] > 0
