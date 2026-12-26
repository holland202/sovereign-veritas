#!/usr/bin/env python3
"""X9: the execution journal joined to EvidenceWorkflow (registration: docs/X9_PREREG.md, d945fc8, pushed before the join existed).

  python tools/x9_joined.py             the registered run. Exit 0 only on the recorded outcome
  python tools/x9_joined.py --sabotage  the joined code calls the executor BEFORE DISPATCHED is written: X9, J3 and J4 must be REFUTED, exit 1
  python tools/x9_joined.py --show N    what happened in the first N trials

Effects are counted from the target's own file, which only this harness reads. Receipts are signed with a named stand-in (an HMAC);
real ssh signatures are EX-1's subject. Needs os.fork (Linux, macOS). Stdlib only.
Exit: 0 as recorded | 1 a prediction refuted, or another outcome than the recorded one | 2 could not run, or INCONCLUSIVE
"""
import hashlib
import hmac
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import traceback
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.dont_write_bytecode = True

import sq1_sequence_fuzz as sq1  # noqa: E402  the trials, the faults, the simulated target and the client are SQ-1's own
from sovereign_veritas import workflow as wf_module  # noqa: E402
from sovereign_veritas.anchored_file_ledger import AnchoredFileLedger  # noqa: E402
from sovereign_veritas.capability import Capability  # noqa: E402
from sovereign_veritas.evidence import EvidenceRecord, LedgerSink, canonical_json  # noqa: E402
from sovereign_veritas.execution import CONTEXT_KEYS, ExecutionCoordinator, ExecutionJournal, JournalCorrupt  # noqa: E402
from sovereign_veritas.file_ledger import FileLedger  # noqa: E402
from sovereign_veritas.idempotency import FileReservations, ReservationRefused  # noqa: E402
from sovereign_veritas.interfaces.contracts import ActionProposal, Prediction  # noqa: E402
from sovereign_veritas.package import build_package, write_package  # noqa: E402
from sovereign_veritas.runtime import RuntimeState  # noqa: E402

SABOTAGE = "--sabotage" in sys.argv
REFUTED = ("J4 at least one gap before it",)  # my error in the registration: a retry repairs its own intent, so no gap is left to see
RECORDED = "4ee4dcd78da18b0a79c9736a314516cf9a0d2f0fb0992e6dfa37202a46ddfc71"  # results/x9/run_registered.txt, at d2115d4
STAND_IN_KEY = b"x9 stand-in, not a signature"
DIED = 137
ACTION = {"capability": "read_only", "requested": "read", "parameters": {"t": 1}}


class Mind:
    def observe(self):
        return "observation"

    def predict(self, observation):
        return Prediction(value="p", uncertainty=0.1, model_id="x9")

    def verify(self, observation, prediction):
        return {"status": "PASS"}


def sign(receipt):
    return hmac.new(STAND_IN_KEY, canonical_json(receipt).encode("utf-8"), "sha256").hexdigest()


def receipt_for(context):
    receipt = {"schema": "stand-in", "effect_result": "ATTESTED", **{k: context[k] for k in CONTEXT_KEYS}}
    return {**receipt, "signature": sign(receipt)}


def verify_stand_in(receipt, expected):
    body = {k: v for k, v in receipt.items() if k != "signature"}
    ok = receipt.get("signature") == sign(body) and all(body.get(k) == expected[k] for k in CONTEXT_KEYS)
    return ok, "ATTESTED" if ok else "BAD", [] if ok else ["stand-in signature or binding"]


class Fault:
    """One planned fault: at `point`, leave a mark, then die (kill) or raise a storage error (storage), once."""

    def __init__(self, d, point=None, kind="kill"):
        self.mark, self.point, self.kind = os.path.join(d, "fired"), point, kind

    def __call__(self, point):
        if point == self.point:
            self.point = None
            with open(self.mark, "a", encoding="utf-8") as fh:
                fh.write(point + "\n")
            if self.kind == "kill":
                os._exit(DIED)
            raise OSError(28, f"injected storage failure at {point}")


class Ordinary:
    """An executor that is not told its attempt. The target logs the client's attempt number."""

    def __init__(self, target, attempt, fault):
        self.target, self.attempt, self.fault = target, attempt, fault

    def execute(self, action):
        self.fault("executor:before")
        self.target.apply(self.attempt)
        self.fault("executor:after")
        return {"ok": True}


