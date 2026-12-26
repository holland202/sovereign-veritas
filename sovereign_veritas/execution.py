"""Durable execution journal and coordinator (EX-1, docs/EX1_PREREG.md). PROTOTYPE, self-tested.

The execution boundary is a state machine written to disk, not inferred from logs:

    RESERVED -> AUTHORIZED | DEFERRED | REFUSED
    AUTHORIZED -> DISPATCHED  (written and fsynced BEFORE the executor is called)
    DISPATCHED -> EXECUTOR_ACKNOWLEDGED | EFFECT_UNCONFIRMED
    EXECUTOR_ACKNOWLEDGED -> EFFECT_ATTESTED | EFFECT_UNCONFIRMED
    EFFECT_ATTESTED / EFFECT_UNCONFIRMED -> INDEPENDENTLY_CONFIRMED | EFFECT_DISPUTED | ...

One journal file per intent (domain, principal, idempotency key). Publishing it is the reservation: under the intent's OS lock,
if there is no journal yet, its first event is written to a temporary file, fsynced and renamed into place, and the directory is
fsynced. So two submissions of one intent cannot both reserve. Every event is hash-chained to the previous one, appended under the
same lock, and fsynced. An illegal transition raises (fail closed): REFUSED and DEFERRED have no edge to DISPATCHED.

submit() holds a second OS lock, the lease, from its decision to its last event. A journal that says DISPATCHED while the lease is
held is a running dispatch, not a crashed one, and nobody "recovers" it. The policy, the executor, the verifier and the observer
each get their own copy of the reserved command and context, so none of them, nor the caller, can change what another one sees.

The journal itself enforces the evidential precondition of each transition (`_admit`), on write and again on read, rather
than trusting whoever calls append() (EX-1 fixes 1-3, docs/EX1_RESULTS.md): AUTHORIZED needs an ALLOW decision, an
authorization digest and an attempt id new to this intent; DISPATCHED needs a context binding exactly this intent, the
attempt just authorized, the reserved command and that authorization; EXECUTOR_ACKNOWLEDGED needs the executor's receipt;
EFFECT_ATTESTED needs a receipt bound to the dispatched context, and on write one that the configured verifier accepts;
claims about the world (INDEPENDENTLY_CONFIRMED, EFFECT_DISPUTED, RECONCILED_NO_EFFECT) and FINALIZED need a stated basis
and a human: or observer: actor. The actor is declared, not authenticated: these rules stop an orchestrator's mistakes, not
a caller who lies (anyone who can call append() can also write the file).

What this is meant to establish, given an honest filesystem (fsync is trusted, not tested here), working OS file locks and nobody
else writing to the journal directory: the coordinator does not dispatch an intent twice unless an actor declared as human: or
observer: records RECONCILED_NO_EFFECT in between, and it calls the executor only after a durable DISPATCHED event. What it does
not establish:
- that an effect happened: EFFECT_ATTESTED is an executor's signed claim, INDEPENDENTLY_CONFIRMED is an observer's claim, and a
  declared human: actor can finalize an intent that nobody observed;
- which executor caused it: a receipt from any listed executor attests;
- that the journal is complete: the chain detects edits, insertions, reordering and gaps, but not the removal of the last events or
  the replacement of the file. An intent cut back to before DISPATCHED is dispatched again (docs/EX1_RESULTS.md, addendum 2, F4).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterator

from sovereign_veritas.evidence import canonical_json, recordable_text
from sovereign_veritas.receipts import MAX_DEPTH, MAX_RECEIPT_BYTES, SignatureUnavailable, deeper_than

try:
    import fcntl
except ImportError:  # Windows
    fcntl = None
try:
    import msvcrt
except ImportError:  # POSIX
    msvcrt = None

EVENT_SCHEMA = "sv.exec-event/1"
CONTRACT_VERSION = "sv.gate/0"

RESERVED, AUTHORIZED, DEFERRED, REFUSED = "RESERVED", "AUTHORIZED", "DEFERRED", "REFUSED"
DISPATCHED, ACKNOWLEDGED = "DISPATCHED", "EXECUTOR_ACKNOWLEDGED"
ATTESTED, UNCONFIRMED = "EFFECT_ATTESTED", "EFFECT_UNCONFIRMED"
CONFIRMED, DISPUTED, NO_EFFECT, FINALIZED = "INDEPENDENTLY_CONFIRMED", "EFFECT_DISPUTED", "RECONCILED_NO_EFFECT", "FINALIZED"

TRANSITIONS: dict[str | None, frozenset[str]] = {
    None: frozenset({RESERVED}),
    RESERVED: frozenset({AUTHORIZED, DEFERRED, REFUSED}),
    DEFERRED: frozenset({AUTHORIZED, DEFERRED, REFUSED}),
    AUTHORIZED: frozenset({AUTHORIZED, DEFERRED, REFUSED, DISPATCHED}),
    REFUSED: frozenset(),
    DISPATCHED: frozenset({ACKNOWLEDGED, UNCONFIRMED}),
    ACKNOWLEDGED: frozenset({ATTESTED, UNCONFIRMED}),
    ATTESTED: frozenset({CONFIRMED, DISPUTED, FINALIZED}),
    UNCONFIRMED: frozenset({ATTESTED, CONFIRMED, DISPUTED, NO_EFFECT}),
    CONFIRMED: frozenset({FINALIZED}),
    DISPUTED: frozenset({CONFIRMED, NO_EFFECT}),
    NO_EFFECT: frozenset({AUTHORIZED, DEFERRED, REFUSED}),  # a new attempt needs a fresh decision
    FINALIZED: frozenset(),
}
# States in which the effect may have happened. Nothing may move an intent from these into a state that says otherwise
# except RECONCILED_NO_EFFECT, which needs a person or observer and a stated basis (I8).
EFFECT_POSSIBLE = frozenset({DISPATCHED, ACKNOWLEDGED, ATTESTED, UNCONFIRMED, CONFIRMED, DISPUTED, FINALIZED})
# FINALIZED closes the record: once written, no observer can dispute it, so closing is a person's or observer's call too.
NEEDS_BASIS = frozenset({CONFIRMED, NO_EFFECT, DISPUTED, FINALIZED})
# The fields that bind a dispatched attempt; a receipt must carry the same values (receipts.BINDING is the same tuple).
CONTEXT_KEYS = ("record_id", "attempt_id", "command_digest", "authorization_digest")
# EX-1 fuzz (docs/EX1_RESULTS.md): the actor rule lived only in ExecutionCoordinator.reconcile_no_effect(), so any caller of
# ExecutionJournal.append could record RECONCILED_NO_EFFECT after an effect. Claims about the world need an actor who
# observed it: a person or an observer, never the coordinator or an arbitrary caller. (A lying person is out of model.)
OBSERVER_ACTORS = ("human:", "observer:")
# The fields of an event and their exact types (bool is not int). The reader accepts nothing else (review F7).
EVENT_TYPES: dict[str, tuple[type, ...]] = {
    "schema": (str,), "intent": (str,), "seq": (int,), "from": (str, type(None)), "to": (str,),
    "attempt_id": (str, type(None)), "actor": (str,), "contract_version": (str,), "command_digest": (str,),
    "prev_event_digest": (str, type(None)), "at": (dict,), "detail": (dict,), "event_digest": (str,)}
INTENT = re.compile(r"[0-9a-f]{64}")
MAX_NOTE = 500  # characters of an error message or reason kept in an event written after an effect
MAX_EVENT_DEPTH = 64  # nested containers in an event: more than MAX_DEPTH + 2, so a recordable receipt is a readable event


class IllegalTransition(ValueError):
    pass


class JournalCorrupt(ValueError):
    """The journal cannot be read as a valid chain: reconciliation by a person is required; nothing is dispatched."""


class _Torn(JournalCorrupt):
    """The last line has no newline: a crash in the middle of an append, or a writer that is still appending."""


class ConflictingIntent(ValueError):
    """The idempotency key is already reserved for a different command."""


class ReceiptContradictsRecord(ValueError):
    """A valid receipt attests an attempt that was recorded as RECONCILED_NO_EFFECT: the effect may have happened, and may have
    happened twice. Nothing is written; a person has to look."""


def _finite(value: Any) -> None:
    """Raise ValueError on NaN/Infinity, which canonical_json would write as the non-JSON literals NaN/Infinity."""
    json.dumps(value, allow_nan=False)


def _canon(value: Any) -> bytes:
    # Every digest in this package hashes evidence.canonical_json (JG-2 P1). The first version had its own copy of it:
    # identical bytes for finite values, but JG-2 P1 was REFUTED at b7d072b (docs/JG2_PREREG.md, Record 2).
    _finite(value)
    return canonical_json(value).encode("utf-8")


def digest(value: Any) -> str:
    _finite(value)
    return "sha256:" + hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def _text(value: Any) -> str:
    """Short text that can always be recorded, for messages this module did not write."""
    return recordable_text(value)[:MAX_NOTE]


def _describe(exc: BaseException) -> str:
    return f"{_text(type(exc).__name__)}: {_text(exc)}"


def _recordable(value: Any) -> tuple[Any, str | None]:
    """(a private JSON copy, None), or (None, why not). It never raises: the effect may already have happened, so whatever the
    executor returned has to end in a state, not in an exception (review F1)."""
    try:
        if deeper_than(value, MAX_DEPTH):
            return None, f"the receipt is nested more than {MAX_DEPTH} deep"
        raw = _canon(value)
        if len(raw) > MAX_RECEIPT_BYTES:
            return None, f"the receipt is {len(raw)} bytes, over the limit of {MAX_RECEIPT_BYTES}"
        return json.loads(raw), None
    except Exception as exc:
        return None, f"the receipt cannot be recorded: {_describe(exc)}"


def _judge(verify: Callable, receipt: Any, ctx: dict[str, str]) -> tuple[bool, list[str]]:
    """(attested, reasons). Only True attests, and a verifier that raises has not accepted the receipt: its exception used to
    leave the intent in EXECUTOR_ACKNOWLEDGED for good (review F1). SignatureUnavailable still raises, because then nobody has
    judged the receipt and recover() can ask again. The verifier gets copies."""
    try:
        attested, _, reasons = verify(json.loads(_canon(receipt)), dict(ctx))
        return attested is True, [_text(r) for r in (reasons if isinstance(reasons, (list, tuple)) else [reasons])[:20]]
    except SignatureUnavailable:
        raise
    except Exception as exc:
        return False, [f"verifier raised {_describe(exc)}"]


def _parse_event(line: bytes) -> dict[str, Any]:
    """One journal line as an event, or ValueError. The only accepted spelling is the one _canon() writes, so a history has one
    byte sequence: no duplicate keys, NaN, spaces, or unknown fields (review F7, F8). The writer applies this to its own line."""
    try:
        ev = json.loads(line.decode("utf-8"))
        if deeper_than(ev, MAX_EVENT_DEPTH):
            raise ValueError("nested too deeply")
        if type(ev) is not dict or set(ev) != set(EVENT_TYPES):
            raise ValueError("not an event with exactly the expected fields")
        wrong = [k for k, types in EVENT_TYPES.items() if type(ev[k]) not in types]
        if wrong:
            raise ValueError(f"wrong type: {', '.join(wrong)}")
        if _canon(ev) != line:
            raise ValueError("not in canonical form")
    except RecursionError as exc:
        raise ValueError("nested too deeply") from exc
    return ev


def _fsync_dir(path: Path) -> None:
    """Make a new name in the directory durable (review F5). Windows cannot open a directory: not done and not tested there."""
    if os.name != "posix":
        return
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _now() -> dict[str, str]:
    return {"value": datetime.now(timezone.utc).isoformat(), "source": "local clock (not trusted)"}


def _nonempty(value: Any) -> bool:
    return isinstance(value, str) and bool(value)


def _admit(intent: str, evs: list[dict[str, Any]], to: Any, actor: Any, detail: dict[str, Any],
           attempt_id: Any) -> str | None:
    """Why an event (to, actor, detail, attempt_id) may not follow `evs` in this intent's journal, or None. The same rules
    apply on write (append) and on read (events). `attempt_id` is the event's effective attempt id (carried if not given).
    EX-1 fix 3: AUTHORIZED, DISPATCHED and EXECUTOR_ACKNOWLEDGED were written with whatever the caller passed, so a direct
    caller could bind a dispatch to another command or reuse an attempt id (tools/ex1_poc_binding.py)."""
    state = evs[-1]["to"] if evs else None
    if to not in TRANSITIONS.get(state, frozenset()):
        return f"{state} -> {to} is not a legal transition"
    if to == RESERVED and not _nonempty(detail.get("command_digest")):
        return "RESERVED needs the digest of the command"
    if to in NEEDS_BASIS:
        if not _nonempty(detail.get("basis")):
            return f"{to} needs a stated basis (who or what observed it)"
        if not (isinstance(actor, str) and actor.startswith(OBSERVER_ACTORS)):
            return f"{to} needs a human: or observer: actor, not {actor!r}"
    if to == AUTHORIZED:
        if detail.get("decision") != "ALLOW":
            return "AUTHORIZED needs the decision ALLOW"
        if not _nonempty(detail.get("authorization_digest")):
            return "AUTHORIZED needs an authorization_digest"
        if "authorization" in detail and detail["authorization_digest"] != digest(detail["authorization"]):
            return "AUTHORIZED holds another authorization than the one its digest names"  # X9
        if not _nonempty(attempt_id):
            return "AUTHORIZED needs an attempt id"
        if any(e["to"] == AUTHORIZED and e["attempt_id"] == attempt_id for e in evs):
            return f"attempt id {attempt_id!r} was already authorized for this intent"
    if to == DISPATCHED:
        auth = evs[-1] if evs and evs[-1]["to"] == AUTHORIZED else None
        if auth is None:
            return "DISPATCHED has no authorization to bind to"
        want = {"record_id": intent, "attempt_id": auth["attempt_id"],
                "command_digest": evs[0]["detail"].get("command_digest"),
                "authorization_digest": auth["detail"].get("authorization_digest")}
        if detail.get("context") != want:
            return "DISPATCHED context must bind exactly this intent, the authorized attempt, the reserved command and its authorization"
        if attempt_id != auth["attempt_id"]:
            return "DISPATCHED must carry the authorized attempt id"
    if to == ACKNOWLEDGED and detail.get("receipt") is None:
        return "EXECUTOR_ACKNOWLEDGED needs the executor's receipt"
    if to == ATTESTED:
        ctx = next((e["detail"].get("context") for e in reversed(evs) if e["to"] == DISPATCHED), None)
        receipt = detail.get("receipt")
        if not isinstance(ctx, dict) or not isinstance(receipt, dict):
            return "EFFECT_ATTESTED needs a receipt and a dispatched attempt to bind it to"
        if any(receipt.get(k) != ctx.get(k) for k in CONTEXT_KEYS):
            return "EFFECT_ATTESTED receipt does not bind the dispatched attempt"
    return None


def _os_lock(fd: int, wait: bool) -> bool:
    """Take an exclusive OS lock on fd. False if it is held elsewhere and wait is False."""
    if fcntl is not None:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX if wait else fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
    elif msvcrt is not None:
        try:
            msvcrt.locking(fd, msvcrt.LK_LOCK if wait else msvcrt.LK_NBLCK, 1)
        except OSError:
            if wait:
                raise
            return False
    else:
        raise RuntimeError("no operating-system file lock available: refusing to continue")
    return True


def _os_unlock(fd: int) -> None:
    if fcntl is not None:
        fcntl.flock(fd, fcntl.LOCK_UN)
    elif msvcrt is not None:
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)


class _Locked:
    """Exclusive OS lock on <journal>.lock, released by the OS if the holder dies. It waits without a limit on POSIX (review F11);
    on Windows LK_LOCK gives up after about 10 seconds with an OSError. A sidecar, like every other lock in this repository:
    msvcrt.locking is mandatory on Windows, so locking the journal itself would stop this process's own second handle from
    reading it (predicted from the LockFile documentation and changed before any Windows run; not observed). The sidecar is
    never unlinked (unlinking a locked file lets a second locker in, K1)."""

    def __init__(self, path: Path):
        self.fd = os.open(path.with_name(path.name + ".lock"), os.O_CREAT | os.O_RDWR, 0o600)

    def __enter__(self):
        try:
            _os_lock(self.fd, wait=True)
        except BaseException:
            os.close(self.fd)
            raise
        return self

    def __exit__(self, *exc):
        os.close(self.fd)  # releases the lock


class ExecutionJournal:
    def __init__(self, directory: str | os.PathLike[str], fault: Callable[[str], None] | None = None,
                 verify: Callable | None = None) -> None:
        self.dir = Path(directory).absolute()  # NR-1: an executor that changes directory must not move the journal
        # EFFECT_ATTESTED is only written with a receipt that `verify` accepts for the current attempt (EX-1 fuzz: the check
        # lived in the coordinator, so any caller of append() could attest with no receipt). No verifier: no attestation.
        self.verify = verify
        new = [d for d in (self.dir, *self.dir.parents) if not d.exists()]
        self.dir.mkdir(parents=True, exist_ok=True)
        for d in new:
            _fsync_dir(d.parent)
        self.fault = fault or (lambda point: None)

    @staticmethod
    def intent_id(domain: str, principal: str, key: str) -> str:
        for name, v in (("domain", domain), ("principal", principal), ("idempotency key", key)):
            if not isinstance(v, str) or not v:
                raise ValueError(f"{name} must be a non-empty string")
        return hashlib.sha256(canonical_json([domain, principal, key]).encode("utf-8")).hexdigest()

    def path(self, intent: str) -> Path:
        if not isinstance(intent, str) or not INTENT.fullmatch(intent):
            raise ValueError(f"not an intent id: {_text(intent)!r}")
        return self.dir / f"{intent}.jsonl"

    def events(self, intent: str) -> list[dict[str, Any]]:
        """Every event, chain-verified, or JournalCorrupt. Reading takes no lock unless the last line is torn. Then a writer may
        be in the middle of its append, so the file is read again under the lock; if it is still torn, it is torn (review F3)."""
        try:
            return self._read(intent)
        except _Torn:
            with _Locked(self.path(intent)):
                return self._read(intent)

    def _read(self, intent: str) -> list[dict[str, Any]]:
        path = self.path(intent)
        if not path.exists():
            return []
        raw = path.read_bytes()
        if not raw:
            raise JournalCorrupt(f"{intent[:12]}: the journal is empty (it is published with its first event)")
        if not raw.endswith(b"\n"):
            raise _Torn(f"{intent[:12]}: last line is torn (no newline)")
        out, prev, state = [], None, None
        for n, line in enumerate(raw[:-1].split(b"\n")):
            try:
                ev = _parse_event(line)
            except ValueError as exc:
                raise JournalCorrupt(f"{intent[:12]} line {n}: {_text(exc)}") from exc
            body = {k: v for k, v in ev.items() if k != "event_digest"}
            if ev["event_digest"] != digest(body):
                raise JournalCorrupt(f"{intent[:12]} line {n}: digest mismatch (edited)")
            if ev["prev_event_digest"] != prev or ev["seq"] != n or ev["from"] != state:
                raise JournalCorrupt(f"{intent[:12]} line {n}: chain broken (reordered, replayed or removed event)")
            if ev["schema"] != EVENT_SCHEMA or ev["intent"] != intent:
                raise JournalCorrupt(f"{intent[:12]} line {n}: event of schema {_text(ev['schema'])!r} for intent "
                                     f"{ev['intent'][:12]!r} (copied from another journal?)")
            why = _admit(intent, out, ev["to"], ev["actor"], ev["detail"], ev["attempt_id"])
            if not why and ev["command_digest"] != (out[0] if out else ev)["detail"]["command_digest"]:
                why = "it names another command than the reservation"
            if why:
                raise JournalCorrupt(f"{intent[:12]} line {n}: inadmissible event on disk: {_text(why)}")
            out.append(ev)
            prev, state = ev["event_digest"], ev["to"]
        return out

    def state(self, intent: str) -> str | None:
        evs = self.events(intent)
        return evs[-1]["to"] if evs else None

    def _event(self, intent: str, evs: list[dict[str, Any]], to: str, actor: str, detail: dict[str, Any],
               attempt_id: str | None) -> dict[str, Any]:
        state = evs[-1]["to"] if evs else None
        if to not in TRANSITIONS.get(state, frozenset()):
            raise IllegalTransition(f"{state} -> {to} is not a legal transition")
        first = evs[0]["detail"] if evs else detail
        body = {"schema": EVENT_SCHEMA, "intent": intent, "seq": len(evs), "from": state, "to": to,
                "attempt_id": attempt_id if attempt_id is not None else (evs[-1]["attempt_id"] if evs else None),
                "actor": actor, "contract_version": CONTRACT_VERSION, "command_digest": first.get("command_digest"),
                "prev_event_digest": evs[-1]["event_digest"] if evs else None, "at": _now(), "detail": detail}
        return dict(body, event_digest=digest(body))

    @contextmanager
    def lease(self, intent: str) -> Iterator[bool]:
        """True while the caller holds the intent's execution lease, False if a live submit() holds it. It never waits. It is an OS
        lock, so it ends with its holder, and that is how a crashed dispatch is told from a running one (review F2).
        Limits: if the executor forked a child and its own process then died, the child keeps the lease until it exits; and a
        file system without working locks gives no protection. Both leave accept_receipt() as the second barrier."""
        path = self.path(intent)
        fd = os.open(path.with_name(path.name + ".lease"), os.O_CREAT | os.O_RDWR, 0o600)
        try:
            mine = _os_lock(fd, wait=False)
            try:
                yield mine
            finally:
                if mine:
                    _os_unlock(fd)
        finally:
            os.close(fd)

    def reserve(self, domain: str, principal: str, key: str, command: Any, actor: str) -> tuple[str, bool]:
        """(intent, created). created is True for exactly one caller per intent, ever. The first event is written to a temporary
        file and renamed into place, so a reservation never exists without its first event, and no second caller can mistake a
        half-made one for an abandoned one and claim the key for a different command. The rename cannot overwrite a journal,
        because every reserver holds the lock. (It was os.link, which Android denies to apps: addendum 2, N3.)"""
        intent = self.intent_id(domain, principal, key)
        cdig = digest(command)
        path = self.path(intent)
        with _Locked(path):
            created = not path.exists()
            if created:
                ev = self._event(intent, [], RESERVED, actor,
                                 {"domain": domain, "principal": principal, "command_digest": cdig}, None)
                self._publish(path, self._line(ev))
            elif self._read(intent)[0]["detail"]["command_digest"] != cdig:
                raise ConflictingIntent("the intent is already reserved for another command")
            # Also for a journal that is already there: its publisher may have died before this step.
            _fsync_dir(self.dir)
        if created:
            self.fault("after_reserve_publish")
        return intent, created

    def _publish(self, path: Path, line: bytes) -> None:
        tmp = path.with_name(f".{path.name}.tmp-{os.getpid()}-{secrets.token_hex(4)}")
        try:
            with open(tmp, "wb") as fh:
                fh.write(line)
                fh.flush()
                os.fsync(fh.fileno())
            self.fault("before_reserve_publish")
            os.replace(tmp, path)
        finally:
            if tmp.exists():
                tmp.unlink()

    @staticmethod
    def _line(ev: dict[str, Any]) -> bytes:
        """The bytes to write, after reading them back with the reader's own rules: nothing is written that it would refuse."""
        line = _canon(ev)
        try:
            _parse_event(line)
        except ValueError as exc:
            raise IllegalTransition(f"the event cannot be recorded: {_text(exc)}") from exc
        return line + b"\n"

    def append(self, intent: str, to: str, actor: str, detail: dict[str, Any] | None = None,
               attempt_id: str | None = None) -> dict[str, Any]:
        detail = dict(detail or {})
        if to == RESERVED or not self.path(intent).exists():
            raise IllegalTransition("only reserve() creates a journal; append() needs an existing reservation")
        with _Locked(self.path(intent)):
            evs = self._read(intent)
            why = _admit(intent, evs, to, actor, detail,
                         attempt_id if attempt_id is not None else (evs[-1]["attempt_id"] if evs else None))
            if why:
                raise IllegalTransition(why)
            if to == ATTESTED:
                self._check_attestation(evs, detail)
            ev = self._event(intent, evs, to, actor, detail, attempt_id)
            line = self._line(ev)
            self.fault(f"before_append:{to}")
            with open(self.path(intent), "ab") as fh:
                fh.write(line)
                fh.flush()
                os.fsync(fh.fileno())
            self.fault(f"after_append:{to}")
            return ev

    def _check_attestation(self, evs: list[dict[str, Any]], detail: dict[str, Any]) -> None:
        if self.verify is None:
            raise IllegalTransition("EFFECT_ATTESTED needs a receipt verifier; none is configured")
        ctx = next((e["detail"].get("context") for e in reversed(evs) if e["to"] == DISPATCHED), None)
        receipt = detail.get("receipt")
        if ctx is None or receipt is None:
            raise IllegalTransition("EFFECT_ATTESTED needs a receipt and a dispatched attempt to bind it to")
        attested, reasons = _judge(self.verify, receipt, ctx)
        if not attested:
            raise IllegalTransition(f"EFFECT_ATTESTED refused: receipt does not attest this attempt: {reasons}")

    def intents(self) -> list[str]:
        return sorted(p.stem for p in self.dir.glob("*.jsonl") if INTENT.fullmatch(p.stem))


