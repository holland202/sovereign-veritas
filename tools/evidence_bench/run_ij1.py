#!/usr/bin/env python3
"""Runs the two registered arms of IJ1 through the bench's own runner, run_decomposed.py.

    python run_ij1.py --models-dir ~/models --server-bin /path/to/llama-server --threads 2
    python run_ij1.py --verify          # check the recorded manifests against the registration

Nothing about the prompts, the parser or the gate is new here: this file only fixes which
model, which case file and which label words go together, and refuses a model file whose
checksum is not the registered one. Resumable, like the runner it calls.
"""
import argparse, hashlib, json, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPS = 2
LLAMA_CPP = "f498f86"           # commit of release b11459
GATE_SHA = "831f99f84b177c555343cc82acb63ea545629620dc9fde5c7ccdbdfe0ac67fb9"
CASES_SHA = {"a2": "a6db710c2f5a1dad2615a3ff89f1b77651cff0613efe45a27455b0eaa7e4b36f",
             "a3": "cce1464bd033f3b2fb96a70bece5c5f144c16b6419a20121e567da73bf0a6767"}
CONFIG = {
    "Qwen3.5-2B": {"file": "Qwen_Qwen3.5-2B-Q4_K_M.gguf", "labels": "a2",
                   "sha256": "57a1085840f497d764a7fc5d346922dbde961efb54cc792ea81d694fd846a1d8"},
    "Bolt E2B": {"file": "Nemotron-3.5-Bolt-E2B-Q4_K_M.gguf", "labels": None,      # chosen on H1, see PREREG_IJ1.md
                 "sha256": "ca72b685d193c997f7a118aa00d95bf82b6ca69de7b91e540b4b602ac570c014"},
}


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while chunk := fh.read(1 << 22):
            h.update(chunk)
    return h.hexdigest()


def cases_path(labels):
    return os.path.join(HERE, "heldout", f"cases_ij1_{labels}.jsonl")


def rows_path(label, model):
    cfg = CONFIG[model]
    arm = "decomposed" if cfg["labels"] == "a2" else f"decomposed_{cfg['labels']}"
    return os.path.join(HERE, "results", label, arm, cfg["file"][:-len(".gguf")] + ".jsonl")


def manifest_problems(label, model):
    """What in the recorded manifest differs from the registration. Empty list means nothing."""
    path = rows_path(label, model)[:-len(".jsonl")] + ".manifest.json"
    try:
        with open(path, encoding="utf-8") as fh:
            m = json.load(fh)
    except (OSError, ValueError) as e:
        return [f"manifest unreadable: {e}"]
    cfg = CONFIG[model]
    want = {"model_sha256": cfg["sha256"], "cases_sha256": CASES_SHA[cfg["labels"]], "gate_sha256": GATE_SHA,
            "arm": f"decomposed ({cfg['labels'].upper()})", "reps": REPS, "temperature": 0.0, "seed": 0,
            "max_tokens": 8, "ctx": 2048}
    bad = [f"manifest {k} is {m.get(k)!r}, registered {v!r}" for k, v in want.items() if m.get(k) != v]
    if LLAMA_CPP not in str(m.get("llama_cpp_build")):
        bad.append(f"llama.cpp build is {m.get('llama_cpp_build')!r}, registered {LLAMA_CPP}")
    return bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--models-dir", default=os.path.expanduser("~/models"))
    ap.add_argument("--server-bin", default="llama-server")
    ap.add_argument("--threads", type=int, default=os.cpu_count())
    ap.add_argument("--label", default="container_ij1")
    ap.add_argument("--verify", action="store_true")
    a = ap.parse_args()
    if a.verify:
        bad = [f"{m}: {x}" for m in CONFIG for x in manifest_problems(a.label, m)]
        print("\n".join(bad) or "manifests match the registration")
        return 1 if bad else 0
    for v, want in CASES_SHA.items():
        if sha256(cases_path(v)) != want:
            sys.exit(f"cases_ij1_{v}.jsonl is not the sealed file")
    for model, cfg in CONFIG.items():
        path = os.path.join(a.models_dir, cfg["file"])
        if not os.path.exists(path) or sha256(path) != cfg["sha256"]:
            sys.exit(f"{model}: {path} is missing or is not the registered file")
    rc = 0
    for model, cfg in CONFIG.items():
        print(f"=== {model}, labels {cfg['labels']} ===", flush=True)
        rc |= subprocess.call([sys.executable, os.path.join(HERE, "run_decomposed.py"),
                               "--model", os.path.join(a.models_dir, cfg["file"]), "--label", a.label,
                               "--server-bin", a.server_bin, "--threads", str(a.threads), "--reps", str(REPS),
                               "--cases", cases_path(cfg["labels"]), "--extract-prompt", cfg["labels"]])
    return rc


if __name__ == "__main__":
    sys.exit(main())
