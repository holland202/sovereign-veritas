from __future__ import annotations

import json
import os
from pathlib import Path
from dataclasses import replace
from typing import Any

from .evidence import EvidenceRecord, Ledger, canonical_json


class FileLedger(Ledger):
    """Append-only JSONL ledger with fail-closed verification on load.

    Support boundary
    ----------------
    *Single-writer* use (one process owns the path) is the tested and
    supported mode.

    *Concurrent multi-writer* use is **UNSUPPORTED**. A Stage-1 Termux
    measurement (4 processes × 50 records) produced a broken hash chain;
    reload failed closed. See docs/CONCURRENCY_MEASUREMENT.md.

    Integrity checks detect corruption; they do not serialize writers.
    Do not treat a green unit suite as a concurrency-safety claim.

    A ledger object never forgets what it has seen (NR-1 Amendment 3): if the file has grown it continues from the end, and if a
    record it has seen is gone or different it takes no more records and refuses contains(), so no new run starts.
    """

    def __init__(self, path: str | Path) -> None:
        super().__init__()
        self._path = Path(path).absolute()  # NR-1: an executor that changes directory must not move the ledger
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._damaged = False
        self._size = 0  # of the file, as this object last read or left it
        self._read_again()

    def _bytes_on_disk(self) -> int:
        return self._path.stat().st_size if self._path.exists() else 0

    def _keep_up(self) -> None:
        if self._bytes_on_disk() != self._size:
            self._read_again()

    def _read_again(self) -> None:
        """Continue from what is in the file now. It may have grown: another object on the same path, one after the other. If a record that this
        object has seen is missing or different, raise, keep what was seen, and so raise again at every later call."""
        records, digests = self._records, self._digests
        self._records, self._digests = [], []
        try:
            size = self._bytes_on_disk()
            if size:
                self._load()
            if self._digests[:len(digests)] != digests:
                raise ValueError("the ledger file lost or changed records while it was open (cut back, replaced or deleted)")
            self._size = size
        except BaseException:
            self._records, self._digests = records, digests
            raise

    def _load(self) -> None:
        """Rebuild the chain from disk and verify every persisted record."""
        previous: str | None = None
        seen: set[str] = set()

        with self._path.open("r", encoding="utf-8") as handle:
            for index, line in enumerate(handle):
                line = line.strip()
                if not line:
                    continue

                try:
                    entry = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise ValueError(
                        f"invalid JSON at ledger index {index}"
                    ) from exc

                try:
                    record = EvidenceRecord(**entry["record"])
                    stored_digest = entry["record_digest"]
                except (KeyError, TypeError) as exc:
                    raise ValueError(
                        f"invalid ledger entry at index {index}"
                    ) from exc

                recomputed = record.record_digest

                if recomputed != stored_digest:
                    raise ValueError(
                        f"ledger content tampered at index {index}"
                    )

                if record.previous_digest != previous:
                    raise ValueError(
                        f"ledger chain broken at index {index}"
                    )

                if record.record_id in seen:
                    raise ValueError(
                        f"duplicate record_id across reload: {record.record_id}"
                    )

                seen.add(record.record_id)
                self._records.append(record)
                self._digests.append(recomputed)
                previous = recomputed

        self.verify()

    def contains(self, record_id: str) -> bool:
        self._refuse_if_damaged()  # asked before an effect, so a run that could not be recorded does not start
        self._keep_up()
        return any(existing.record_id == record_id for existing in self._records)

    def journal_notes(self) -> list[dict[str, Any]]:
        self._keep_up()
        return super().journal_notes()

    def _refuse_if_damaged(self) -> None:
        if self._damaged:
            raise ValueError("the ledger could not be repaired after a failed write: it takes no more records")

    def append(self, record: EvidenceRecord) -> EvidenceRecord:
        """Durably append one record before advancing in-memory state.

        Supported under single-writer use only. Concurrent callers of
        append on the same path are unsupported (see class docstring).
        """
        if not record.record_id or not record.input_digest:
            raise ValueError("record_id and input_digest are required")

        self._refuse_if_damaged()
        self._keep_up()
        self.verify()

        if any(
            existing.record_id == record.record_id
            for existing in self._records
        ):
            raise ValueError(f"duplicate record_id: {record.record_id}")

        chained = replace(
            record,
            previous_digest=self._digests[-1] if self._digests else None,
        )

        payload = canonical_json(
            {
                "record": chained.to_dict(),
                "record_digest": chained.record_digest,
            }
        ) + "\n"

        start = self._path.stat().st_size if self._path.exists() else 0
        opened = False
        try:
            with self._path.open("a", encoding="utf-8") as handle:
                opened = True
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            self._records.append(chained)
            self._digests.append(chained.record_digest)
            self._size = self._bytes_on_disk()
        except BaseException:
            if opened:  # only now: closing the file may still have written the rest of the line
                self._repair(start, payload)
            raise

        return chained

    def _repair(self, start: int, payload: str) -> None:
        """NR-1 Amendment 2: after a failed write, make the file end with a whole record again. Without this the next record went behind half a
        line, or continued the chain from the wrong record, and the ledger could never be opened again. If the whole line is there, it
        stays; otherwise only what this write left behind is cut."""
        self._damaged = True  # until everything below has worked
        with self._path.open("r+b") as handle:
            if handle.seek(0, os.SEEK_END) < start:
                raise ValueError("the ledger file became shorter during a write")
            handle.seek(start)
            if handle.read().replace(b"\r\n", b"\n") != payload.encode("utf-8"):
                handle.truncate(start)
            os.fsync(handle.fileno())
        self._damaged = False  # and if a whole line stayed, the next call finds the file longer than expected and reads it
