#!/usr/bin/env python3
"""SQ-1 D4/D5 (docs/SQ1_PREREG.md): does a reservation survive when only the block image at the moment of the effect does?

Creates its own small image files in a temporary directory and mounts only those. Needs Linux, root and loop devices.
The image is copied right after the simulated effect with no sync: what the filesystem had not yet written is lost.
A drive's own volatile cache is out of scope. Exit 0 D4 and D4c HELD | 1 REFUTED | 2 NOT RUN.
"""
import os
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sq1_sequence_fuzz as sq  # noqa: E402


def sh(*cmd):
    subprocess.run(cmd, check=True, capture_output=True, text=True)


def crash_and_retry(fs, tmp):
    img, copy = os.path.join(tmp, f"{fs}.img"), os.path.join(tmp, f"{fs}.copy")
    m1, m2 = os.path.join(tmp, f"{fs}1"), os.path.join(tmp, f"{fs}2")
    with open(img, "wb") as fh:
        fh.truncate(32 << 20)
    os.mkdir(m1), os.mkdir(m2)
    sh(f"mkfs.{fs}", "-q", img)
    target = sq.Target(os.path.join(tmp, f"{fs}.target"))  # outside the image: the world does not lose power
    sh("mount", "-o", "loop", img, m1)
    try:
        sq.FileReservations(os.path.join(m1, "res")).reserve("K", sq.LEASE)
        target.apply(0)
        with open(os.path.join(m1, "never_synced"), "w", encoding="utf-8") as fh:
            fh.write("x" * 100)
        shutil.copyfile(img, copy)  # the power fails here
    finally:
        sh("umount", m1)
    if fs == "ext2":  # no journal: a real machine would run fsck before mounting
        subprocess.run(["e2fsck", "-fy", copy], capture_output=True)
    sh("mount", "-o", "loop", copy, m2)
    try:
        lost = os.path.join(m2, "never_synced")
        control = not os.path.exists(lost) or os.path.getsize(lost) == 0
        res = os.path.join(m2, "res")
        found = sorted(os.path.splitext(f)[1] for f in os.listdir(res)) if os.path.isdir(res) else None
        state = sq.FileReservations(res).state("K")
        ctl = sq.Ctl(os.path.join(tmp, "fired"))
        ctl.attempt = 1
        try:
            sq.run_workflow(sq.Executor(target, ctl), sq.LedgerSink(sq.FileLedger(os.path.join(tmp, f"{fs}.jsonl"))),
                            sq.FileReservations(res), "r1", "K", 1)
            retry = "accepted"
        except ValueError as exc:
            retry = type(exc).__name__
    finally:
        sh("umount", m2)
    return {"files": found, "state": state, "retry": retry, "effects": len(target.attempts()), "unsynced_lost": control}


def main():
    if sys.platform != "linux" or os.geteuid() != 0:
        print("NOT RUN: needs Linux and root")
        return 2
    with tempfile.TemporaryDirectory() as tmp:
        try:
            ext4, ext2 = crash_and_retry("ext4", tmp), crash_and_retry("ext2", tmp)
        except (OSError, subprocess.CalledProcessError) as exc:
            print(f"NOT RUN: {exc} {getattr(exc, 'stderr', '')}")
            return 2
    print(f"kernel {os.uname().release}")
    print(f"ext4 {ext4}")
    print(f"ext2 {ext2}   (D5: not scored)")
    d4 = ext4["effects"] == 1 and ext4["retry"] == "ReservationRefused"
    print(f"  D4   {'HELD' if d4 else 'REFUTED'}")
    print(f"  D4c  {'HELD' if ext4['unsynced_lost'] else 'REFUTED'}")
    return 0 if d4 and ext4["unsynced_lost"] else 1


if __name__ == "__main__":
    sys.exit(main())
