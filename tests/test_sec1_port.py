"""SEC-1 port (docs/SEC1_PORT_PREREG.md): F1 relative ssh-keygen, F2 package size bound, F3 regular files only.

Each test plants the condition the defensive review found. The planted binary is a /bin/sh script, so the F1 tests
skip on Windows, whose executable resolution was not probed (open door in the registration).
"""
import os
import pathlib
import shutil
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
VP = ROOT / "tools" / "verify_package.py"
SP = ROOT / "tools" / "sign_package.py"
CONSUMER = ROOT / "tools" / "consumer.py"
B0 = ROOT / "results" / "sv_fix_001" / "run1" / "packages" / "B0.json"
MAX = 16 * 1024 * 1024  # registered limit; the tests do not import it, so they also run against the pre-fix code
TIMEOUT = 30
SYS_PATH = os.pathsep.join(p for p in ("/usr/bin", "/bin", "/data/data/com.termux/files/usr/bin") if os.path.isdir(p))
REAL = shutil.which("ssh-keygen", path=SYS_PATH) if SYS_PATH else None

needs_ssh = pytest.mark.skipif(REAL is None, reason="ssh-keygen not installed")
posix_only = pytest.mark.skipif(os.name == "nt", reason="planted /bin/sh binary; Windows resolution not probed")
has_fifo = pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="no mkfifo on this platform")
linux_like = pytest.mark.skipif(not sys.platform.startswith(("linux", "android")),
                                reason="RLIMIT_AS is only meaningful on Linux/Android")


def _plant(d, body="exit 0\n"):
    fake = d / "ssh-keygen"
    fake.write_text("#!/bin/sh\n" + body)
    fake.chmod(0o755)
    return fake


def _verify_in(d, path_env):
    return subprocess.run([sys.executable, str(VP), "package.json", "--signature", "package.json.sig",
                           "--allowed-signers", "allowed_signers", "--identity", "sec1"],
                          cwd=d, env=dict(os.environ, PATH=path_env), capture_output=True, text=True,
                          timeout=TIMEOUT)


def _verify(path, **kw):
    return subprocess.run([sys.executable, str(VP), str(path)], capture_output=True, text=True, timeout=TIMEOUT, **kw)


def _consumer(pkg, d):
    for name in ("sig", "signers"):
        (d / name).write_text("x\n")
    (d / "log").write_text("# sv witness log v0\n")
    return subprocess.run([sys.executable, str(CONSUMER), "accept", str(pkg), "--witness-log", str(d / "log"),
                           "--state", str(d / "state.json"), "--signature", str(d / "sig"),
                           "--allowed-signers", str(d / "signers"), "--identity", "sec1"],
                          capture_output=True, text=True, timeout=TIMEOUT)


def _big(path, n):
    with open(path, "w", encoding="ascii") as fh:
        fh.write('{"x":"' + "a" * (n - 8) + '"}')
    assert os.path.getsize(path) == n


@pytest.fixture
def sigdir(tmp_path):
    (tmp_path / "package.json").write_bytes(B0.read_bytes())
    (tmp_path / "package.json.sig").write_text("-----BEGIN SSH SIGNATURE-----\nAAAA\n-----END SSH SIGNATURE-----\n")
    (tmp_path / "allowed_signers").write_text(
        "sec1 ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIOMqqnkVzrm0SdG6UOoqKLsabgH5C9okWi0dh2l9GKJl\n")
    _plant(tmp_path)
    return tmp_path


# ---- F1: ssh-keygen only from an absolute path ------------------------------------------------------------------

@posix_only
def test_f1_planted_ssh_keygen_with_empty_path_entry_is_not_run(sigdir):
    p = _verify_in(sigdir, os.pathsep + SYS_PATH)
    assert "authenticity=SIGNED" not in p.stdout, p.stdout
    assert p.returncode == 2 and "COULD NOT LOOK" in p.stdout and "relative path" in p.stdout, p.stdout


@posix_only
def test_f1_relative_path_entry_is_refused_too(sigdir):
    (sigdir / "bin").mkdir()
    _plant(sigdir / "bin")
    p = _verify_in(sigdir, "bin" + os.pathsep + SYS_PATH)
    assert "authenticity=SIGNED" not in p.stdout, p.stdout
    assert p.returncode == 2, p.stdout


@posix_only
@needs_ssh
def test_f1_control_absolute_path_still_checks_and_rejects_junk(sigdir):
    p = _verify_in(sigdir, SYS_PATH)
    assert p.returncode == 1, p.stdout
    assert "FAIL  signature" in p.stdout and "authenticity=NOT_PROVEN" in p.stdout


