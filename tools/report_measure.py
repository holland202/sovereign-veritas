#!/usr/bin/env python3
"""report_measure.py - the measurements docs/FINAL_REPORT.md needs that no committed file held for the current code.

  python tools/report_measure.py OUT.json      # about 50 s. Exit 0 measured | 2 could not measure

1. Field sweep (tools/field_sweep.py): change every leaf field of a package one at a time, recompute every digest, and count the
   rewrites the verifier still accepts, without and with the original signature. Packages: one made now in the current format
   (sv.package/1, signed with a throwaway key) and one published from the S25 (sv.package/0, author's published key, inspected with
   legacy=True because the current verifier fails that format otherwise).
2. Wall time of `python tools/verify_package.py PACKAGE.json` as a fresh process, 30 runs per package, with nothing else of this
   script running.
"""
import concurrent.futures
import copy
import json
import os
import platform
import statistics
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import field_sweep  # noqa: E402

S25 = os.path.join(ROOT, "evidence", "sv_package_5bfc70dfcfa2.json")
RUNS = 30


def accepts(vp, p, signature, legacy):
    """As field_sweep.accepted, with the verifier's legacy switch."""
    try:
        if not all(ok for _, ok, _ in vp.verify(p, legacy=legacy)):
            return False
        return signature is None or vp.check_signature(vp.canon(p).encode("utf-8"), *signature)[0]
    except vp.SignatureUnavailable:
        raise
    except Exception:  # a crash is a rejection
        return False


def sweep(path, legacy, signature):
    """(schema, counts) for one package, without a signature (None) or with one."""
    vp = field_sweep.load_verifier()
    raw = open(path, "rb").read()
    pkg = json.loads(raw.decode("utf-8"))
    if vp.canon(pkg).encode("utf-8") != raw:
        raise RuntimeError(f"{path} is not canonical JSON, so a rewrite could not be checked against its signature")
    if not accepts(vp, copy.deepcopy(pkg), signature, legacy):
        raise RuntimeError(f"{path} does not verify unchanged: a sweep of it would measure nothing")
    field_sweep.accepted = lambda v, p, s=None: accepts(v, p, s, legacy)
    total, survivors = field_sweep.sweep(vp, pkg, signature)
    return pkg["schema"], {"rewrites": total, "accepted": sum(survivors.values()), "fields": len(survivors)}


def timing(path, *flags):
    times = []
    for _ in range(RUNS):
        t = time.perf_counter()
        p = subprocess.run([sys.executable, "tools/verify_package.py", *flags, path], cwd=ROOT, capture_output=True, timeout=60)
        times.append(round((time.perf_counter() - t) * 1000, 1))
        if p.returncode != 0:
            raise RuntimeError(f"the verifier exited {p.returncode}")
    return {"runs": RUNS, "median": round(statistics.median(times), 1), "min": min(times), "max": max(times), "all": times}


def main():
    if len(sys.argv) != 2:
        print(__doc__.strip().splitlines()[2])
        return 2
    vp = field_sweep.load_verifier()
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    result = {"commit": head, "python": platform.python_version(), "machine": platform.machine(), "system": platform.system(),
              "utc_date": time.strftime("%Y-%m-%d", time.gmtime())}
    with tempfile.TemporaryDirectory() as tmp:
        env = {**os.environ, "HOME": tmp}
        subprocess.run([sys.executable, "tools/make_package.py", "--rounds", "1000", "--thermal-status", "normal", "--compute-budget", "available",
                        "--power-status", "stable"], cwd=ROOT, env=env, check=True, capture_output=True, timeout=60)
        pkg, = [os.path.join(tmp, f) for f in os.listdir(tmp) if f.startswith("sv_package_")]
        key = os.path.join(tmp, "k")
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "throwaway", "-f", key], check=True, capture_output=True, timeout=30)
        subprocess.run(["ssh-keygen", "-Y", "sign", "-f", key, "-n", vp.NAMESPACE, pkg], check=True, capture_output=True, timeout=30)
        signers = os.path.join(tmp, "allowed")
        kind, blob = open(key + ".pub", encoding="utf-8").read().split()[:2]
        open(signers, "w", encoding="utf-8").write(f'throwaway namespaces="{vp.NAMESPACE}" {kind} {blob}\n')
        jobs = {"current_format": (pkg, False, (pkg + ".sig", signers, "throwaway")),
                "s25": (S25, True, (S25 + ".sig", os.path.join(ROOT, "keys", "allowed_signers"), "holland202"))}
        with concurrent.futures.ProcessPoolExecutor(4) as pool:
            running = {(name, mode): pool.submit(sweep, path, legacy, sig if mode == "signed" else None)
                       for name, (path, legacy, sig) in jobs.items() for mode in ("unsigned", "signed")}
            for (name, mode), job in running.items():
                schema, counts = job.result()
                # not named "schema": test_p001_w2 takes any .json file with that key for an archived package
                result.setdefault("sweep_" + name, {"format": schema})[mode] = counts
        result["verify_ms"] = {"current_format_1000_rounds": timing(pkg), "s25_package_legacy": timing(S25, "--legacy")}
    json.dump(result, open(sys.argv[1], "w", encoding="utf-8"), indent=1)
    for name in ("sweep_current_format", "sweep_s25"):
        print(name, json.dumps(result[name]))
    for name, t in result["verify_ms"].items():
        print("verify", name, json.dumps({k: v for k, v in t.items() if k != "all"}))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (RuntimeError, OSError, subprocess.SubprocessError, ValueError) as exc:
        print(f"COULD NOT MEASURE: {type(exc).__name__}: {exc}")
        sys.exit(2)
