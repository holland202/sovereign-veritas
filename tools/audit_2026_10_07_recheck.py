#!/usr/bin/env python3
"""audit_2026_10_07_recheck.py - does each finding of the 2026-10-07 security audit still occur in a given checkout?

Registered in docs/SECURITY_AUDIT_2026-10-07_RECHECK_PREREG.md (A01-A23) before this file existed.

  python tools/audit_2026_10_07_recheck.py                    # this checkout, against the registered predictions
  python tools/audit_2026_10_07_recheck.py --repo DIR --audit-branch
                                                              # a checkout of 230f3e4, against what that branch fixed
Each row prints PRESENT (the audited behaviour was reproduced), ABSENT (the same attempt was refused or handled) or
COULD NOT RUN (a control failed, or something is missing here; never counted as either).
Exit: 0 every row as expected | 1 at least one row differs | 2 at least one row could not run

Everything runs in temporary directories with throwaway keys. Needs ssh-keygen and go for some rows; POSIX only.
"""
import argparse, copy, json, os, pathlib, re, shutil, subprocess, sys, tempfile, threading

sys.dont_write_bytecode = True
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"

ap = argparse.ArgumentParser()
ap.add_argument("--repo", default=str(pathlib.Path(__file__).resolve().parents[1]))
ap.add_argument("--audit-branch", action="store_true")
ap.add_argument("--only", help="comma-separated row ids")
args = ap.parse_args()
ROOT = pathlib.Path(args.repo).resolve()
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
VERIFY, CONSUMER = ROOT / "tools" / "verify_package.py", ROOT / "tools" / "consumer.py"

import test_package as tp  # noqa: E402
import sovereign_veritas  # noqa: E402
from sovereign_veritas import package as sv_package  # noqa: E402
from sovereign_veritas.anchored_file_ledger import AnchoredFileLedger  # noqa: E402
from sovereign_veritas.capability import Capability, CapabilityRegistry  # noqa: E402
from sovereign_veritas.evidence import Ledger, LedgerSink, canonical_json  # noqa: E402
from sovereign_veritas.governance import CapabilityGovernor  # noqa: E402
from sovereign_veritas.idempotency import FileReservations  # noqa: E402
from sovereign_veritas.interfaces.contracts import ActionProposal, Prediction  # noqa: E402
from sovereign_veritas.runtime import RuntimeState  # noqa: E402
from sovereign_veritas.workflow import EvidenceWorkflow  # noqa: E402

if ROOT not in pathlib.Path(sovereign_veritas.__file__).resolve().parents:
    sys.exit(f"COULD NOT RUN: imported {sovereign_veritas.__file__}, not the kernel in {ROOT}")

PRED_MAIN = dict.fromkeys((f"A{i:02d}" for i in range(1, 24)), "PRESENT")
PRED_MAIN.update({k: "ABSENT" for k in ("A06", "A08", "A15", "A20")})
# What the audit branch says it fixed. The rest it documented and left open, or fixed beside the audited behaviour.
PRED_AUDIT = dict.fromkeys(PRED_MAIN, "ABSENT")
PRED_AUDIT.update({k: "PRESENT" for k in ("A14", "A15", "A17", "A20", "A22", "A23")})


class CouldNotRun(Exception):
    pass


def control(ok, what):
    if not ok:
        raise CouldNotRun(f"control failed: {what}")


# ---- helpers ---------------------------------------------------------------------------------------------------------
class Parts:
    def observe(self):
        return b"x"

    def predict(self, o):
        return Prediction(value=1)

    def verify(self, o, p):
        return {"status": "PASS"}


class Executor:
    def __init__(self):
        self.effects = 0

    def execute(self, action):
        self.effects += 1
        return "done"


def workflow(sink, ex, **kw):
    p = Parts()
    return EvidenceWorkflow(sensor=p, predictor=p, verifier=p, executor=ex, evidence_sink=sink, **kw)


def run(wf, rid="r1", cap=None, name="pay"):
    return wf.run(record_id=rid, input_digest="d", capability=cap or Capability(name, authorized=True),
                  runtime=RuntimeState("x", "3"), action=ActionProposal(name, "pay", {"amount": 1}))


def registry_kw(reg):
    """The audit branch's fix is an optional constructor argument; use it where it exists."""
    import inspect
    has = "capability_registry" in inspect.signature(EvidenceWorkflow.__init__).parameters
    return {"capability_registry": reg} if has else {}


