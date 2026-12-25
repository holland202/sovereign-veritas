"""Exploration, not registered: the six points of the pasted source review of FileReservations, on the current code."""
import json, os, sys, tempfile, time
sys.path.insert(0, os.getcwd()); sys.dont_write_bytecode = True
from sovereign_veritas import idempotency as I

def store(): return I.FileReservations(tempfile.mkdtemp())
def attempt(fn):
    try: r = fn(); return "accepted"
    except BaseException as e: return type(e).__name__

print("1 Windows loop, with a stand-in msvcrt whose error never goes away:")
class Fake:
    LK_LOCK, LK_UNLCK = 1, 0
    def __init__(self, err, stop): self.err, self.n, self.stop = err, 0, stop
    def locking(self, fd, mode, n):
        self.n += 1
        if self.n >= self.stop: raise KeyboardInterrupt("stopped by the probe")
        raise OSError(self.err, os.strerror(self.err))
import errno
real = I.fcntl
for err in (errno.EBADF, errno.EINVAL, errno.EDEADLK, errno.EACCES):
    fake = Fake(err, 1000); I.fcntl, I.msvcrt = None, fake
    fd = os.open(tempfile.mktemp(), os.O_CREAT | os.O_RDWR)
    print("   errno", errno.errorcode[err], "->", attempt(lambda: I._lock_fd(fd)), "after", fake.n, "tries")
I.fcntl = real

print("2 clock moved while a key is IN_FLIGHT:")
rt = time.time
for name, shift in (("+10 years", 3.15e8), ("-10 years", -3.15e8)):
    s = store(); tok = s.reserve("K", 30.0); time.time = lambda: rt() + shift
    print("  ", name, "state", s.state("K"), "| reserve again:", attempt(lambda: s.reserve("K")), "| release:", attempt(lambda: s.release("K", by="x", reason="y")))
    time.time = rt
print("4 token=None:")
s = store(); s.reserve("K"); s.complete("K"); print("   complete() with no token on a held key ->", s.state("K"))
s = store(); s.reserve("K"); s.unknown("K", "x"); print("   unknown() with no token on a held key  ->", s.state("K"), "| release", attempt(lambda: s.release("K", by="x", reason="y")), "| reserve", attempt(lambda: s.reserve("K")))
print("5 a process that can write the directory:")
s = store(); s.reserve("K"); s.complete("K"); os.unlink(s._path("K")); print("   entry deleted -> reserve", attempt(lambda: s.reserve("K")))
print("other corrupt entries (reserve / state / release):")
for raw in ('{"state": null}', '{"state": "IN_FLIGHT", "lease_expires": null}', '{"state": "IN_FLIGHT", "lease_expires": "x"}', '{"state": "IN_FLIGHT"}', '{"state": "IN_FLIGHT", "lease_expires": NaN}', '[' * 100000, '\udcff'):
    s = store(); s._path("K").write_text(raw, encoding="utf-8", errors="surrogateescape")
    print("  ", raw[:48].encode("ascii", "backslashreplace").decode(), "->", attempt(lambda: s.reserve("K")), "/", (lambda: s.state("K"))() if attempt(lambda: s.state("K")) == "accepted" else attempt(lambda: s.state("K")), "/", attempt(lambda: s.release("K", by="x", reason="y")))
