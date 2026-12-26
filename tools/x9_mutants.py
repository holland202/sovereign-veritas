#!/usr/bin/env python3
"""X9, J14 (docs/X9_PREREG.md): each guard of the join, removed alone, must make a test in tests/test_x9_joined.py fail.

  python tools/x9_mutants.py      exit 0 every mutant killed | 1 one survived | 2 could not run
"""
import sys

from mutant_copies import check

WF, EX = "workflow.py", "execution.py"
MUTANTS = {
    # refusals before anything runs
    "a journal and a store together are accepted": [(WF, "if journal is not None and reservations is not None:", "if False:")],
    "a sink that cannot list attempts is accepted": [(WF, 'if journal is not None and not (hasattr(evidence_sink, "journal_notes")', 'if False and not (hasattr(evidence_sink, "journal_notes")')],
    "a journal without a key is accepted": [(WF, "if idempotency_key is None and self.journal is not None:", "if False:")],
    "the caller may write the journal's metadata": [(WF, "if any(name in (metadata or {}) for name in RESERVED_METADATA):", "if False:")],
    "a run that was not dispatched looks like a success": [(WF, "        if call.attempt is None:  # the key was used before, or another process is using it now\n            raise _refusal(key, state)\n",
                                                           "        if call.attempt is None:\n            return evidence, None\n")],
    # what is stored
    "the authorization is not stored": [(EX, '**({} if authorization is None else {"authorization": authorization})', "**{}")],
    "a stored authorization is not checked against its digest": [(EX, 'if "authorization" in detail and detail["authorization_digest"] != digest(detail["authorization"]):', "if False:")],
    "the journal moves with the working directory": [(EX, "self.dir = Path(directory).absolute()", "self.dir = Path(directory)")],
    "the note lacks the event's digest": [(WF, '"seq": last["seq"], "head": last["event_digest"]}', '"seq": last["seq"]}')],
    # the lease rule
    "the lease ends before the record is written": [(EX, '''            try:
                return work()
            finally:
                if settle is not None:
                    settle(intent)
''', '''            state = work()
        if settle is not None:
            settle(intent)
        return state
''')],
    "recovery ignores a lease held by a live run": [(EX, '''            if not mine:
                return self.j.state(intent)
            try:
                return work()
''', '''            if not mine and settle is None:
                return self.j.state(intent)
            try:
                return work()
''')],
    "recovery describes a live run without touching its journal": [(EX, '''            if not mine:
                return self.j.state(intent)
            try:
''', '''            if not mine:
                if settle is not None:
                    settle(intent)
                return self.j.state(intent)
            try:
''')],
    "recovery trusts what it read before it had the lease": [(WF, '''            if attempt in recorded:
                continue
            [stored]''', '''            [stored]''')],
    # every way a dispatch can end gets its record
    "no record when the dispatch ends in an exception": [(EX, '''            try:
                return work()
            finally:
                if settle is not None:
                    settle(intent)
''', '''            state = work()
            if settle is not None:
                settle(intent)
            return state
''')],
    "the live record depends on a readable journal": [(WF, "        except (ValueError, OSError, StopIteration) as exc:  # the record", "        except ZeroDivisionError as exc:  # the record")],
    "a vanished journal costs the live record": [(WF, "        except (ValueError, OSError, StopIteration) as exc:  # the record", "        except (ValueError, OSError) as exc:  # the record")],
    "a damaged journal is silent after a run": [(WF, "        events = self.journal.events(intent)\n        for event in events:\n", '''        try:
            events = self.journal.events(intent)
        except ValueError:
            return written
        for event in events:
''')],
    "the executor's error is swallowed": [(WF, "        if call.error is not None:\n            raise call.error\n", "")],
    "a raised run is recorded as a success": [(WF, '"UNKNOWN" if failed else "SUCCEEDED"', '"SUCCEEDED"')],
    "a recovered record claims success": [(WF, 'write(EvidenceRecord(**stored), "UNKNOWN",', 'write(EvidenceRecord(**stored), "SUCCEEDED",')],
    "a recovered record is not marked": [(WF, ", recovered_from_journal=True)", ")")],
    "a taken record id loses the record": [(WF, "            if self.evidence_sink.has_record(record.record_id):  # another", "            if False:  # another")],
    # recovery of many
    "one damaged journal stops the others": [(WF, "            except (TypeError, ValueError, SignatureUnavailable) as exc:  # one bad", "            except ZeroDivisionError as exc:  # one bad")],
    "problems are not reported": [(WF, "        if problems:\n            raise JournalCorrupt", "        if False:\n            raise JournalCorrupt")],
    "a dispatch without a stored record is skipped": [(WF, "            if stored is None:\n                raise JournalCorrupt(", "            if stored is None:\n                continue\n                raise JournalCorrupt(")],
    # X10
    "a cut-back journal runs again": [(WF, "        self._refuse_if_cut_back(intent, self.evidence_sink.journal_notes())\n", "")],
    "recovery does not report a cut-back journal": [(WF, "                self._refuse_if_cut_back(intent, notes)\n", "")],
    "recovery only looks at journals that exist": [(WF, '*(str(note.get("intent")) for note in notes)', "")],
    "a note without a digest protects nothing": [(WF, 'note.get("head") or note.get("attempt_id") for note in notes if note.get("intent") == intent', 'note["head"] for note in notes if note.get("intent") == intent and "head" in note')],
    "an anchored ledger is read from memory": [("anchored_file_ledger.py", "            return super().journal_notes()\n", "            return super().journal_notes()\n"),
                                              ("anchored_file_ledger.py", "        lock = self._locked()  # X9: from the file, for the reason given in contains()\n        try:\n            self._reload_locked()\n",
                                               "        lock = self._locked()\n        try:\n")],
    # receipts
    "the executor is not told its attempt": [(WF, 'getattr(self.executor, "execute_attempt", None)', "None")],
    "any receipt attests when nobody can verify it": [(WF, 'return False, "UNVERIFIED", ["the journal has no receipt verifier"]', 'return True, "", []')],
}

if __name__ == "__main__":
    sys.exit(check(MUTANTS, ["test_x9_joined.py"]))