class Receipted(Ordinary):
    def execute_attempt(self, action, context):
        return self.execute(action), receipt_for(context)


class Sink(LedgerSink):
    def __init__(self, ledger, fault):
        super().__init__(ledger)
        self.fault = fault

    def record(self, record):
        self.fault("ledger:before")
        out = super().record(record)
        self.fault("ledger:after")
        return out


def paths(d):
    return os.path.join(d, "journal"), os.path.join(d, "ledger.jsonl"), sq1.Target(os.path.join(d, "target"))


def joined(d, attempt=0, fault=None, executor=Ordinary, ledger=FileLedger, sink=None):
    """A workflow with journal and ledger in `d`, built from disk as a new process would build it."""
    journal, ledger_path, target = paths(d)
    fault = fault or Fault(d)
    return wf_module.EvidenceWorkflow(
        sensor=Mind(), predictor=Mind(), verifier=Mind(), executor=executor(target, attempt, fault) if isinstance(executor, type) else executor,
        evidence_sink=sink or Sink(ledger(ledger_path), fault), journal=ExecutionJournal(journal, fault=fault, verify=verify_stand_in))


def submit(workflow, record_id, key="K", attempt=0):
    return workflow.run(record_id=record_id, input_digest="x9", capability=Capability("read_only", True, ("fresh",)),
                        runtime=RuntimeState(platform="probe", python_version="0"), action=ActionProposal(**ACTION),
                        metadata={"fresh": True, "attempt": attempt}, idempotency_key=key)


def attempt_of(event):
    return event["detail"]["authorization"]["metadata"]["attempt"]


def facts(d, ledger=FileLedger):
    """What the three independent files say, read after the fact."""
    journal_dir, ledger_path, target = paths(d)
    journal = ExecutionJournal(journal_dir)
    dispatched, client_attempt = [], {}
    for intent in journal.intents():
        for event in journal.events(intent):  # raises if the chain is broken
            if event["to"] == "AUTHORIZED":
                client_attempt[event["attempt_id"]] = attempt_of(event)
            if event["to"] == "DISPATCHED":
                dispatched.append(event["attempt_id"])
    records = [r.to_dict() for r in ledger(ledger_path).all()]  # verifies the chain
    noted = Counter((r["metadata"].get("execution_journal") or {}).get("attempt_id") for r in records)
    effects = target.attempts()
    return {"effects": len(effects), "named": all(a in {client_attempt[x] for x in dispatched} for a in effects),
            "one_record_each": all(noted[x] == 1 for x in dispatched) and set(noted) <= set(dispatched),
            "status": [r["metadata"].get("execution_status") for r in records],
            "unrecorded": sum(a not in {r["metadata"]["attempt"] for r in records} for a in effects)}


def in_child(work):
    """Run work() in a forked process; its exit code, or DIED."""
    pid = os.fork()
    if pid == 0:
        code = 99
        try:
            code = work() or 0
        except BaseException as exc:  # noqa: BLE001
            print(f"HARNESS ERROR in a child: {exc!r}", file=sys.stderr, flush=True)
        os._exit(code)
    return os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1])


# ---- SQ-1's 400 trials with the journal, and with the rival ----------------------------------------------------------------------
class JournalFault:
    """SQ-1's faults, at the matching points of the journal: B1 inside the reservation, B4 inside the write of the outcome."""
    AT = {"before_reserve_publish": "B1", "before_append:EFFECT_UNCONFIRMED": "B4"}

    def __init__(self, ctl):
        self.ctl = ctl

    def __call__(self, point):
        if point in self.AT:
            self.ctl.die_at(self.AT[point])


class LedgerFirst(sq1.Executor):
    """The rival: a durable "dispatched" record before the effect, in the same ledger, with no change to the kernel."""

    def __init__(self, target, ctl, sink):
        super().__init__(target, ctl)
        self.sink = sink

    def execute(self, action):
        a = self.ctl.attempt
        LedgerSink.record(self.sink, EvidenceRecord(record_id=f"dispatched-{a}", input_digest="x9", action=dict(vars(action)), decision="ALLOW",
                                                    metadata={"phase": "dispatched", "attempt": a}))
        return super().execute(action)


