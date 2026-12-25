"""tools/package_recovery_sim.py: the published command works on the published package, and the tool can report a failure.

Found on 2026-12-25 by running the report's own reproduction steps in a fresh clone: since sv.package/1 (P-001) the published
command ended in COULD NOT LOOK, because the S25 package is an sv.package/0 and the tool had no way to say so."""
import importlib.util
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, "tools", "package_recovery_sim.py")
PACKAGE = os.path.join(ROOT, "evidence", "device", "sv_package_de9fee31b190.json")


def run(*args):
    return subprocess.run([sys.executable, TOOL, PACKAGE, *args], capture_output=True, text=True, timeout=300)


def test_the_published_s25_package_can_be_checked():
    r = run("--legacy")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "TRUNCATION  0 of 17157 strict prefixes accepted" in r.stdout
    assert "CORRUPTION  0 of 200 single-bit flips accepted" in r.stdout


def test_a_legacy_package_without_the_option_is_not_a_verdict():
    r = run()
    assert r.returncode == 2
    assert "COULD NOT LOOK" in r.stdout and "--legacy" in r.stdout


def test_an_accepted_damaged_copy_is_reported(monkeypatch, capsys):
    """The control: with a verifier that accepts every readable package, the tool must say so and exit 1."""
    spec = importlib.util.spec_from_file_location("package_recovery_sim", TOOL)
    sim = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sim)
    monkeypatch.setattr(sim.vp, "verify", lambda pkg, **kw: [("anything", True, "")])
    monkeypatch.setattr(sys, "argv", ["package_recovery_sim.py", PACKAGE, "--legacy"])
    try:
        sim.main()
    except SystemExit as exc:
        assert exc.code == 1
    assert "DAMAGED PACKAGE ACCEPTED" in capsys.readouterr().out