def cli(*a, **kw):
    return subprocess.run([sys.executable, *map(str, a)], capture_output=True, text=True, timeout=600, **kw)


def last(p):
    lines = (p.stdout + p.stderr).strip().splitlines()
    return f"exit {p.returncode}: {lines[-1][:170] if lines else '(no output)'}"


def verdict(p):
    line = next((l for l in p.stdout.splitlines() if l.startswith(("VERDICT", "COULD NOT LOOK"))), None)
    return f"exit {p.returncode}: {line[:170]}" if line else last(p)


def write(path, pkg):
    path.write_text(pkg if isinstance(pkg, str) else canonical_json(pkg), encoding="utf-8")
    return path


def witness_log(d, *pkgs):
    log = d / "w.log"
    digests = [json.loads(p.read_text(encoding="utf-8"))["package_sha256"] for p in pkgs]
    log.write_text("# sv witness log v0\n" + "".join(f"{i} {x}\n" for i, x in enumerate(digests, 1)), encoding="utf-8")
    return log


def need(tool):
    if shutil.which(tool) is None:
        raise CouldNotRun(f"{tool} is not installed here")


def keypair(d, name):
    need("ssh-keygen")
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", name, "-f", str(d / name)], check=True)
    return d / name, " ".join((d / (name + ".pub")).read_text().split()[:2])


def signed(d, principal="alice"):
    """(package, signature, allowed-signers file, key) made with a throwaway key listed under `principal`."""
    key, pub = keypair(d, "k")
    pkg = write(d / "pkg.json", tp.make())
    subprocess.run(["ssh-keygen", "-Y", "sign", "-f", str(key), "-n", "sv-package", str(pkg)], check=True,
                   capture_output=True)
    signers = d / "signers"
    signers.write_text(f'{principal} namespaces="sv-package" {pub}\n')
    return pkg, d / "pkg.json.sig", signers, key


def consumer_args(pkg, sig, signers, log, state):
    return ["accept", pkg, "--witness-log", log, "--state", state, "--signature", sig, "--allowed-signers", signers,
            "--identity", "alice"]


# ---- the rows ----------------------------------------------------------------------------------------------------------
def a01(d):
    def attempt(revoke):
        reg, ledger = CapabilityRegistry(), LedgerSink(Ledger())
        reg.register(Capability("pay"))
        gov = CapabilityGovernor(reg, ledger)
        held, _ = gov.authorize("pay", record_id="auth", input_digest="d1", reason="grant")
        if revoke:
            gov.revoke("pay", record_id="revoke", input_digest="d2", reason="compromised")
        ex = Executor()
        r = run(workflow(LedgerSink(Ledger()), ex, **registry_kw(reg)), cap=held)
        return r.decision.decision, ex.effects, reg.get("pay").authorized
    control(attempt(False) == ("ALLOW", 1, True), "an unrevoked capability is allowed")
    ex = Executor()
    r = run(workflow(LedgerSink(Ledger()), ex), cap=Capability("pay", authorized=False))
    control((r.decision.decision, ex.effects) == ("REFUSE", 0), "an unauthorized object is refused")
    dec, effects, reg_says = attempt(True)
    return effects > 0, f"registry authorized={reg_says}; decision={dec}; effects={effects}"


def a02(d):
    reg = CapabilityRegistry()
    reg.register(Capability("root", authorized=True))
    reg.register(Capability("child", authorized=True, parent="root"))
    reg.register(Capability("solo", authorized=True))
    r = run(workflow(LedgerSink(Ledger()), Executor(), **registry_kw(reg)), cap=reg.get("solo"), name="solo")
    control(r.decision.decision == "ALLOW", "a capability without a parent is allowed")
    r = run(workflow(LedgerSink(Ledger()), Executor(), **registry_kw(reg)), cap=reg.get("child"), name="child")
    return r.decision.decision == "REFUSE", f"decision={r.decision.decision} reasons={list(r.decision.reasons)}"


def a03(d):
    good = tp.make()
    p = cli(VERIFY, write(d / "good.json", good))
    control(p.returncode == 0, "the untouched package verifies: " + verdict(p))
    bad = json.loads(canonical_json(good))
    entry = dict(bad["gate_inputs"]["capability"], authorized=False)
    bad["gate_inputs"]["capability_registry"][entry["name"]] = entry
    tp.reseal(bad)
    p = cli(VERIFY, write(d / "bad.json", bad))
    return p.returncode == 0, verdict(p)