def client(arm, trial, d, start):
    ctl = sq1.Ctl(os.path.join(d, "fired"))
    journal_dir, ledger_path, target = paths(d)
    sink = sq1.Sink(FileLedger(ledger_path), ctl)
    executor = LedgerFirst(target, ctl, sink) if arm == "RIVAL" else sq1.Executor(target, ctl)
    store = sq1.Store(FileReservations(os.path.join(d, "res")), ctl) if arm == "RIVAL" else None
    if store is None:
        workflow = wf_module.EvidenceWorkflow(sensor=Mind(), predictor=Mind(), verifier=Mind(), executor=executor, evidence_sink=sink,
                                              journal=ExecutionJournal(journal_dir, fault=JournalFault(ctl)))
    for a in range(start, 4):
        with open(os.path.join(d, "started"), "a", encoding="utf-8") as fh:
            fh.write(f"{a}\n")
        ctl.fault, ctl.attempt = trial["faults"][a], a
        ctl.die_at("B0")
        record_id = "r" if trial["same_id"] else f"r{a}"
        try:
            result = submit(workflow, record_id, attempt=a) if store is None else sq1.run_workflow(executor, sink, store, record_id, "K", a)
        except Exception as exc:  # noqa: BLE001
            outcome = sq1.classify(exc, trial["faults"][a])
        else:
            outcome = "executed" if result.executed else "UNEXPECTED no execution"
        with open(os.path.join(d, "outcomes"), "a", encoding="utf-8") as fh:
            fh.write(f"{a} {outcome}\n")
        if outcome == "executed":
            break
    return 0


def run_trial(arm, trial, d):
    os.makedirs(d)
    start = 0
    while start < 4:
        code = in_child(lambda: client(arm, trial, d, start))
        if code == 0:
            break
        if code != sq1.DIED:
            raise RuntimeError(f"child exited {code}")
        with open(os.path.join(d, "started"), encoding="utf-8") as fh:
            start = int(fh.read().split()[-1]) + 1
    path = os.path.join(d, "outcomes")
    outcomes = open(path, encoding="utf-8").read().splitlines() if os.path.exists(path) else []
    if arm == "RIVAL":
        records = [r.metadata for r in FileLedger(paths(d)[1]).all()]
        effects = paths(d)[2].attempts()
        finished = {m["attempt"] for m in records if "execution_status" in m}
        return {"n": len(effects), "unrecorded": sum(a not in {m["attempt"] for m in records} for a in effects),
                "no_outcome": sum(a not in finished for a in effects), "records": len(records), "outcomes": outcomes}
    os.makedirs(paths(d)[0], exist_ok=True)
    before = facts(d)
    recovered = joined(d).recover()
    after = facts(d)
    again = joined(d).recover()
    return {"n": after["effects"], "named": after["named"], "unrecorded_before": before["unrecorded"], "unrecorded_after": after["unrecorded"],
            "one_record_each": after["one_record_each"],
            "status": after["status"], "recovered": len(recovered), "again": len(again), "outcomes": outcomes}


def derived(trial):
    """J2, written down in the registration: nothing before DISPATCHED blocks the key, nothing after it runs again."""
    first = next(f for f in trial["faults"] if f not in ("B0", "B1"))
    return 0 if first in ("B2", "E1") else 1


# ---- J5: one fault at every point ----------------------------------------------------------------------------------------------------
BEFORE = ["before_reserve_publish", "after_reserve_publish", "before_append:AUTHORIZED", "after_append:AUTHORIZED", "after_authorize",
          "before_append:DISPATCHED"]  # the retry must run
BLOCKED = ["after_append:DISPATCHED", "before_execute", "executor:before"]  # dispatched, no effect: never dispatched again
DONE = ["executor:after", "after_execute", "ledger:before", "ledger:after"]
ORDINARY = ["before_append:EFFECT_UNCONFIRMED", "after_append:EFFECT_UNCONFIRMED"]
RECEIPT = ["before_append:EXECUTOR_ACKNOWLEDGED", "after_append:EXECUTOR_ACKNOWLEDGED", "after_ack", "before_append:EFFECT_ATTESTED",
           "after_append:EFFECT_ATTESTED", "after_attest"]