@posix_only
def test_f1_sign_package_does_not_hand_the_key_to_a_planted_binary(tmp_path):
    (tmp_path / "package.json").write_bytes(B0.read_bytes())
    (tmp_path / "key").write_text("not a real key\n")
    marker = tmp_path / "argv_seen_by_fake.txt"
    _plant(tmp_path, f'echo "$@" >> "{marker}"\nexit 0\n')
    p = subprocess.run([sys.executable, str(SP), "sign", "package.json"], cwd=tmp_path,
                       env=dict(os.environ, PATH=os.pathsep + SYS_PATH, SV_SIGNING_KEY=str(tmp_path / "key")),
                       capture_output=True, text=True, timeout=TIMEOUT)
    assert not marker.exists(), marker.read_text()
    assert p.returncode == 2 and "COULD NOT RUN" in p.stdout, p.stdout + p.stderr


# ---- F2: package size bound -------------------------------------------------------------------------------------

def test_f2_oversize_package_is_could_not_look(tmp_path):
    f = tmp_path / "big.json"
    _big(f, MAX + 1)
    p = _verify(f)
    assert p.returncode == 2 and "exceeds the verifier limit" in p.stdout, p.stdout[-500:]


def test_f2_control_package_at_the_limit_is_read(tmp_path):
    f = tmp_path / "edge.json"
    _big(f, MAX)
    p = _verify(f)
    assert "exceeds the verifier limit" not in p.stdout, p.stdout[-500:]


def test_f2_control_genuine_package_unaffected():
    p = _verify(B0)
    assert p.returncode == 0 and "VERDICT  CONSISTENT" in p.stdout, p.stdout


def test_f2_consumer_refuses_oversize_and_writes_no_state(tmp_path):
    f = tmp_path / "big.json"
    _big(f, MAX + 1)
    p = _consumer(f, tmp_path)
    assert p.returncode == 2 and "exceeds the verifier limit" in p.stdout, p.stdout[-500:]
    assert not (tmp_path / "state.json").exists()


@linux_like
def test_f2_huge_sparse_file_is_refused_without_reading_it(tmp_path):
    f = tmp_path / "sparse.json"
    with open(f, "wb") as fh:
        fh.truncate(2 * 1024 ** 3)  # 2 GiB, sparse: no disk used

    # The size verdict, uncapped, on every Linux/Android host.
    p = _verify(f)
    assert p.returncode == 2 and "exceeds the verifier limit" in p.stdout, p.stdout[-300:] + p.stderr[-300:]

    def cap():
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (1024 ** 3, 1024 ** 3))  # 1 GiB: a full read cannot fit

    # "Without reading it": only where Python can start under the cap. On the S25 (Termux, aarch64) the interpreter
    # aborts with SIGABRT under a 1 GiB RLIMIT_AS before running anything (`python -c pass` exits -6,
    # results/sec1_port/s25_device.txt), so a capped run there tests the cap, not the verifier.
    probe = subprocess.run([sys.executable, "-c", "pass"], preexec_fn=cap, capture_output=True, timeout=TIMEOUT)
    if probe.returncode != 0:
        pytest.skip(f"python cannot start under a 1 GiB RLIMIT_AS here (exit {probe.returncode}); "
                    "the uncapped size verdict above still ran")
    p = _verify(f, preexec_fn=cap)
    assert p.returncode == 2 and "exceeds the verifier limit" in p.stdout, p.stdout[-300:] + p.stderr[-300:]


# ---- F3: regular files only, in finite time ----------------------------------------------------------------------

@has_fifo
def test_f3_fifo_without_writer_is_could_not_look_in_finite_time(tmp_path):
    f = tmp_path / "pkg.json"
    os.mkfifo(f)
    p = _verify(f)  # before the fix this blocks in open() and TimeoutExpired fails the test
    assert p.returncode == 2 and "not a regular file" in p.stdout, p.stdout


@pytest.mark.skipif(not os.path.exists("/dev/zero"), reason="no /dev/zero")
def test_f3_character_device_is_could_not_look():
    p = _verify("/dev/zero")
    assert p.returncode == 2 and "not a regular file" in p.stdout, p.stdout[-300:]


def test_f3_directory_is_could_not_look(tmp_path):
    p = _verify(tmp_path)
    assert p.returncode == 2, p.stdout


def test_f3_control_symlink_to_genuine_package_still_verifies(tmp_path):
    if not hasattr(os, "symlink"):
        pytest.skip("no symlinks")
    link = tmp_path / "link.json"
    try:
        os.symlink(B0, link)
    except OSError:
        pytest.skip("symlink not permitted here")
    p = _verify(link)
    assert p.returncode == 0 and "VERDICT  CONSISTENT" in p.stdout, p.stdout


@has_fifo
def test_f3_consumer_fifo_is_could_not_look_and_writes_no_state(tmp_path):
    f = tmp_path / "pkg.json"
    os.mkfifo(f)
    p = _consumer(f, tmp_path)
    assert p.returncode == 2 and "not a regular file" in p.stdout, p.stdout
    assert not (tmp_path / "state.json").exists()
