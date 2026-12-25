"""SQ-2 (docs/SQ2_PREREG.md): the reservation stores after SQ-1's findings. The transition and durability cases are the ones of
tools/sq1_sequence_fuzz.py itself. On the store as it was at d8022ed, 21 of these failed (results/sq2/tests_before.txt); the clock tests
and 8 others describe behaviour that was already right and must stay so. tools/sq2_mutants.py shows that each change is needed."""
import errno
import os
import subprocess
import sys
import time

import pytest

from sovereign_veritas import idempotency as idem
from sovereign_veritas.idempotency import COMPLETED, IN_FLIGHT, UNKNOWN, FileReservations, MemoryReservations, ReservationRefused

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import sq1_sequence_fuzz as sq1  # noqa: E402

posix = pytest.mark.skipif(os.name != "posix", reason="only POSIX can sync a directory")


@pytest.fixture(params=["memory", "file"])
def store(request, tmp_path):
    return MemoryReservations() if request.param == "memory" else FileReservations(tmp_path / "res")


# ---- S1, S2: SQ-1's transition cases ------------------------------------------------------------------------------------
@pytest.mark.parametrize("kind", ["memory", "file"])
def test_s1_s2_no_transition_case_gives_a_second_effect(kind, tmp_path):
    seen = sq1.transitions(kind, str(tmp_path))
    kept = [COMPLETED, COMPLETED, "ValueError", "ReservationRefused", 1]
    assert seen == {"T1": kept, "T2": kept, "T4": kept, "T3": ["ValueError", None, "accepted", 1]}


@pytest.mark.parametrize("own_token", [True, False])
def test_s1_a_finished_key_stays_finished_and_the_contradiction_is_kept(store, own_token):
    token = store.reserve("K")
    store.complete("K", token=token)
    store.unknown("K", "after all", token=token if own_token else None)
    assert store.state("K") == COMPLETED and [h["to"] for h in store.history("K")] == [IN_FLIGHT, COMPLETED]
    [event] = store.late_events("K")
    assert event["event"] == "late_unknown" and event["why"] == "after all"


def test_s2_a_key_nobody_reserved_gets_no_entry(store):
    for move in (lambda: store.complete("K"), lambda: store.unknown("K", "x")):
        with pytest.raises(ValueError, match="never reserved"):
            move()
    assert store.state("K") is None and store.late_events("K") == []
    store.reserve("K")


def test_a_key_marked_unknown_can_still_be_completed_by_its_holder(store):
    token = store.reserve("K")
    store.unknown("K", "timeout", token=token)
    store.complete("K", token=token)  # the answer arrived after all: more is known, not less
    assert store.state("K") == COMPLETED


# ---- S3: directory durability --------------------------------------------------------------------------------------------
@posix
def test_s3_one_claim_syncs_its_directory_once_and_survives_the_posix_minimum(tmp_path):
    assert sq1.durability(FileReservations, str(tmp_path / "d")) == {"fsync_file": 1, "fsync_dir": 1, "effects": 1}


@posix
def test_s3_every_change_of_state_and_the_new_directories_are_synced(tmp_path, monkeypatch):
    events, fsync, replace = [], os.fsync, os.replace
    monkeypatch.setattr(os, "fsync", lambda fd: (events.append(os.fstat(fd).st_ino), fsync(fd))[1])
    monkeypatch.setattr(os, "replace", lambda a, b: (events.append("rename"), replace(a, b))[1])
    store = FileReservations(tmp_path / "a" / "res")
    assert {tmp_path.stat().st_ino, (tmp_path / "a").stat().st_ino} <= set(events)  # the names "a" and "res" are durable
    directory = (tmp_path / "a" / "res").stat().st_ino
    token = store.reserve("K")
    for move, renames in ((lambda: store.unknown("K", "x", token=token), 1), (lambda: store.release("K", by="op", reason="y"), 2)):
        events.clear()
        move()
        assert events.count("rename") == renames  # a release writes the entry, then renames it away
        assert all(events[i + 1] == directory for i, e in enumerate(events) if e == "rename")


# ---- S4: the Windows wait -------------------------------------------------------------------------------------------------
class FakeMsvcrt:
    """Stand-in: raises `error` for the first `times` calls, then locks."""
    LK_LOCK, LK_UNLCK = 1, 0

    def __init__(self, error, times):
        self.error, self.times, self.calls = error, times, 0

    def locking(self, fd, mode, count):
        self.calls += 1
        assert self.calls < 50, "still retrying"
        if self.calls <= self.times:
            raise OSError(self.error, "stand-in")