def sweep_case(d, point, kind, executor):
    os.makedirs(d)

    def first():
        try:
            submit(joined(d, 0, Fault(d, point, kind), executor), "r0")
        except (OSError, ValueError):
            return 3
        return 4

    code = in_child(first)
    fired = os.path.exists(os.path.join(d, "fired"))
    before = paths(d)[2].attempts()
    os.makedirs(paths(d)[0], exist_ok=True)
    retries = []
    for n in (1, 2):
        try:
            retries.append("ran" if submit(joined(d, n, executor=executor), f"r{n}", attempt=n).executed else "?")
        except ReservationRefused:
            retries.append("refused")
    joined(d, executor=executor).recover()
    seen = facts(d)
    ran = point in BEFORE
    ok = (fired and code == (DIED if kind == "kill" else 3) and seen["effects"] == (0 if point in BLOCKED else 1) and seen["named"]
          and seen["one_record_each"] and retries == (["ran", "refused"] if ran else ["refused", "refused"]) and len(before) == (point not in BEFORE + BLOCKED))
    return [point, kind, executor.__name__, fired, seen["effects"], retries, seen["status"], ok]


# ---- the single questions ----------------------------------------------------------------------------------------------------------------
def x3_cases(tmp):
    """X9, verbatim. The baseline is EX-1's own function; the joined cases die at the same two places."""
    import ex1_campaign
    base = [ex1_campaign.baseline_workflow(tmp, c) for c in ("after_execute", "after_complete")]
    out = []
    for name, point in (("after_execute", "executor:after"), ("after_complete", "after_append:EFFECT_UNCONFIRMED")):
        d = os.path.join(tmp, "x3-" + name)
        os.makedirs(d)
        code = in_child(lambda: submit(joined(d, 0, Fault(d, point)), "r0") and 4)
        seen = facts(d)
        out.append([name, code, seen["effects"], seen["named"]])
    return [[b["crash_at"], b["effects"], b["ledger_records"]] for b in base], out


def wait_for(path, seconds=20):
    end = time.monotonic() + seconds
    while not os.path.exists(path):
        if time.monotonic() > end:
            raise RuntimeError(f"INCONCLUSIVE: {path} never appeared")
        time.sleep(0.005)


class Pausing:
    """Stops at `point` until the file `go` exists, and leaves a mark that it got there."""

    def __init__(self, d, point):
        self.d, self.point = d, point

    def __call__(self, point):
        if point == self.point:
            open(os.path.join(self.d, "there"), "w").close()
            wait_for(os.path.join(self.d, "go"))


def lease_rule(tmp, point, then):
    """J6: recover() from another process while a run is stopped at `point`; the run then goes on, or is killed there."""
    d = os.path.join(tmp, f"lease-{point.replace(':', '-')}-{then}")
    os.makedirs(d)
    pid = os.fork()
    if pid == 0:
        try:
            submit(joined(d, 0, Pausing(d, point), ledger=AnchoredFileLedger), "r0")
            os._exit(0)
        finally:
            os._exit(98)
    wait_for(os.path.join(d, "there"))
    during = len(joined(d, ledger=AnchoredFileLedger).recover())
    records_during = len(AnchoredFileLedger(paths(d)[1]).all())
    if then == "kill":
        os.kill(pid, signal.SIGKILL)
    else:
        open(os.path.join(d, "go"), "w").close()
    code = os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1])
    afterwards = len(joined(d, ledger=AnchoredFileLedger).recover())
    seen = facts(d, AnchoredFileLedger)
    return [point, then, during, records_during, code, afterwards, seen["effects"], seen["status"]]


