#!/usr/bin/env python3
"""NR-1 Amendments 2 and 3 (docs/NR1_AMENDMENT2.md, docs/NR1_AMENDMENT3.md): each part of the ledgers' repair and of their memory, removed
alone, must make a test fail.   Exit: 0 every mutant killed | 1 one survived | 2 could not run"""
import sys

from mutant_copies import check

FL = "file_ledger.py"
MUTANTS = {
    "no repair": [(FL, "                self._repair(start, payload)\n", "                pass\n")],
    "a torn line is left there": [(FL, "                handle.truncate(start)\n", "                pass\n")],
    "a whole line is cut as well": [(FL, 'if handle.read().replace(b"\\r\\n", b"\\n") != payload.encode("utf-8"):', "if True:")],
    "cut to nothing instead of back": [(FL, "handle.truncate(start)", "handle.truncate(0)")],
    "a failed repair is forgotten": [(FL, "        self._damaged = True  # until everything below has worked\n", "")],
    "a shorter file is grown with zero bytes": [(FL, "if handle.seek(0, os.SEEK_END) < start:", "if False:")],
    "a run is not stopped before its effect": [(FL, "        self._refuse_if_damaged()  # asked before an effect, so a run that could not be recorded does not start\n", "")],
    "a direct append is not refused": [(FL, "        self._refuse_if_damaged()\n        self._keep_up()\n        self.verify()\n", "        self._keep_up()\n        self.verify()\n")],
    "a ledger that was never opened counts as damaged": [(FL, "            if opened:  # only now", "            if True:  # only now")],
    "only Exception is repaired": [(FL, "        except BaseException:\n            if opened:", "        except Exception:\n            if opened:")],
    # Amendment 3
    "a write does not look at the file first": [(FL, "        self._keep_up()\n        self.verify()\n", "        self.verify()\n")],
    "a run is not stopped by a changed file": [(FL, "        self._keep_up()\n        return any(", "        return any(")],
    "lost records are accepted": [(FL, "            if self._digests[:len(digests)] != digests:", "            if False:")],
    "only the number of records is compared": [(FL, "            if self._digests[:len(digests)] != digests:", "            if len(self._digests) < len(digests):")],
    "what was seen is forgotten when the file is refused": [(FL, "            self._records, self._digests = records, digests\n            raise\n", "            raise\n")],
    "a refused file counts as seen": [(FL, "            self._size = size\n        except", "        except"),
                                      (FL, "            size = self._bytes_on_disk()\n", "            size = self._size = self._bytes_on_disk()\n")],
    "the anchor is read only once": [("anchored_file_ledger.py", "        self._load_anchor()\n        self._read_again()\n", "        self._read_again()\n")],
    "the anchored ledger forgets": [("anchored_file_ledger.py", "        self._load_anchor()\n        self._read_again()\n", "        self._load_anchor()\n        self._records, self._digests = [], []\n        self._read_again()\n")],
}

if __name__ == "__main__":
    sys.exit(check(MUTANTS, ["test_ledger_failed_write.py", "test_ledger_changed_underneath.py"]))
