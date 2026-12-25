"""tools/consumer.py: act once, never go backwards (round 3, docs/ATTACK_HARNESS.md P13-P15).

P-001 (2026-10-09): the consumer now accepts only signed sv.package/1 (W1/W2). These three tests
keep their original intent (replay refused, rollback refused, unreadable log is COULD NOT LOOK) but
run on kernel-built v1 packages signed with a throwaway key. They previously consumed unsigned
sv.package/0 files from runs/, which the hardened consumer refuses by design. The frozen acceptance
cases live in tests/test_p001_w1.py and tests/test_p001_w2.py.
"""
import signal
import subprocess
import sys
import time

from p001_support import ROOT, Kit, allowed, needs_ssh, write_log

pytestmark = needs_ssh


def test_accept_once_then_refuse_replay(tmp_path):
    k = Kit(tmp_path)
    old, _ = k.pkg("old.json", {"steps": 1})
    pkg, sig = k.pkg("pkg.json", {"steps": 2})
    log, st = write_log(tmp_path / "w.log", [old, pkg]), tmp_path / "s.json"
    r1 = k.accept(pkg, sig, log, st)
    assert r1.returncode == 0, r1.stdout + r1.stderr
    assert "CONSUMER  ACCEPTED" in r1.stdout
    r2 = k.accept(pkg, sig, log, st)
    assert r2.returncode == 1, r2.stdout + r2.stderr
    assert "replay" in r2.stdout and "REFUSED" in r2.stdout


def test_rollback_after_seeing_more_is_refused(tmp_path):
    k = Kit(tmp_path)
    old, _ = k.pkg("old.json", {"steps": 1})
    pkg, sig = k.pkg("pkg.json", {"steps": 2})
    third, sig3 = k.pkg("third.json", {"thermal": "hot"})
    st = tmp_path / "s.json"
    assert k.accept(third, sig3, write_log(tmp_path / "full.log", [old, pkg, third]), st).returncode == 0
    r = k.accept(pkg, sig, write_log(tmp_path / "short.log", [old, pkg]), st)
    assert r.returncode == 1, r.stdout
    assert "rollback" in r.stdout.lower() and "REFUSED" in r.stdout


def test_garbage_log_is_unreadable(tmp_path):
    k = Kit(tmp_path)
    pkg, sig = k.pkg("pkg.json")
    log, st = tmp_path / "w.log", tmp_path / "s.json"
    log.write_text("not a witness log\n", encoding="utf-8")
    r = k.accept(pkg, sig, log, st)
    assert r.returncode == 2
    assert "COULD NOT LOOK" in r.stdout


# RP-1 (docs/RP1_RESULTS.md, P6/P7): load-check-write on the state file had no lock. A forced interleaving doubled 100% of
# trials in manual reproduction (consumer.py's own `load_state` monkeypatched to pause between the read and the write, the
# technique of tools/rp1_vectors.py's P7c control). The test fails (doubled >= 1) against the pre-fix consumer.py. Since the
# merge with P-001 the packages are signed, because the consumer refuses unsigned ones.
PAUSED_CONSUMER = r"""
import importlib.util, sys, time
spec = importlib.util.spec_from_file_location("c", "tools/consumer.py")
c = importlib.util.module_from_spec(spec); spec.loader.exec_module(c)
orig = c.load_state
def paused(p):
    s = orig(p); time.sleep(0.2); return s
c.load_state = paused
sys.argv = ["consumer.py"] + sys.argv[1:]
c.main()
"""


def _args(k, pkg, sig, log, state):
    return ["accept", str(pkg), "--witness-log", str(log), "--state", str(state), "--signature", str(sig),
            "--allowed-signers", str(k.signers), "--identity", "chad"]