def race(tmp, rounds=25, workers=4):
    """J7: the workers wait for one file, then all submit the same key."""
    out = []
    for r in range(rounds):
        d = os.path.join(tmp, f"race{r}")
        os.makedirs(d)
        pids = []
        for w in range(workers):
            pid = os.fork()
            if pid == 0:
                code = 97
                try:
                    workflow = joined(d, w, ledger=AnchoredFileLedger)
                    open(os.path.join(d, f"ready{w}"), "w").close()
                    wait_for(os.path.join(d, "start"))
                    try:
                        code = 0 if submit(workflow, f"r{w}", attempt=w).executed else 96
                    except ReservationRefused:
                        code = 1
                finally:
                    os._exit(code)
            pids.append(pid)
        for w in range(workers):
            wait_for(os.path.join(d, f"ready{w}"))
        open(os.path.join(d, "start"), "w").close()
        codes = sorted(os.waitstatus_to_exitcode(os.waitpid(p, 0)[1]) for p in pids)
        seen = facts(d, AnchoredFileLedger)
        out.append([codes, seen["effects"], len(seen["status"]), seen["one_record_each"]])
    return out


def cut_back(tmp, executor):
    """J8: a finished journal cut to each shorter length, 0 meaning that the file is deleted; "empty" is a file of 0 bytes."""
    out = []
    finished = 5 if executor is Receipted else 4
    for keep in [*range(finished - 1, 0, -1), 0, "empty"]:
        d = os.path.join(tmp, f"cut-{executor.__name__}-{keep}")
        os.makedirs(d)
        submit(joined(d, 0, executor=executor), "r0")
        [journal] = [os.path.join(paths(d)[0], f) for f in os.listdir(paths(d)[0]) if f.endswith(".jsonl")]
        lines = open(journal, "rb").read().splitlines(keepends=True)
        if keep == 0:
            os.unlink(journal)
        else:
            with open(journal, "wb") as fh:
                fh.write(b"" if keep == "empty" else b"".join(lines[:keep]))
        try:
            submit(joined(d, 1, executor=executor), "r1")
            retry = "ran"
        except JournalCorrupt:
            retry = "refused"
        try:
            joined(d).recover()
            told = "silent"
        except JournalCorrupt:
            told = "reported"
        effects = len(paths(d)[2].attempts())
        alone = []  # the control: the coordinator without the ledger's memory, on the same kind of cut
        journal2 = ExecutionJournal(os.path.join(d, "alone"), verify=verify_stand_in)

        class Count:
            def execute(self, command, context):
                alone.append(1)

        coordinator = ExecutionCoordinator(journal2, decide=lambda c: ("ALLOW", []), executor=Count(), verify=verify_stand_in)
        coordinator.submit("d", "p", "K", ACTION, "sha256:a")
        path = journal2.path(journal2.intents()[0])
        lines = path.read_bytes().splitlines(keepends=True)
        if keep == 0:
            path.unlink()
        else:
            path.write_bytes(b"" if keep == "empty" else b"".join(lines[:keep]))
        try:
            coordinator.submit("d", "p", "K", ACTION, "sha256:a")
        except JournalCorrupt:
            pass
        out.append([keep, len(lines), retry, told, effects, len(alone)])
    return out


def both_cut(tmp):
    """A stated limit, shown: cut the journal and the ledger back together, and the intent runs again."""
    d = os.path.join(tmp, "both")
    os.makedirs(d)
    submit(joined(d), "r0")
    for f in os.listdir(paths(d)[0]):
        os.unlink(os.path.join(paths(d)[0], f))
    os.unlink(paths(d)[1])
    submit(joined(d, 1), "r1")
    return len(paths(d)[2].attempts())


def same_record_id(tmp):
    """J9: two keys, one record id; the first run dies after its effect."""
    d = os.path.join(tmp, "same-id")
    os.makedirs(d)
    in_child(lambda: submit(joined(d, 0, Fault(d, "executor:after")), "r", "K1") and 4)
    submit(joined(d, 1), "r", "K2", attempt=1)
    joined(d).recover()
    ids = [r.record_id for r in FileLedger(paths(d)[1]).all()]
    return [len(paths(d)[2].attempts()), len(ids), sorted(i.split("#")[0] for i in ids), sum("#" in i for i in ids), facts(d)["one_record_each"]]