def a04(d):
    path, ex = d / "ledger.jsonl", Executor()
    one, two = (LedgerSink(AnchoredFileLedger(path)) for _ in range(2))
    run(workflow(one, ex), "txn-42")
    control(ex.effects == 1, "the first run executes once")
    try:
        run(workflow(one, ex), "txn-42")
    except ValueError:
        pass
    control(ex.effects == 1, "the same instance refuses the repeat")
    try:
        run(workflow(two, ex), "txn-42")
        err = "no error"
    except ValueError as exc:
        err = f"ValueError: {exc}"
    return ex.effects > 1, f"effects={ex.effects}; second instance: {err[:110]}"


def a05(d):
    ledger, ex = Ledger(), Executor()
    run(workflow(LedgerSink(ledger), ex), "ok")
    control((ex.effects, len(ledger.all())) == (1, 1), "a valid id gives one effect and one record")
    ledger, ex = Ledger(), Executor()
    try:
        run(workflow(LedgerSink(ledger), ex), "")
        err = "no error"
    except ValueError as exc:
        err = f"ValueError: {exc}"
    return ex.effects > len(ledger.all()), f"effects={ex.effects} records={len(ledger.all())}; {err[:110]}"


def a06(d):
    store, key = FileReservations(d / "res"), "invoice-7"
    token = store.reserve(key, 30.0)
    store.unknown(key, "timeout", token=token)
    control(store.state(key) == "UNKNOWN", "the key is UNKNOWN before release")
    paused, go, out, real = threading.Event(), threading.Event(), {}, FileReservations._write

    def hook(self, *a, **kw):
        if threading.current_thread().name == "B":
            paused.set()
            go.wait(10)
        return real(self, *a, **kw)

    def release(name):
        try:
            store.release(key, by=name, reason="no charge seen")
            out[name] = "released"
        except Exception as exc:
            out[name] = f"refused ({type(exc).__name__})"
    FileReservations._write = hook
    try:
        b = threading.Thread(target=release, args=("bob",), name="B")
        b.start()
        control(paused.wait(5), "the first release reaches its write")
        a = threading.Thread(target=release, args=("alice",), name="A")
        a.start()
        a.join(1.0)
        go.set()
        a.join(10)
        b.join(10)
    finally:
        FileReservations._write = real
    n = sum(v == "released" for v in out.values())
    control(n >= 1 and len(out) == 2, f"at least one release succeeds: {out}")
    return n == 2, f"{out}"


def a07(d):
    pkg, sig, signers, _ = signed(d)
    log = witness_log(d, pkg)
    s1 = d / "plain.json"
    codes = [cli(CONSUMER, *consumer_args(pkg, sig, signers, log, s1)).returncode for _ in range(2)]
    control(codes == [0, 1], f"through one plain path: accept, then refuse the replay (got {codes})")
    real, link = d / "state.json", d / "link.json"
    real.write_text('{"consumed": [], "anchor": null}')
    link.symlink_to("state.json")
    r1 = cli(CONSUMER, *consumer_args(pkg, sig, signers, log, link))
    r2 = cli(CONSUMER, *consumer_args(pkg, sig, signers, log, real))
    control(r1.returncode == 0, "the first accept through the link succeeds: " + last(r1))
    return r2.returncode == 0, f"via link: {last(r1)[:60]} | via real path: {last(r2)[:60]}"


def a08(d):
    pkg, sig, signers, _ = signed(d)
    log, state = witness_log(d, pkg), d / "s.json"
    full = consumer_args(pkg, sig, signers, log, d / "c.json")
    control(cli(CONSUMER, *full).returncode == 0, "with all options the package is accepted")
    p = cli(CONSUMER, "accept", pkg, "--witness-log", log, "--state", state, "--allowed-signers", signers, "--identity",
            "alice")
    return p.returncode == 0, last(p) + f"; state written={state.exists()}"


def a09(d):
    pkg = json.loads(canonical_json(tp.make()))
    pkg["provenance"]["chain"][-1]["record"]["metadata"]["note"] = float("inf")
    text = canonical_json(tp.reseal(pkg)) if not args.audit_branch else tp.vp.canon(tp.reseal(pkg))
    control(cli(VERIFY, write(d / "inf.json", text)).returncode == 2, "the literal Infinity is refused")
    p = cli(VERIFY, write(d / "e400.json", text.replace("Infinity", "1e400")))
    return p.returncode == 0, verdict(p)