def test_concurrent_accepts_do_not_double(tmp_path):
    k = Kit(tmp_path)
    old, _ = k.pkg("old.json", {"steps": 1})
    pkg, sig = k.pkg("pkg.json", {"steps": 2})
    log = write_log(tmp_path / "w.log", [old, pkg])
    trials, procs, doubled, errors, accepted = 8, 6, 0, 0, 0
    for t in range(trials):
        args = [sys.executable, "-c", PAUSED_CONSUMER, *_args(k, pkg, sig, log, tmp_path / f"race_{t}.state.json")]
        ps = [subprocess.Popen(args, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
              for _ in range(procs)]
        for p in ps:
            p.communicate()
        codes = [p.returncode for p in ps]
        errors += any(c not in (0, 1) for c in codes)
        doubled += codes.count(0) >= 2
        accepted += codes.count(0) == 1
    assert errors == 0, "every process must exit 0 (accepted) or 1 (refused), never crash"
    assert doubled == 0, "no trial may accept the same package twice under a forced interleaving"
    assert accepted == trials, "each trial accepts the package exactly once: a consumer that refuses everything is no fix"


# K1 (docs/RP1_FIX_RESULTS.md, addendum): the 7a03566 lock was an O_EXCL lock file, so a consumer killed while holding it
# left the file behind and every later consumer timed out (COULD NOT LOOK) until a person deleted it. The lock must be
# released by the operating system when its holder dies.
HOLDING_CONSUMER = r"""
import importlib.util, sys, time
spec = importlib.util.spec_from_file_location("c", "tools/consumer.py")
c = importlib.util.module_from_spec(spec); spec.loader.exec_module(c)
orig = c.load_state
def hang(p):
    s = orig(p); print("HOLDING", flush=True); time.sleep(60); return s
c.load_state = hang
sys.argv = ["consumer.py"] + sys.argv[1:]
c.main()
"""


def test_a_killed_lock_holder_does_not_block_the_next_consumer(tmp_path):
    k = Kit(tmp_path)
    old, _ = k.pkg("old.json", {"steps": 1})
    pkg, sig = k.pkg("pkg.json", {"steps": 2})
    log, st = write_log(tmp_path / "w.log", [old, pkg]), tmp_path / "s.json"
    holder = subprocess.Popen([sys.executable, "-c", HOLDING_CONSUMER, *_args(k, pkg, sig, log, st)], cwd=ROOT,
                              stdout=subprocess.PIPE, text=True)
    assert holder.stdout.readline().strip() == "HOLDING"
    holder.send_signal(signal.SIGKILL if hasattr(signal, "SIGKILL") else signal.SIGTERM)
    holder.wait()
    t0 = time.monotonic()
    r = k.accept(pkg, sig, log, st)
    assert r.returncode == 0, r.stdout
    assert time.monotonic() - t0 < 10
    assert k.accept(pkg, sig, log, st).returncode == 1  # still at most once


# Found while merging this branch with P-001 (2026-12-25). P-001 gave the consumer its own "authenticity=SIGNED:<identity>"
# line; KL-1 (KL-P5) had shown that a `*` principal makes that name a key never listed for the identity. The verifier's
# label was fixed on one branch and the consumer's line was added on the other, so neither branch's tests saw it.
def test_the_accepted_line_names_a_principal_pattern(tmp_path):
    k = Kit(tmp_path)
    old, _ = k.pkg("old.json", {"steps": 1})
    pkg, sig = k.pkg("pkg.json", {"steps": 2})
    log = write_log(tmp_path / "w.log", [old, pkg])
    r = k.accept(pkg, sig, log, tmp_path / "literal.json")
    assert r.returncode == 0 and "authenticity=SIGNED:chad  " in r.stdout, r.stdout
    k.signers = allowed(tmp_path, [("*", k.key, "sv-package")])
    r = k.accept(pkg, sig, log, tmp_path / "pattern.json")
    assert r.returncode == 0 and "authenticity=SIGNED:chad[pattern:*]" in r.stdout, r.stdout


def test_a_missing_state_directory_is_could_not_look(tmp_path):
    # Taking the state lock failed with an uncaught FileNotFoundError: exit 1, the code for REFUSED.
    k = Kit(tmp_path)
    pkg, sig = k.pkg("pkg.json")
    r = k.accept(pkg, sig, write_log(tmp_path / "w.log", [pkg]), tmp_path / "no" / "such" / "dir" / "s.json")
    assert r.returncode == 2 and "COULD NOT LOOK" in r.stdout, r.stdout + r.stderr