def torn_ledger(tmp):
    """J10: the process dies in the middle of writing its ledger line."""
    d = os.path.join(tmp, "torn")
    os.makedirs(d)
    ledger_path = paths(d)[1]

    class Torn(LedgerSink):
        def record(self, record):
            with open(ledger_path, "a", encoding="utf-8") as fh:
                fh.write('{"record":{"record_id":"r0","inp')
            os._exit(DIED)

    code = in_child(lambda: submit(joined(d, sink=Torn(FileLedger(ledger_path))), "r0") and 4)
    try:
        joined(d)
        opened = "opened"
    except ValueError:
        opened = "refused"
    with open(ledger_path, "r+b") as fh:  # the person: keep complete lines only
        data = fh.read()
        fh.truncate(data.rfind(b"\n") + 1)
    recovered = len(joined(d).recover())
    seen = facts(d)
    return [code, opened, recovered, seen["effects"], seen["status"], seen["one_record_each"]]


def package_verdict(tmp):
    """J12: the verifier's exit code and verdict line for a package from a run without a journal, and with one."""
    art = b"x9 artifact"
    sha = hashlib.sha256(art).hexdigest()
    out = []
    for name in ("legacy", "journal"):
        d = os.path.join(tmp, "package-" + name)
        os.makedirs(d)
        target = paths(d)[2]
        extra = {"journal": ExecutionJournal(paths(d)[0])} if name == "journal" else {}
        measured = Mind()
        measured.predict = lambda observation: Prediction(value={"output_sha256": "x"}, uncertainty=0.1, model_id="x9")  # what the verifier binds
        workflow = wf_module.EvidenceWorkflow(sensor=Mind(), predictor=measured, verifier=Mind(), executor=Ordinary(target, 0, Fault(d)),
                                              evidence_sink=LedgerSink(FileLedger(paths(d)[1])), **extra)
        capability, runtime = Capability("read_only", True, ("fresh",)), RuntimeState(platform="probe", python_version="0")
        workflow.run(record_id="r0", input_digest=sha, capability=capability, runtime=runtime, action=ActionProposal(**ACTION),
                     metadata={"fresh": True}, idempotency_key="K" if extra else None)
        chain = FileLedger(paths(d)[1]).all()
        package = build_package(artifact=art, artifact_name="x9", chain=chain, capability=capability, runtime=runtime,
                                measurement={"artifact_sha256": sha, "kind": "x9", "output_sha256": "x"})
        path = write_package(package, d)
        p = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "verify_package.py"), path, "--allow-recorded-only"],
                           capture_output=True, text=True)
        verdict = next((line for line in reversed(p.stdout.splitlines()) if line.startswith("VERDICT")), p.stdout[-200:] + p.stderr[-200:])
        out.append([name, p.returncode, verdict.split("  ")[1].split(" ")[0] if "  " in verdict else verdict, "execution_journal" in chain[-1].metadata])
    return out


def fsyncs(tmp):
    """J13: fsync calls of one successful run, counted after everything has been opened."""
    out, real = {}, os.fsync
    for name in ("no key", "file store", "journal", "journal with a receipt", "rival"):
        d = os.path.join(tmp, "fsync-" + name.replace(" ", "-"))
        os.makedirs(d)
        _, ledger_path, target = paths(d)
        ctl = sq1.Ctl(os.path.join(d, "fired"))
        if name.startswith("journal"):
            workflow = joined(d, executor=Receipted if "receipt" in name else Ordinary)
            run = lambda: submit(workflow, "r0")  # noqa: E731
        else:
            sink = sq1.Sink(FileLedger(ledger_path), ctl)
            store = None if name == "no key" else FileReservations(os.path.join(d, "res"))
            executor = LedgerFirst(target, ctl, sink) if name == "rival" else sq1.Executor(target, ctl)
            run = lambda: sq1.run_workflow(executor, sink, store, "r0", None if store is None else "K")  # noqa: E731
        calls = []
        os.fsync = lambda fd: (calls.append(1), real(fd))[1]
        t0 = time.perf_counter()
        try:
            assert run().executed
        finally:
            os.fsync = real
        out[name] = [len(calls), round((time.perf_counter() - t0) * 1000, 1)]
    return out