class ExecutionCoordinator:
    """reserve -> decide -> durable DISPATCHED -> execute -> receipt -> (observe). Never re-dispatches an intent that has
    reached DISPATCHED in its current attempt; recovery moves such an intent to EFFECT_UNCONFIRMED instead.

    decide(command) -> (decision, reasons); executor.execute(command, context) -> receipt dict or None (may raise);
    verify(receipt, expected) -> (attested, status, reasons); observer(command, context) -> True | False | None.

    After the executor has been called, submit() returns a state. It raises only if the receipt could not be judged at all
    (SignatureUnavailable: call recover() later), if the observer raises, or if the journal cannot be written. An executor that
    never returns keeps its intent leased: nothing recovers it until its process ends."""

    def __init__(self, journal: ExecutionJournal, *, decide: Callable, executor: Any, verify: Callable,
                 observer: Callable | None = None, actor: str = "coordinator", policy_version: str = "unversioned",
                 observer_id: str = "observer:independent",
                 fault: Callable[[str], None] | None = None) -> None:
        self.j, self.decide, self.executor, self.verify = journal, decide, executor, verify
        self.observer, self.actor, self.policy_version, self.observer_id = observer, actor, policy_version, observer_id
        self.fault = fault or journal.fault
        if self.j.verify is None:
            self.j.verify = verify

    def _context(self, intent: str, attempt: str, command: Any, authorization_digest: str) -> dict[str, str]:
        return {"record_id": intent, "attempt_id": attempt, "command_digest": digest(command),
                "authorization_digest": authorization_digest}

    def submit(self, domain: str, principal: str, key: str, command: Any, authorization_digest: str, *,
               authorization: Any = None, settle: Callable[[str], None] | None = None) -> str:
        """The intent's state after this submission. If another submit() is working on the intent, its current state, and nothing
        is done: DISPATCHED then means that the executor is running.

        X9: `authorization` is the record that the digest names. It is kept in the AUTHORIZED event, so that a dispatch can still be
        described after a crash. settle(intent) runs before the lease ends, however the submission ended, and never while another
        submit() holds the lease."""
        frozen = _canon(command)  # what is reserved is what is decided, executed and observed (addendum 2, N1)
        if _canon(json.loads(frozen)) != frozen:
            raise ValueError("the command has no single canonical JSON form")
        intent, _ = self.j.reserve(domain, principal, key, json.loads(frozen), self.actor)
        return self._leased(intent, lambda: self._submit(intent, frozen, authorization_digest, authorization), settle)

    def _leased(self, intent: str, work: Callable[[], str], settle: Callable[[str], None] | None) -> str | None:
        with self.j.lease(intent) as mine:
            if not mine:
                return self.j.state(intent)
            try:
                return work()
            finally:
                if settle is not None:
                    settle(intent)

    def _submit(self, intent: str, frozen: bytes, authorization_digest: str, authorization: Any = None) -> str:
        state = self.j.state(intent)
        if state in (DISPATCHED, ACKNOWLEDGED):
            return self._recover(intent)
        if state not in (RESERVED, DEFERRED, AUTHORIZED, NO_EFFECT):
            return state  # REFUSED, uncertain or terminal: nothing is dispatched
        decision, reasons = self._decide(frozen)
        attempt = secrets.token_hex(8)
        to = {"ALLOW": AUTHORIZED, "DEFER": DEFERRED}.get(decision, REFUSED)
        self.j.append(intent, to, self.actor, {"decision": decision, "reasons": reasons,
                                               "policy_version": self.policy_version,
                                               "authorization_digest": authorization_digest,
                                               **({} if authorization is None else {"authorization": authorization})},
                      attempt_id=attempt if to == AUTHORIZED else None)
        if to != AUTHORIZED:
            return to
        self.fault("after_authorize")
        ctx = self._context(intent, attempt, json.loads(frozen), authorization_digest)
        self.j.append(intent, DISPATCHED, self.actor, {"context": ctx})  # write-ahead: durable before the executor runs
        self.fault("before_execute")
        try:
            returned = self.executor.execute(json.loads(frozen), dict(ctx))
        except Exception as exc:  # a failure report is not evidence that nothing happened
            return self._unconfirmed(intent, {"why": f"executor raised {_describe(exc)}"})
        self.fault("after_execute")
        if returned is None:
            return self._unconfirmed(intent, {"why": "no receipt"})
        receipt, why = _recordable(returned)
        if why:
            return self._unconfirmed(intent, {"why": why})
        try:
            self.j.append(intent, ACKNOWLEDGED, self.actor, {"receipt": receipt})
        except IllegalTransition:  # someone moved the intent under the running executor: do not lose the receipt (F2)
            return self.accept_receipt(intent, receipt)
        self.fault("after_ack")
        state = self._attest(intent, receipt, ctx)
        self.fault("after_attest")
        return self._observe(intent, json.loads(frozen), ctx, state)

    def _decide(self, frozen: bytes) -> tuple[Any, list[Any]]:
        """The policy's decision about the reserved command. An ALLOW from a policy that changed its copy is about another command
        (say, a smaller amount), so nothing is dispatched on it."""
        command = json.loads(frozen)
        decision, reasons = self.decide(command)
        if decision == "ALLOW":
            try:
                changed = _canon(command) != frozen
            except (TypeError, ValueError):
                changed = True
            if changed:
                return "DEFER", [*reasons, "the policy changed the command it was asked about"]
        return decision, list(reasons)

    def _unconfirmed(self, intent: str, detail: dict[str, Any]) -> str:
        self.j.append(intent, UNCONFIRMED, self.actor, detail)
        return UNCONFIRMED

    def _attest(self, intent: str, receipt: Any, ctx: dict[str, str]) -> str:
        attested, reasons = _judge(self.verify, receipt, ctx)
        if attested:
            try:
                self.j.append(intent, ATTESTED, self.actor, {"receipt": receipt})
                return ATTESTED
            except IllegalTransition as exc:  # the journal asks its own verifier again, and that one refused
                reasons = [_describe(exc)]
        return self._unconfirmed(intent, {"receipt_check": reasons})

    def _observe(self, intent: str, command: Any, ctx: dict[str, str], state: str) -> str:
        if self.observer is None:
            return state
        seen = self.observer(command, ctx)  # nothing reads ctx after this
        if seen is True:
            self.j.append(intent, CONFIRMED, self.observer_id, {"basis": "independent observer saw the effect"})
            return CONFIRMED
        if seen is False and state == ATTESTED:
            self.j.append(intent, DISPUTED, self.observer_id, {"basis": "receipt attests, independent observer saw no effect"})
            return DISPUTED
        return state  # not seen on an unconfirmed intent stays unconfirmed: the effect may still land

    def recover(self, intent: str, settle: Callable[[str], None] | None = None) -> str | None:
        """After a crash: DISPATCHED means the executor may have run; ACKNOWLEDGED has a receipt to check. While a submit() is
        working on the intent nothing has crashed: the current state is returned and nothing is written. settle: as in submit()."""
        if not self.j.path(intent).exists():
            return None
        return self._leased(intent, lambda: self._recover(intent), settle)

    def _recover(self, intent: str) -> str:
        evs = self.j.events(intent)
        state = evs[-1]["to"]
        if state == DISPATCHED:
            return self._unconfirmed(intent, {"why": "recovered after DISPATCHED: effect unknown"})
        if state == ACKNOWLEDGED:  # events() guarantees the receipt and the dispatched context (_admit)
            ctx = next(e["detail"]["context"] for e in reversed(evs) if e["to"] == DISPATCHED)
            return self._attest(intent, evs[-1]["detail"]["receipt"], ctx)
        return state

    def accept_receipt(self, intent: str, receipt: Any) -> str | None:
        """A receipt arriving late, duplicated or replayed; the intent's state afterwards. It is recorded only if that state was
        EFFECT_UNCONFIRMED. A receipt delivered while the dispatch is still running is not kept: DISPATCHED is returned, and it
        has to be delivered again. Never changes a terminal or confirmed state (I9). Raises ReceiptContradictsRecord if the
        receipt attests an attempt recorded as RECONCILED_NO_EFFECT and the journal did not already hold it: that used to be
        dropped without a word (review F2)."""
        evs = self.j.events(intent)
        state = evs[-1]["to"] if evs else None
        receipt, why = _recordable(receipt)
        if why:
            return state
        ctx = None
        for e in evs:
            if e["to"] == DISPATCHED:
                ctx = e["detail"]["context"]
            elif e["to"] == NO_EFFECT and _judge(self.verify, receipt, ctx)[0] and not any(
                    x["detail"].get("receipt") == receipt for x in evs):
                raise ReceiptContradictsRecord(f"attempt {ctx['attempt_id']} was recorded as RECONCILED_NO_EFFECT by "
                                               f"{e['actor']}, and a valid receipt now attests it")
        if state != UNCONFIRMED or not _judge(self.verify, receipt, ctx)[0]:
            return state
        try:
            self.j.append(intent, ATTESTED, self.actor, {"late_receipt": True, "receipt": receipt})
        except IllegalTransition:  # another receipt was faster
            return self.j.state(intent)
        return ATTESTED

    def reconcile_no_effect(self, intent: str, actor: str, basis: str) -> str:
        """A person (or an observer they trust) states that the effect did not happen. The only way back to a new attempt."""
        self.j.append(intent, NO_EFFECT, actor, {"basis": basis})
        return NO_EFFECT
