"""sv.effect-receipt/1: an executor's signed, bound statement about one dispatched attempt (EX-1, docs/EX1_PREREG.md).

What a valid receipt establishes: the holder of a key listed for `executor_id` in the receipts trust store, under the
`sv-effect-receipt` namespace, stated `effect_result` about exactly this record, attempt, command and authorization.
What it does NOT establish: that the external effect happened (a receipt is the executor's attributable claim), or that the
executor who signed is the one that was dispatched (any listed executor_id attests; executor_key_id is not checked against the
key). INDEPENDENTLY_CONFIRMED needs an observer's claim; FINALIZED needs only a declared human: or observer: actor.

Purpose separation: receipts are signed and verified under NAMESPACE, packages under "sv-package". ssh-keygen binds the
namespace into the signature, so a signature made for one purpose does not verify for the other, even with the same key;
an allowed_signers line can also restrict a key to one namespace (`namespaces="sv-effect-receipt"`).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from typing import Any

from sovereign_veritas.evidence import canonical_json

SCHEMA = "sv.effect-receipt/1"
NAMESPACE = "sv-effect-receipt"
RESULTS = ("ATTESTED", "FAILED", "UNCONFIRMED")
BINDING = ("record_id", "attempt_id", "command_digest", "authorization_digest")
MAX_RECEIPT_BYTES = 64 * 1024  # canonical JSON, signature included; an ed25519 receipt is about 1 KiB
MAX_DEPTH = 32  # nested containers in a receipt; a receipt is flat unless effect_reference is not
# executor_id becomes an argument of ssh-keygen: no NUL, no leading "-", no principal-pattern characters.
EXECUTOR_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._@:+-]{0,255}")
FIELDS = frozenset({"schema", "receipt_id", "record_id", "attempt_id", "authorization_digest", "command_digest",
                    "executor_id", "executor_key_id", "effect_type", "effect_result", "effect_reference", "observed_at",
                    "prior_receipt_digest"})


class SignatureUnavailable(RuntimeError):
    """ssh-keygen is missing or failed to run: nothing can be attested (fail closed)."""


def _canon(value: Any) -> bytes:
    # evidence.canonical_json, the one canonicalization every digest uses (JG-2 P1), refusing NaN/Infinity.
    json.dumps(value, allow_nan=False)
    return canonical_json(value).encode("utf-8")


def deeper_than(value: Any, limit: int) -> bool:
    """Whether containers are nested more than `limit` deep. Python's own limit differs between versions, so without this one a
    receipt or a journal line at depth 1500 was valid on Python 3.12 and not on 3.11 (docs/EX1_RESULTS.md, addendum 2, N5; the
    package verifier got its MAX_JSON_DEPTH for the same reason)."""
    if not isinstance(value, (dict, list, tuple)):
        return False
    return limit == 0 or any(deeper_than(v, limit - 1) for v in (value.values() if isinstance(value, dict) else value))


def body_bytes(receipt: dict[str, Any]) -> bytes:
    """The signed bytes: canonical JSON of every field except the signature."""
    return _canon({k: v for k, v in receipt.items() if k != "signature"})


def receipt_digest(receipt: dict[str, Any]) -> str:
    json.dumps(receipt, allow_nan=False)
    return "sha256:" + hashlib.sha256(canonical_json(receipt).encode("utf-8")).hexdigest()


def problems(receipt: Any) -> list[str]:
    """Structural problems with a receipt, before any signature or binding check (closed schema). Never raises: a receipt this
    module cannot process is a bad receipt, not an error (EX-1 review F1)."""
    if not isinstance(receipt, dict):
        return ["receipt is not an object"]
    if deeper_than(receipt, MAX_DEPTH):
        return [f"receipt is nested more than {MAX_DEPTH} deep"]
    try:
        size = len(_canon(receipt))
    except (TypeError, ValueError) as exc:  # NaN, a lone surrogate, mixed keys, not JSON
        return [f"receipt has no canonical form ({type(exc).__name__})"]
    if size > MAX_RECEIPT_BYTES:
        return [f"receipt is {size} bytes, over the limit of {MAX_RECEIPT_BYTES}"]
    found = []
    keys = set(receipt) - {"signature"}
    if keys != FIELDS:
        missing, extra = sorted(FIELDS - keys), sorted(keys - FIELDS)
        found.append(f"fields: missing {missing}, unknown {extra}")
    if receipt.get("schema") != SCHEMA:
        found.append(f"schema {receipt.get('schema')!r}")
    if receipt.get("effect_result") not in RESULTS:
        found.append(f"effect_result {receipt.get('effect_result')!r}")
    for k in BINDING + ("receipt_id", "executor_id", "executor_key_id", "effect_type"):
        if not isinstance(receipt.get(k), str) or not receipt.get(k):
            found.append(f"{k} is not a non-empty string")
    if isinstance(receipt.get("executor_id"), str) and not EXECUTOR_ID.fullmatch(receipt["executor_id"]):
        found.append("executor_id is not 1 to 256 of A-Z a-z 0-9 . _ @ : + -, starting with a letter or digit")
    if not isinstance(receipt.get("signature"), str) or not receipt.get("signature"):
        found.append("no signature")
    elif not receipt["signature"].isascii():
        found.append("signature is not ASCII")
    return found


def _ssh_keygen() -> str:
    """Absolute path of ssh-keygen. The same rule as resolve_ssh_keygen in tools/verify_package.py, which stands alone and cannot
    share it: with an empty or relative PATH entry, shutil.which finds a program in the current directory, and a planted
    ./ssh-keygen that exits 0 made a junk receipt attest (docs/EX1_RESULTS.md, addendum 2, N2)."""
    exe = shutil.which("ssh-keygen")
    if exe is None:
        raise SignatureUnavailable("ssh-keygen not found")
    if not os.path.isabs(exe):
        raise SignatureUnavailable(f"ssh-keygen resolved to the relative path {exe!r}; refusing to run it")
    return exe


def sign_receipt(receipt: dict[str, Any], key_path: str) -> dict[str, Any]:
    """Return the receipt with an ssh signature over body_bytes() under NAMESPACE."""
    exe = _ssh_keygen()
    with tempfile.TemporaryDirectory() as tmp:
        body = os.path.join(tmp, "receipt")
        with open(body, "wb") as fh:
            fh.write(body_bytes(receipt))
        p = subprocess.run([exe, "-Y", "sign", "-f", key_path, "-n", NAMESPACE, body], capture_output=True, timeout=60)
        if p.returncode != 0:
            raise SignatureUnavailable(p.stderr.decode("utf-8", "replace").strip())
        with open(body + ".sig", encoding="ascii") as fh:
            return dict(receipt, signature=fh.read())


def verify_receipt(receipt: Any, *, expected: dict[str, str], allowed_signers: str) -> tuple[bool, str, list[str]]:
    """(attested, status, reasons). attested is True only for a structurally valid receipt, bound to `expected` on every
    BINDING field, with effect_result ATTESTED and a valid NAMESPACE signature by `executor_id` in `allowed_signers`.
    status is EFFECT_ATTESTED or EFFECT_UNCONFIRMED. A FAILED receipt is not evidence that nothing happened."""
    reasons = problems(receipt)
    if reasons:
        return False, "EFFECT_UNCONFIRMED", reasons
    for k in BINDING:
        if receipt[k] != expected.get(k):
            reasons.append(f"{k} does not bind: receipt {receipt[k]!r}, expected {expected.get(k)!r}")
    if reasons:
        return False, "EFFECT_UNCONFIRMED", reasons
    exe = _ssh_keygen()
    with tempfile.TemporaryDirectory() as tmp:
        sig = os.path.join(tmp, "receipt.sig")
        with open(sig, "w", encoding="ascii") as fh:
            fh.write(receipt["signature"])
        try:
            p = subprocess.run([exe, "-Y", "verify", "-f", allowed_signers, "-I", receipt["executor_id"], "-n", NAMESPACE,
                                "-s", sig], input=body_bytes(receipt), capture_output=True, timeout=60)
        except (OSError, subprocess.SubprocessError) as exc:
            raise SignatureUnavailable(str(exc)) from exc
    if p.returncode != 0:
        msg = (p.stderr or p.stdout).decode("utf-8", "replace").strip().splitlines()
        return False, "EFFECT_UNCONFIRMED", [f"signature: {msg[0] if msg else 'ssh-keygen exit ' + str(p.returncode)}"]
    if receipt["effect_result"] != "ATTESTED":
        return False, "EFFECT_UNCONFIRMED", [f"executor reports {receipt['effect_result']} (not evidence of no effect)"]
    return True, "EFFECT_ATTESTED", []