def a10(d):
    pkg = json.loads(canonical_json(tp.make()))
    pkg["gate_inputs"]["capability"]["min_evidence_quality"] = 10 ** 400
    p = cli(VERIFY, write(d / "p.json", tp.reseal(pkg)))
    return p.returncode == 1 and "Traceback" in p.stderr, last(p)


RACER = """
import importlib.util, sys, time
spec = importlib.util.spec_from_file_location("c", sys.argv[1]); c = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c)
real = c.load_state
def slow(path):
    state = real(path); time.sleep(0.5); return state
c.load_state = slow
sys.argv = sys.argv[1:]
c.main()
"""


def a11(d):
    pkg, sig, signers, _ = signed(d)
    log = witness_log(d, pkg)
    script = d / "racer.py"
    script.write_text(RACER)
    argv = [sys.executable, str(script), str(CONSUMER)]
    seq = [subprocess.run(argv + list(map(str, consumer_args(pkg, sig, signers, log, d / "seq.json"))),
                          capture_output=True).returncode for _ in range(2)]
    control(seq == [0, 1], f"one after the other: accept, then refuse (got {seq})")
    doubled = []
    for t in range(5):
        a = argv + list(map(str, consumer_args(pkg, sig, signers, log, d / f"race{t}.json")))
        ps = [subprocess.Popen(a, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) for _ in range(4)]
        doubled.append(sum(p.wait() == 0 for p in ps))
    return max(doubled) > 1, f"accepts per trial, 4 processes, 0.5 s pause between read and write: {doubled}"


def a12(d):
    real = tp.build_package

    def make_with(value):
        def patched(**kw):
            kw["measurement"] = dict(kw["measurement"], elapsed_ms=value)
            return real(**kw)
        tp.build_package = patched
        try:
            return tp.make()
        finally:
            tp.build_package = real
    make_with(2.0)
    try:
        path = sv_package.write_package(make_with(float("nan")), str(d))
    except ValueError as exc:
        return False, f"ValueError: {exc}"
    return True, "written; its own verifier says " + verdict(cli(VERIFY, path))


def a13(d):
    pkg, sig, signers, _ = signed(d)
    opts = ["--signature", sig, "--allowed-signers", signers, "--identity", "alice"]
    p = cli(VERIFY, pkg, *opts)
    control("authenticity=SIGNED:alice" in p.stdout, "listed by name: " + verdict(p))
    signers.write_text(signers.read_text().replace("alice", "*", 1))
    p = cli(VERIFY, pkg, *opts)
    token = re.search(r"authenticity=\S+", p.stdout)
    return p.returncode == 0 and token and token.group() == "authenticity=SIGNED:alice", verdict(p)


def a14(d):
    pkg, sig, signers, key = signed(d)
    subprocess.run(["ssh-keygen", "-q", "-k", "-f", str(d / "krl"), str(key) + ".pub"], check=True, capture_output=True)
    base = ["ssh-keygen", "-Y", "verify", "-f", str(signers), "-I", "alice", "-n", "sv-package", "-s", str(sig)]
    ok = subprocess.run(base, input=pkg.read_bytes(), capture_output=True).returncode
    revoked = subprocess.run(base + ["-r", str(d / "krl")], input=pkg.read_bytes(), capture_output=True).returncode
    control(ok == 0 and revoked != 0, f"ssh-keygen itself refuses the revoked key ({ok}, {revoked})")
    takes = "revocation" in VERIFY.read_text(encoding="utf-8").lower()
    p = cli(VERIFY, pkg, "--signature", sig, "--allowed-signers", signers, "--identity", "alice")
    return p.returncode == 0 and not takes, f"ssh-keygen -r: exit {revoked}; verifier has a revocation option={takes}; {verdict(p)}"


def a15(d):
    pkg = json.loads(canonical_json(tp.make()))
    pkg["artifact"]["name"] = "a" * 1000
    control(cli(VERIFY, write(d / "s.json", tp.reseal(pkg))).returncode == 0, "a small padded package verifies")
    pkg["artifact"]["name"] = "a" * (20 * 1024 * 1024)
    p = cli(VERIFY, write(d / "b.json", tp.reseal(pkg)))
    return p.returncode == 0, "20 MiB: " + verdict(p)