@pytest.mark.parametrize("error,times,calls,raised", [
    (errno.EBADF, 99, 1, errno.EBADF), (errno.EINVAL, 99, 1, errno.EINVAL), (errno.ENOLCK, 99, 1, errno.ENOLCK),
    (errno.EIO, 99, 1, errno.EIO), (errno.EDEADLK, 3, 4, None), (errno.EACCES, 3, 4, None)])
def test_s4_only_a_held_lock_is_waited_for(tmp_path, monkeypatch, error, times, calls, raised):
    fake = FakeMsvcrt(error, times)
    monkeypatch.setattr(idem, "fcntl", None)
    monkeypatch.setattr(idem, "msvcrt", fake, raising=False)
    fd = os.open(tmp_path / "lock", os.O_CREAT | os.O_RDWR)
    try:
        if raised is None:
            idem._lock_fd(fd)
        else:
            with pytest.raises(OSError) as e:
                idem._lock_fd(fd)
            assert e.value.errno == raised
    finally:
        os.close(fd)
    assert fake.calls == calls


HOLD = """
import sys, time
from pathlib import Path
from sovereign_veritas.idempotency import FileReservations
with FileReservations(sys.argv[1])._key_lock("K"):
    Path(sys.argv[2]).write_text("held")
    time.sleep(12)
"""


@pytest.mark.skipif(os.name != "nt", reason="Windows only: LK_LOCK gives up after ten attempts, one second apart")
def test_s4_on_windows_a_lock_held_for_longer_than_ten_seconds_is_waited_for(tmp_path):
    flag = tmp_path / "held"
    holder = subprocess.Popen([sys.executable, "-c", HOLD, str(tmp_path / "res"), str(flag)], cwd=ROOT)
    while not flag.exists():
        assert holder.poll() is None
        time.sleep(0.05)
    t0 = time.monotonic()
    FileReservations(tmp_path / "res").reserve("K")
    assert time.monotonic() - t0 > 10
    assert holder.wait() == 0


# ---- S5: damaged entries --------------------------------------------------------------------------------------------------
DAMAGED = [b"{", b'["state"]', b"{}", b'{"state": null}', b'{"state": "DONE"}', b'{"state": "IN_FLIGHT", "lease_expires": null}',
           b'{"state": "IN_FLIGHT", "lease_expires": "x"}', b"[" * 100000, b"\xff"]


@pytest.mark.parametrize("raw", DAMAGED, ids=[repr(d[:44]) for d in DAMAGED])
def test_s5_every_damaged_entry_is_read_the_same_way(tmp_path, raw):
    store = FileReservations(tmp_path)
    store._path("K").write_bytes(raw)
    with pytest.raises(ReservationRefused):
        store.reserve("K")
    assert store.state("K") == IN_FLIGHT
    with pytest.raises(ValueError, match="only from UNKNOWN"):
        store.release("K", by="op", reason="x")
    assert store._path("K").read_bytes() == raw  # looking at it changed nothing


# ---- S6, S7 ---------------------------------------------------------------------------------------------------------------
def test_s6_a_move_without_a_token_is_marked(store):
    token = store.reserve("shown")
    store.unknown("shown", "x", token=token)
    store.reserve("not shown")
    store.unknown("not shown", "x")
    assert "token_shown" not in store.history("shown")[-1]
    assert store.history("not shown")[-1]["token_shown"] is False
    store.release("not shown", by="op", reason="y")
    assert store.released_history("not shown")[0][1]["token_shown"] is False  # still there after the release


@pytest.mark.parametrize("years", [10, -10])
def test_s7_moving_the_clock_never_lets_a_repeat_through(store, monkeypatch, years):
    held, done, lost = (store.reserve(k) for k in ("held", "done", "lost"))
    store.complete("done", token=done)
    store.unknown("lost", "x", token=lost)
    real = time.time
    monkeypatch.setattr(time, "time", lambda: real() + years * 365 * 86400)
    for key in ("held", "done", "lost"):
        with pytest.raises(ReservationRefused):
            store.reserve(key)
    # What the clock does decide is when a person may release a key whose holder may still be running.
    assert store.state("held") == (UNKNOWN if years > 0 else IN_FLIGHT)