def sabotage():
    """The executor is called before DISPATCHED is durable, which is the order of the workflow without a journal."""
    real_append, real_execute, real_init = ExecutionJournal.append, wf_module._Dispatch.execute, wf_module._Dispatch.__init__
    live = []

    def init(self, executor):
        real_init(self, executor)
        self.early = None
        live.append(self)

    def early(call, command, context):
        try:
            receipt = real_execute(call, command, context)
            return lambda: receipt
        except Exception as exc:  # noqa: BLE001
            def again(exc=exc):
                raise exc
            return again

    def append(self, intent, to, actor, detail=None, attempt_id=None):
        stored = self.events(intent)[-1]["detail"].get("authorization") if to == "DISPATCHED" else None
        if stored is not None:  # the joined code, not the coordinator on its own
            live[-1].early = early(live[-1], stored["action"], detail["context"])
        return real_append(self, intent, to, actor, detail, attempt_id)

    wf_module._Dispatch.__init__ = init
    wf_module._Dispatch.execute = lambda self, command, context: self.early()
    ExecutionJournal.append = append


def main():
    if not hasattr(os, "fork"):
        print("NOT RUN: needs os.fork")
        return 2
    if SABOTAGE:
        sabotage()
    with open(os.path.join(ROOT, "results", "sq1", "amendment1", "independent_model", "trial_inputs.json"), encoding="utf-8") as fh:
        trials = json.load(fh)
    assert trials == [{"seed": s, **sq1.draw(s)} for s in range(1, 401)]
    with tempfile.TemporaryDirectory(prefix="x9-") as tmp:
        if "--show" in sys.argv:
            for i in range(int(sys.argv[sys.argv.index("--show") + 1])):
                print(trials[i], "->", run_trial("JOURNAL", trials[i], os.path.join(tmp, str(i))))
            return 2
        rows = [run_trial("JOURNAL", t, os.path.join(tmp, f"j{i}")) for i, t in enumerate(trials)]
        rival = [run_trial("RIVAL", t, os.path.join(tmp, f"v{i}")) for i, t in enumerate(trials)]
        base, crashed = x3_cases(tmp)
        points = [(p, Ordinary) for p in BEFORE + BLOCKED + DONE + ORDINARY] + [(p, Receipted) for p in BEFORE + BLOCKED + DONE + RECEIPT]
        swept = [sweep_case(os.path.join(tmp, f"s{i}-{k}"), p, k, ex) for i, (p, ex) in enumerate(points) for k in ("kill", "storage")]
        lease = [lease_rule(tmp, p, then) for p in ("executor:after", "ledger:before") for then in ("go on", "kill")] if not SABOTAGE else []
        raced = race(tmp)
        cuts = {ex.__name__: cut_back(tmp, ex) for ex in (Ordinary, Receipted)}
        both, same_id, torn, packages, sync = both_cut(tmp), same_record_id(tmp), torn_ledger(tmp), package_verdict(tmp), fsyncs(tmp)

    n = Counter(r["n"] for r in rows)
    said = Counter(o.split(" ", 1)[1] for r in rows for o in r["outcomes"])
    print(f"X9 | {'SABOTAGE (executor before DISPATCHED)' if SABOTAGE else 'registered run'} | python {sys.version.split()[0]}")
    print(f"  X3's crash cases, no journal: {base}")
    print(f"  X3's crash cases, joined [place, exit, effects, named]: {crashed}")
    print(f"  400 trials with the journal: effects {dict(sorted(n.items()))}; not named {sum(not r['named'] for r in rows)}; an effect without a ledger "
          f"record before recover() {sum(r['unrecorded_before'] > 0 for r in rows)}; after it {sum(r['unrecorded_after'] > 0 for r in rows)}; not exactly one record "
          f"each after it {sum(not r['one_record_each'] for r in rows)}; records written by recover() {sum(r['recovered'] for r in rows)}, by a second one "
          f"{sum(r['again'] for r in rows)}")
    print(f"  what the client was told: {dict(sorted(said.items()))}")
    rn = Counter(r["n"] for r in rival)
    print(f"  400 trials with the rival (ledger first): effects {dict(sorted(rn.items()))}; an effect without any record "
          f"{sum(r['unrecorded'] > 0 for r in rival)}; an effect without an outcome record {sum(r['no_outcome'] > 0 for r in rival)}")
    bad = [s for s in swept if not s[-1]]
    print(f"  sweep: {len({p for p, _ in points})} points, {len(swept)} cases, faults fired {sum(s[3] for s in swept)}, failed {len(bad)}")
    for s in bad[:6]:
        print(f"    {s}")
    for row in lease:
        print(f"  lease rule [stopped at, then, written during, records during, exit, written after, effects, status]: {row}")
    print(f"  race: {len(raced)} rounds of 4 processes; outcomes {dict(Counter(map(str, raced)))}")
    for name, c in cuts.items():
        print(f"  cut back, {name} [kept, of, retry, recover(), effects, the coordinator alone ran]: {c}")
    print(f"  both cut back together: {both} effects (a stated limit)")
    print(f"  two keys, one record id [effects, records, ids, renamed, one each]: {same_id}")
    print(f"  torn ledger line [exit, reopening, recovered, effects, status, one each]: {torn}")
    print(f"  packages: {packages}")
    print("  fsync calls and ms, one successful run: " + "; ".join(f"{k} {v[0]} ({v[1]} ms)" for k, v in sync.items()))

    unexpected = sum(v for k, v in said.items() if k.startswith("UNEXPECTED")) + sum("UNEXPECTED" in o for r in rival for o in r["outcomes"])
    held = {
        "X9": all(code == DIED and effects and named for _, code, effects, named in crashed) and [b[1:] for b in base] == [[1, 0], [1, 0]],
        "J1": all(r["n"] <= 1 for r in rows),
        "J2": [r["n"] for r in rows] == [derived(t) for t in trials] and dict(n) == {0: 106, 1: 294},
        "J3": all(r["named"] for r in rows),
        "J4 one record each after recover()": all(r["one_record_each"] and r["again"] == 0 for r in rows),
        "J4 at least one gap before it": any(r["unrecorded_before"] for r in rows),
        "added: no effect without a ledger record": not any(r["unrecorded_after"] for r in rows),  # J4 is blind to an undispatched effect
        "J5": not bad and len({p for p, _ in points}) >= 20,
        "J6": [r[2:] for r in lease] == [[0, 0, 0, 0, 1, ["SUCCEEDED"]], [0, 0, -9, 1, 1, ["UNKNOWN"]]] * 2,
        "J7": raced == [[[0, 1, 1, 1], 1, 1, True]] * 25,
        "J8": all(c[2] == "refused" and c[3] == "reported" and c[4] == 1 for x in cuts.values() for c in x) and any(c[5] == 2 for x in cuts.values() for c in x),
        "J9": same_id == [2, 2, ["r", "r"], 1, True],
        "J10": torn == [DIED, "refused", 1, 1, ["UNKNOWN"], True],
        "J12": [p[1:] for p in packages] == [[0, "CONSISTENT", False], [0, "CONSISTENT", True]],
        "J13": {k: v[0] for k, v in sync.items()} == {"no key": 1, "file store": 5, "journal": 6, "journal with a receipt": 7, "rival": 6},
        "rival": dict(rn) == {0: 130, 1: 270} and not any(r["unrecorded"] for r in rival) and sum(r["no_outcome"] > 0 for r in rival) == 160,
    }
    if SABOTAGE:
        del held["J6"]  # not run: a sabotaged executor would pause inside the harness's own early call
    for k, v in held.items():
        print(f"  {k:<42} {'HELD' if v else 'REFUTED'}")
    print(f"  J11 and J14 are separate: nr1_probe.py, sq1_sequence_fuzz.py --expect-fix, the test suite, x9_mutants.py")
    result = [rows, rival, base, crashed, swept, lease, raced, cuts, both, same_id, torn, packages, {k: v[0] for k, v in sync.items()}]
    digest = hashlib.sha256(json.dumps(result, sort_keys=True).encode()).hexdigest()
    print(f"UNEXPECTED EXCEPTIONS {unexpected}")
    print(f"VERDICT {sum(held.values())} of {len(held)} as registered")
    print(f"DIGEST {digest}")
    if not all(s[3] for s in swept):
        print("INCONCLUSIVE: a planned fault did not fire")
        return 2
    as_recorded = tuple(k for k, v in held.items() if not v) == REFUTED and digest == RECORDED
    print(f"RECORDED {'MATCH' if as_recorded else 'MISMATCH'}")
    return 0 if as_recorded and not unexpected else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:  # noqa: BLE001  a crash of this harness is not a refutation (the first --sabotage run exited 1 for that reason)
        traceback.print_exc()
        print("COULD NOT RUN: the harness failed")
        sys.exit(2)