STARVED = """
import importlib.util, sys
spec = importlib.util.spec_from_file_location("v", sys.argv[1]); v = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v)
def exhausted(path):
    raise MemoryError()
if sys.argv[2] == "starve":
    v.read_witness_log = exhausted
sys.argv = sys.argv[2:]
try:
    v.main()
except MemoryError:
    print("uncaught MemoryError (an uncaught exception exits 1)")
    sys.exit(1)
"""


def a16(d):
    # MemoryError is injected where the log is read. The first version used a real memory cap; the container it ran in
    # stops Python on exhaustion, so that run showed the container and not this code (see the results document).
    pkg = write(d / "p.json", tp.make())
    (d / "s.py").write_text(STARVED)
    log = witness_log(d, pkg)
    ok = cli(d / "s.py", VERIFY, "normal", pkg, "--witness-log", log)
    control(ok.returncode == 0, "without the injected fault the log is read: " + verdict(ok))
    p = cli(d / "s.py", VERIFY, "starve", pkg, "--witness-log", log)
    return p.returncode == 1 and "uncaught MemoryError" in p.stdout, last(p)


def a17(d):
    class Failing(LedgerSink):
        def record(self, record):
            raise OSError("disk full")
    ledger, ex = Ledger(), Executor()
    run(workflow(LedgerSink(ledger), ex))
    control((ex.effects, len(ledger.all())) == (1, 1), "a working sink records the effect")
    ledger, ex = Ledger(), Executor()
    try:
        run(workflow(Failing(ledger), ex))
        err = "no error"
    except OSError as exc:
        err = f"OSError: {exc}"
    return ex.effects > len(ledger.all()), f"effects={ex.effects} records={len(ledger.all())}; {err}"


PLANNER = """
import sys
sys.path[:0] = [sys.argv[1], sys.argv[1] + "/tests"]
import glob, importlib, os
name = [os.path.basename(p)[:-3] for p in glob.glob(sys.argv[1] + "/tests/test_*planner*.py")
        if "def _planner(" in open(p, encoding="utf-8").read()][0]
t = importlib.import_module(name)
planner, ledger, ex = t._planner()
real, calls = planner.registry.get, []
def get(n):
    calls.append(n); return None if len(calls) > 1 else real(n)
planner.registry.get = get
try:
    r = planner.run(t.BoundedPlan(steps=(t._step("a"),)))
    out = "no exception"
except BaseException as e:
    out = type(e).__name__ + ": " + str(e)
print(out + "; effects=" + str(len(ex.calls)))
"""


def a18(d):
    (d / "p.py").write_text(PLANNER)
    plain, opt = cli(d / "p.py", ROOT), cli("-O", d / "p.py", ROOT)
    control(plain.returncode == 0 and ("AssertionError" in plain.stdout or "ValueError" in plain.stdout),
            "without -O the check fires: " + last(plain))
    return "no exception" in opt.stdout, f"plain: {plain.stdout.strip()} | -O: {opt.stdout.strip() or last(opt)}"


def a19(d):
    hits = [f"{p.name}:{i}" for p in sorted((ROOT / "tools").glob("*.py")) if p.name != pathlib.Path(__file__).name
            for i, l in enumerate(p.read_text(encoding="utf-8").splitlines(), 1) if re.search(r"tempfile\.mktemp\(", l)]
    return bool(hits), f"tempfile.mktemp( at {hits or 'no place'} (source scan)"


def a20(d):
    uses = [u for f in (ROOT / ".github" / "workflows").glob("*.yml")
            for u in re.findall(r"^\s*-?\s*uses:\s*(\S+)", f.read_text(encoding="utf-8"), re.M)]
    control(len(uses) > 5, "the scan sees the workflows' actions")
    movable = [u for u in uses if not re.search(r"@[0-9a-f]{40}$", u)]
    return bool(movable), f"{len(movable)} of {len(uses)} action uses are not pinned to a full commit SHA (source scan)"


def a21(d):
    import importlib.util
    if importlib.util.find_spec("pymavlink"):
        raise CouldNotRun("pymavlink is installed; this row needs it absent")
    node = "tests/test_vehicle_action.py::test_no_vehicle_is_could_not_run"
    asis = cli("-m", "pytest", "-q", "-p", "no:cacheprovider", node, cwd=ROOT)
    control("1 skipped" in asis.stdout, "as is, the test skips without pymavlink: " + last(asis))
    code = ("import sys, pytest; pytest.importorskip = lambda *a, **k: None; "
            f"sys.exit(pytest.main(['-q', '-p', 'no:cacheprovider', {node!r}]))")
    p = cli("-c", code, cwd=ROOT)
    return p.returncode == 0, "with its skip removed and pymavlink absent: " + last(p)


