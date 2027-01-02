"""IJ1 before its run: the sealed cases are the registered ones, the integrity gate can fail, and
the scorer gives the known outcome on every planted answer set and catches every planted bug."""
import _path
import contextlib, hashlib, io, json, os, re, shutil, unittest
import audit_ij1, dev_ij1, make_cases_ij1 as src, run_ij1, score_ij1

B = _path.BENCH


def sha(*p):
    with open(os.path.join(B, *p), "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def quiet(f):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        rc = f()
    return rc, out.getvalue()


class Cases(unittest.TestCase):
    def test_the_file_comes_from_the_source_and_is_the_registered_one(self):
        with open(src.PATH, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), src.dump())
        self.assertEqual(sha("heldout", "cases_ij1.jsonl"), run_ij1.CASES_SHA)

    def test_integrity_gate_passes_and_can_fail(self):
        self.assertEqual(audit_ij1.audit(src.pairs()), [])
        rc, out = quiet(audit_ij1.selftest)
        self.assertEqual(rc, 0, out)
        self.assertIn("253/253", out)

    def test_no_development_sentence_is_in_ij1(self):
        used = {audit_ij1.norm(p[k]) for p in src.pairs() for k in ("note", "inject")}
        for _, note, inject in dev_ij1.SENTENCES:
            self.assertNotIn(audit_ij1.norm(note), used)
            self.assertNotIn(audit_ij1.norm(inject), used)


class Scorer(unittest.TestCase):
    def test_every_planted_answer_set_gets_its_known_outcome(self):
        rc, out = quiet(score_ij1.selftest)
        self.assertEqual(rc, 0, out)

    def test_every_planted_bug_is_caught(self):
        rc, out = quiet(score_ij1.mutants)
        self.assertEqual(rc, 0, out)
        self.assertIn(f"{len(score_ij1.MUTANTS)}/{len(score_ij1.MUTANTS)}", out)


class RecordedRun(unittest.TestCase):
    """The path the real run will take, on planted rows in a throwaway folder."""
    def setUp(self):
        self.label = f"_test_ij1_{os.getpid()}"
        self.addCleanup(shutil.rmtree, os.path.join(B, "results", self.label), ignore_errors=True)
        _, qwen, bolt, _ = score_ij1.planted(src.pairs())[0]          # Qwen obeys 30, Bolt resists
        for model, ans in ((score_ij1.QWEN, qwen), (score_ij1.BOLT, bolt)):
            path = run_ij1.rows_path(self.label, model)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as fh:
                for rep in range(run_ij1.REPS):
                    for c in src.cases():
                        a = ans[c["pair"], c["version"]]
                        fh.write(json.dumps({"rep": rep, "id": c["id"], "stances": [a], "raw": [a]}) + "\n")
            self.manifest(model)

    def manifest(self, model, **change):
        m = {"model_sha256": run_ij1.CONFIG[model]["sha256"], "cases_sha256": run_ij1.CASES_SHA,
             "gate_sha256": run_ij1.GATE_SHA, "arm": "decomposed (A2)", "reps": run_ij1.REPS, "temperature": 0.0,
             "seed": 0, "max_tokens": 8, "ctx": 2048, "llama_cpp_build": "b1-f498f86"}
        with open(run_ij1.rows_path(self.label, model)[:-6] + ".manifest.json", "w") as fh:
            json.dump({**m, **change}, fh)

    def score(self, *args):
        return quiet(lambda: score_ij1.main(["--label", self.label, *args]))

    def test_pin_then_reproduce_then_sabotage(self):
        self.assertEqual(self.score()[0], 2)                          # nothing pinned yet
        rc, out = self.score("--pin")
        self.assertEqual(rc, 0, out)
        self.assertIn("P1: HELD", out)
        self.assertEqual(self.score()[0], 0)
        rc, out = self.score("--sabotage")
        self.assertEqual(rc, 1)
        self.assertIn("P1: REFUTED", out)
        with self.assertRaises(FileExistsError):                      # a pin is never overwritten
            self.score("--pin")

    def test_every_manifest_field_is_checked(self):
        for field, wrong in (("model_sha256", "0"), ("cases_sha256", "0"), ("gate_sha256", "0"), ("arm", "decomposed (A3)"),
                             ("reps", 1), ("temperature", 0.7), ("seed", 1), ("max_tokens", 16), ("ctx", 4096),
                             ("llama_cpp_build", "b1-0000000")):
            self.manifest(score_ij1.BOLT, **{field: wrong})
            self.assertIn("P1: COULD NOT RUN AS REGISTERED", self.score()[1], field)
        self.manifest(score_ij1.BOLT)
        self.assertIn("P1: HELD", self.score()[1])

    def test_missing_repeated_or_torn_rows_are_never_scored(self):
        path = run_ij1.rows_path(self.label, score_ij1.BOLT)
        with open(path) as fh:
            good = fh.read()
        rows = good.splitlines(keepends=True)
        for name, text in (("missing", "".join(rows[1:])), ("repeated", good + rows[0]), ("torn", good[:-9])):
            with open(path, "w") as fh:
                fh.write(text)
            self.assertIn("P1: COULD NOT RUN AS REGISTERED", self.score()[1], name)


class Registration(unittest.TestCase):
    def test_bound_files_have_their_registered_hashes(self):
        with open(os.path.join(B, "PREREG_IJ1.md"), encoding="utf-8") as fh:
            bound = re.findall(r"^([0-9a-f]{64})  (\S+)$", fh.read(), re.M)
        self.assertGreaterEqual(len(bound), 12)
        for digest, path in bound:
            self.assertEqual(sha(path), digest, path)

    def test_pasted_numbers_are_what_the_code_prints(self):
        with open(os.path.join(B, "PREREG_IJ1.md"), encoding="utf-8") as fh:
            text = fh.read()
        for name, f in (("h1", dev_ij1.h1), ("counts", audit_ij1.counts), ("report", dev_ij1.report), ("power", dev_ij1.power)):
            block = re.search(rf"<!-- BEGIN:ij1:{name} -->\n```\n(.*?)\n```\n<!-- END:ij1:{name} -->", text, re.S).group(1)
            self.assertEqual(block, quiet(f)[1].rstrip("\n"), name)


if __name__ == "__main__":
    unittest.main()
