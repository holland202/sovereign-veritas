#!/usr/bin/env python3
"""NR-1 Amendment 2 (docs/NR1_AMENDMENT2.md): each part of the ledger's repair, removed alone, must make a test in
tests/test_ledger_failed_write.py fail.   Exit: 0 every mutant killed | 1 one survived | 2 could not run"""
import sys

from mutant_copies import check

FL = "file_ledger.py"
MUTANTS = {
    "no repair": [(FL, "                self._repair(start, payload)\n", "                pass\n")],
    "a torn line is left there": [(FL, "                handle.truncate(start)\n", "                pass\n")],
    "a whole line is cut as well": [(FL, 'if handle.read().replace(b"\\r\\n", b"\\n") != payload.encode("utf-8"):', "if True:")],
    "cut to nothing instead of back": [(FL, "handle.truncate(start)", "handle.truncate(0)")],
    "the file is not read back": [(FL, "        self._records, self._digests = [], []\n        self._load()\n        self._damaged = False\n", "        self._damaged = False\n")],
    "a failed repair is forgotten": [(FL, "        self._damaged = True  # until everything below has worked\n", "")],
    "a shorter file is grown with zero bytes": [(FL, "if handle.seek(0, os.SEEK_END) < start:", "if False:")],
    "a run is not stopped before its effect": [(FL, "        self._refuse_if_damaged()  # asked before an effect, so a run that could not be recorded does not start\n", "")],
    "a direct append is not refused": [(FL, "        self._refuse_if_damaged()\n        self.verify()\n", "        self.verify()\n")],
    "a ledger that was never opened counts as damaged": [(FL, "            if opened:  # only now", "            if True:  # only now")],
    "only Exception is repaired": [(FL, "        except BaseException:\n            if opened:", "        except Exception:\n            if opened:")],
}

if __name__ == "__main__":
    sys.exit(check(MUTANTS, ["test_ledger_failed_write.py"]))