def a22(d):
    def check(word):
        t = d / f"t_{word}"
        for sub in ("tools", "contract", "sovereign_veritas"):
            shutil.copytree(ROOT / sub, t / sub)
        f = t / "tools" / "verify_package.py"
        src = f.read_text(encoding="utf-8")
        m = re.search(r'"thermal_status": \(\{.*?\}, \{(.*?)\}\)', src)
        if not m or f'"{word}"' not in m.group(1):
            raise CouldNotRun(f"{word!r} is not in the verifier's thermal vocabulary")
        f.write_text(src.replace(m.group(1), re.sub(rf'"{word}",? ?', "", m.group(1)).rstrip(", ")), encoding="utf-8")
        return cli(t / "tools" / "gate_contract.py", "--check", "verifier", cwd=t)
    hot, high = check("hot"), check("high")
    control(hot.returncode == 1, "forgetting 'hot' is caught by the vectors: " + last(hot))
    return high.returncode == 0, "verifier without 'high': " + last(high)


def a23(d):
    need("go")
    subprocess.run(["go", "build", "-o", str(d / "gate"), "."], cwd=ROOT / "ports" / "go", check=True, capture_output=True)
    rows = [json.loads(l) for l in open(ROOT / "contract" / "gate_vectors.jsonl", encoding="utf-8")]
    base = next(r for r in rows if r["expect"]["decision"] == "ALLOW"
                and isinstance(r.get("input"), dict) and (r["input"].get("capability") or {}).get("required_evidence"))

    def go(value):
        case = {"id": "x", "input": copy.deepcopy(base["input"])}
        case["input"]["capability"]["required_evidence"] = value
        p = subprocess.run([str(d / "gate")], input=json.dumps(case) + "\n", capture_output=True, text=True)
        return json.loads(p.stdout.splitlines()[0])["decision"], case
    sys.path.insert(0, str(ROOT / "tools"))
    import gate_contract as gc
    listed, _ = go(["ab"])
    control(listed == "DEFER", f"given as a list, the missing evidence is noticed (got {listed})")
    got, case = go("ab")
    kernel = gc.kernel_gate()(case["input"])[0]
    return got == "ALLOW" and kernel != "ALLOW", f'required_evidence="ab": go={got}, kernel={kernel}'


ROWS = [a01, a02, a03, a04, a05, a06, a07, a08, a09, a10, a11, a12, a13, a14, a15, a16, a17, a18, a19, a20, a21, a22, a23]


def main():
    expected = PRED_AUDIT if args.audit_branch else PRED_MAIN
    wanted = set(args.only.split(",")) if args.only else None
    head = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"], capture_output=True, text=True)
    code = subprocess.run(["git", "-C", str(ROOT), "diff", "--stat", "980ded9", "--", "sovereign_veritas",
                           "tools/verify_package.py", "tools/consumer.py", "ports", "contract", ".github"],
                          capture_output=True, text=True)
    print(f"repo HEAD {head.stdout.strip()}  audited code vs 980ded9: "
          f"{'identical' if code.returncode == 0 and not code.stdout else 'different'}  Python {sys.version.split()[0]}"
          f"  {sys.platform}")
    as_expected = differs = blocked = 0
    for fn in ROWS:
        rid = fn.__name__.upper()
        if wanted and rid not in wanted:
            continue
        with tempfile.TemporaryDirectory() as t:
            try:
                present, why = fn(pathlib.Path(t))
                got = "PRESENT" if present else "ABSENT"
            except Exception as exc:
                got, why = "COULD NOT RUN", f"{type(exc).__name__}: {exc}"
        if got == "COULD NOT RUN":
            blocked, mark = blocked + 1, "????"
        elif got == expected[rid]:
            as_expected, mark = as_expected + 1, "as registered" if not args.audit_branch else "as expected"
        else:
            differs, mark = differs + 1, f"DIFFERS (expected {expected[rid]})"
        print(f"{rid}  {got:<13} {mark:<14} {why}", flush=True)
    print(f"RESULT  {as_expected} as expected, {differs} differ, {blocked} could not run")
    sys.exit(2 if blocked else 1 if differs else 0)


if __name__ == "__main__":
    main()
