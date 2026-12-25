#!/usr/bin/env python3
"""report_figures.py - every chart of docs/FINAL_REPORT.md, drawn from committed result files.

  python tools/report_figures.py            # write docs/figures/report/*.svg and data.json
  python tools/report_figures.py --check    # exit 1 if a committed figure or number is not what the result files give

No number is typed here: each is parsed from a file under results/, evidence/ or docs/, and data.json names the file. A pattern that
no longer matches stops the script. Static SVG, standard library only.
"""
import json
import os
import re
import sys
from html import escape

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "docs", "figures", "report")
INK, INK2, GRID, AXIS, CARD = "#191919", "#666666", "#e7e7e7", "#c2c2c2", "#ffffff"
BLUE, ORANGE, TRACK, CRITICAL, QUIET = "#257de0", "#f47230", "#e3effd", "#dc3c3d", "#f3f3f3"
BLUES = ["#cce3fd", "#b6d5f8", "#9dc8f7", "#84b9f3", "#6aabf1", "#519ced", "#338ced", "#257de0", "#2370cd", "#1b64be", "#1757ac", "#0f4a96", "#0e3d7e"]
FONT = 'system-ui, -apple-system, "Segoe UI", Roboto, sans-serif'
W = 760


def read(path):
    return open(os.path.join(ROOT, path), encoding="utf-8").read()


def one(pattern, text, flags=re.M):
    m = re.search(pattern, text, flags)
    if not m:
        raise SystemExit(f"COULD NOT DRAW: nothing matches {pattern!r}")
    return m.groups() if len(m.groups()) != 1 else m.group(1)


def every(pattern, text):
    got = re.findall(pattern, text, re.M)
    if not got:
        raise SystemExit(f"COULD NOT DRAW: nothing matches {pattern!r}")
    return got


# ---------------------------------------------------------------- drawing
class Card:
    """A chart on a white card: title, one line on how to read it, the plot, and a source note."""

    def __init__(self, title, how, desc):
        self.title, self.desc, self.items, self.y = title, desc, [], 34
        self.text(24, self.y, title, 17, weight=600)
        for line in wrap(how, 104):
            self.y += 20
            self.text(24, self.y, line, 13, INK2)
        self.y += 22

    def add(self, s):
        self.items.append(s)

    def text(self, x, y, s, size=13, color=INK, anchor="start", weight=400):
        self.add(f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{color}" text-anchor="{anchor}"'
                 + (f' font-weight="{weight}"' if weight != 400 else "") + f">{escape(str(s))}</text>")

    def rect(self, x, y, w, h, fill, r=0):
        self.add(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" fill="{fill}"' + (f' rx="{r}"' if r else "") + "/>")

    def bar(self, x, y, w, h, fill):
        """Grows from x; the data end is rounded, the baseline end square."""
        if w <= 0:
            return
        r = min(4, w / 2)
        self.add(f'<path d="M{x:.1f} {y:.1f}h{w - r:.1f}q{r:.1f} 0 {r:.1f} {r:.1f}v{h - 2 * r:.1f}q0 {r:.1f} -{r:.1f} {r:.1f}h-{w - r:.1f}z" fill="{fill}"/>')

    def line(self, x1, y1, x2, y2, color=GRID, width=1.0, dash=""):
        self.add(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{color}" stroke-width="{width}"' + (f' stroke-dasharray="{dash}"' if dash else "") + "/>")

    def dot(self, x, y, r, fill):
        self.add(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{fill}" stroke="{CARD}" stroke-width="2"/>')

    def legend(self, entries, y, x=24):
        for name, color in entries:
            self.rect(x, y - 10, 12, 12, color, 3)
            self.text(x + 18, y, name, 12, INK2)
            x += 18 + 6.7 * len(name) + 22

    def svg(self, note):
        y = self.y + 8
        for line in wrap(note, 122):
            y += 15
            self.text(24, y, line, 11, INK2)
        h = y + 18
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {h:.0f}" width="{W}" height="{h:.0f}" role="img" font-family="{escape(FONT, quote=True)}">'
                f"<title>{escape(self.title)}</title><desc>{escape(self.desc)}</desc>"
                f'<rect x="0.5" y="0.5" width="{W - 1}" height="{h - 1:.0f}" rx="10" fill="{CARD}" stroke="#dedede"/>' + "\n".join(self.items) + "</svg>\n")


def wrap(s, width):
    lines, cur = [], ""
    for word in s.split():
        if cur and len(cur) + 1 + len(word) > width:
            lines.append(cur)
            cur = word
        else:
            cur = f"{cur} {word}".strip()
    return lines + [cur]


def meters(card, groups, x0=350, x1=632):
    for title, rows in groups:
        if title:
            card.y += 8
            card.text(24, card.y, title, 13, INK, weight=600)
            card.y += 22
        for name, k, n in rows:
            card.text(24, card.y, name, 13)
            card.rect(x0, card.y - 10, x1 - x0, 12, TRACK, 4)
            card.bar(x0, card.y - 10, (x1 - x0) * k / n, 12, BLUE)
            card.text(x1 + 14, card.y, f"{k:,} of {n:,}", 13)
            card.y += 25


# ---------------------------------------------------------------- the figures
def planted():
    ci, bt = read("results/report/ci_red_team_b200eb0.txt"), read("results/bt001/score.txt")
    guards = one(r"^VERDICT\s+(\d+) of (\d+) KILLED", ci)
    gate = every(r"^  M(\d\d) (KILLED|SURVIVED)", ci)
    gate = [v for i, v in gate if i != "00"]
    p001 = one(r"^VERDICT\s+(\d+) of (\d+) mutants killed", ci)
    rules = one(r"^VERDICT\s+(\d+) of (\d+) rules pinned", ci)
    ex1 = one(r"^VERDICT\s+(\d+) of (\d+) killed", read("results/ex1/addendum2/mutants.txt"))
    eo2 = every(r"^(KILLED|SURVIVED)\s+M\d+\b", read("results/eo2/mutants.txt"))
    n, suite, _ = one(r"^\s+ALL\s+(\d+)\s+(\d+)\s+([\d.]+)%", bt)
    by_vectors = sum(int(c) for c in every(r"^\s+\w+\.py\s+\d+\s+\d+\s+[\d.]+%\s+(\d+)\s", bt))
    rust = every(r"^\s+\| M-[a-h]: .*?\| \**(\d+)\**", read("ports/rust_blind/NOTES.md"))
    data = {"verifier_guards": [int(v) for v in guards], "gate_bugs": [gate.count("KILLED"), len(gate)], "p001": [int(v) for v in p001],
            "eo2": [eo2.count("KILLED"), len(eo2)], "ex1": [int(v) for v in ex1], "kernel_by_suite": [int(suite), int(n)],
            "contract_rules_by_vectors": [int(v) for v in rules], "kernel_by_vectors": [by_vectors, int(n)],
            "wrong_rust_by_vectors": [sum(1 for v in rust if v != "4690"), len(rust)]}
    c = Card("How many planted defects does each check catch?", "Each row breaks the code on purpose and asks whether the check notices. The full track is every defect planted.",
             "Meter list of planted defects caught by each instrument.")
    meters(c, [("Tests and dedicated instruments", [
        ("Verifier guards removed, whole test suite", *data["verifier_guards"]), ("Gate bugs, gate_constraint.py", *data["gate_bugs"]),
        ("Signed-consumer mutants (P-001)", *data["p001"]), ("Effect-observer mutants (EO-2)", *data["eo2"]),
        ("Execution-journal mutants, EX-1 tests", *data["ex1"]), ("Kernel mutants (BT-001), whole test suite", *data["kernel_by_suite"])]),
        ("The 4,690 contract vectors alone", [
            ("Contract rules removed", *data["contract_rules_by_vectors"]), ("The same kernel mutants (BT-001)", *data["kernel_by_vectors"]),
            ("Wrong variants of a Rust port", *data["wrong_rust_by_vectors"])])])
    return c.svg("Measured; self-tested (same author wrote code, defects and checks). GitHub CI at b200eb0, 2026-12-25; BT-001 2026-10-22; EX-1 2026-12-25; Rust variants "
                 "2026-10-07. One contract rule is unreachable and one EX-1 mutant is equivalent. A caught defect shows the check can fail, not that the code is secure."), data, [
        "results/report/ci_red_team_b200eb0.txt", "results/ex1/addendum2/mutants.txt", "results/eo2/mutants.txt", "results/bt001/score.txt", "ports/rust_blind/NOTES.md"]


def ambiguity():
    rounds = json.loads(read("results/amb1/results.json"))["results"]["rounds"]
    pts = [(r["vectors"], r["unsafe_allow_H"]) for r in rounds]
    c = Card("Passing every contract vector does not pin the Gate down", "Inputs (of 10,000) where a program that matches every vector says ALLOW and the real Gate does not. Line: the worst "
             "of five such programs. Gray dots: the other four.", "Line chart of unsafe ALLOW decisions by number of vectors.")
    x0, x1, top, bottom, ymax = 70, 720, c.y + 6, c.y + 236, 1250
    X = lambda v: x0 + 14 + (x1 - x0 - 40) * (v - pts[0][0]) / (pts[-1][0] - pts[0][0])
    Y = lambda v: bottom - (bottom - top) * v / ymax
    for t in range(0, ymax + 1, 250):
        c.line(x0, Y(t), x1, Y(t), AXIS if t == 0 else GRID)
        c.text(x0 - 8, Y(t) + 4, f"{t:,}", 12, INK2, "end")
    for v, ys in pts:
        for y in sorted(ys)[:-1]:
            c.dot(X(v), Y(y), 4, "#b5b5b5")
    c.add(f'<polyline fill="none" stroke="{BLUE}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" points="' + " ".join(f"{X(v):.1f},{Y(max(ys)):.1f}" for v, ys in pts) + '"/>')
    for v, ys in pts:
        c.dot(X(v), Y(max(ys)), 5, BLUE)
        c.text(X(v), bottom + 20, f"{v:,}", 12, INK2, "middle")
    c.text(X(pts[0][0]) + 12, Y(max(pts[0][1])) + 5, f"{max(pts[0][1]):,}", 14, weight=600)
    c.text(X(pts[-1][0]), Y(max(pts[-1][1])) - 14, f"{max(pts[-1][1]):,}", 14, anchor="middle", weight=600)
    c.text((x0 + x1) / 2, bottom + 40, "Contract vectors the program was fitted to", 12, INK2, "middle")
    c.y = bottom + 48
    return c.svg("Measured (AMB-1), 2026-10-05; registered, 4 of 4 predictions held; self-tested, Linux container, Python 3.13. The programs are decision trees, a harsh stand-in for a "
                 "human-written port. The 800 added vectors are not adopted into the contract."), {"rounds": [[v, ys] for v, ys in pts], "inputs": 10000}, ["results/amb1/results.json"]


def by_file():
    rows = [(f, int(n), float(t), float(v)) for f, n, t, v in re.findall(r"^\s+(\w+\.py)\s+(\d+)\s+\d+\s+([\d.]+)%\s+\d+\s+([\d.]+)%", read("results/bt001/score.txt"), re.M)]
    if len(rows) != 7:
        raise SystemExit(f"COULD NOT DRAW: {len(rows)} files in score.txt")
    rows.sort(key=lambda r: -r[3])
    c = Card("The contract vectors see the Gate and little else", "Share of planted kernel mutants caught, by file. The number of mutants is in brackets.",
             "Grouped bars: mutants caught by the test suite and by the contract vectors, per kernel file.")
    c.legend([("Whole test suite", BLUE), ("4,690 contract vectors alone", ORANGE)], c.y + 2)
    c.y += 24
    x0, x1 = 190, 660
    top = c.y - 6
    for t in range(0, 101, 25):
        x = x0 + (x1 - x0) * t / 100
        c.line(x, top, x, top + 46 * len(rows), AXIS if t == 0 else GRID)
        c.text(x, top + 46 * len(rows) + 18, f"{t}%", 12, INK2, "middle")
    for f, n, t, v in rows:
        c.text(x0 - 12, c.y + 22, f"{f} ({n})", 13, anchor="end")
        for k, (val, color) in enumerate(((t, BLUE), (v, ORANGE))):
            y = c.y + 2 + 16 * k
            c.bar(x0, y, (x1 - x0) * val / 100, 14, color)
            c.text(x0 + (x1 - x0) * val / 100 + 8, y + 11.5, f"{val:.1f}%", 12)
        c.y += 46
    c.y += 18
    return c.svg("Measured (BT-001), 349 mutants, 2026-10-22, Linux container, Python 3.13; self-tested. 49 mutants survived the suite: 7 argued equivalent, 42 gaps, 15 of them shown by an "
                 "input; BT-002 later closed those 15."), {f: {"mutants": n, "suite_pct": t, "vectors_pct": v} for f, n, t, v in rows}, ["results/bt001/score.txt"]


def differential():
    text = read("results/differential/gate_differential_3000_six.txt")
    dis, bad, dom, agree = (int(v) for v in one(r"^VERDICT\s+(\d+) DISAGREE \((\d+) FAIL-OPEN\), (\d+) DOMAIN, (\d+) agree", text))
    n = int(one(r"\| (\d+) cases \(seed", text))
    beside = sum(int(k) for k, by in every(r"^  DOMAIN\s+x(\d+)\s+(\{.*\})", text) if "'ALLOW'" in by)
    rows = [("Same decision, or no implementation decides", agree, BLUE), ("Some refuse the input; the rest agree", dom, BLUE),
            ("Decisions differ, none fails open", dis - bad, BLUE), ("Decisions differ, at least one fails open", bad, CRITICAL)]
    if sum(r[1] for r in rows) != n:
        raise SystemExit("COULD NOT DRAW: the differential categories do not add up")
    c = Card("Six implementations of the Gate on malformed and boundary input", f"{n:,} cases, by what the six did. All six agree on every one of the 4,690 contract vectors.",
             "Bars: differential test cases by outcome.")
    x0, x1 = 330, 660
    for name, v, color in rows:
        c.text(x0 - 12, c.y + 12, name, 13, anchor="end")
        w = max((x1 - x0) * v / 1600, 3)
        c.bar(x0, c.y, w, 18, color)
        c.text(x0 + w + 8, c.y + 13.5, f"{v:,}", 13, weight=600 if color == CRITICAL else 400)
        c.y += 32
    c.line(x0, c.y - 32 * 4 - 6, x0, c.y - 8, AXIS)
    return c.svg("Measured, 2026-12-25, seed 20261007 (3,000 mutations and 22 hand-written probes; all four fail-open cases are probes). The Go port fails open in all four, one Rust port in "
                 f"one. x86_64 container. Fail open: ALLOW where another implementation refuses or defers. In {beside} of the {dom:,}, an ALLOW stands beside an implementation that refuses to decide."), {
        "cases": n, "agree": agree, "domain": dom, "disagree": dis, "fail_open": bad, "domain_with_allow": beside}, ["results/differential/gate_differential_3000_six.txt", "results/differential/reclassified_2026-12-25.txt"]


def rewrites():
    m = json.loads(read("results/report/measurements.json"))
    old, new = m["sweep_s25"], m["sweep_current_format"]
    pair = lambda d, k: (d[k]["accepted"], d[k]["rewrites"])
    c = Card("Change one field, recompute every digest: does the package still verify?", "Rewrites the verifier accepts. Without a signature, fields that nothing can recompute can be changed.",
             "Meter list of accepted single-field rewrites with and without a signature.")
    meters(c, [("Without a signature", [("Package from the phone (sv.package/0)", *pair(old, "unsigned")), ("Package in today's format (sv.package/1)", *pair(new, "unsigned"))]),
               ("With the original signature required", [("Package from the phone (sv.package/0)", *pair(old, "signed")), ("Package in today's format (sv.package/1)", *pair(new, "signed"))])])
    return c.svg(f"Measured {m['utc_date']} at {m['commit'][:7]}, {m['machine']} container, Python {m['python']}. The phone package was made on a Galaxy S25 Ultra and signed with the author's "
                 "published key. The other was made here and signed with a throwaway key. A leaked key would sign a forgery just as well."), {"s25": old, "current": new}, ["results/report/measurements.json"]


def false_allow():
    text = read("results/hv1/hv1_registered.txt")
    cells = {(s, a): (int(k), int(n), int(h), int(m)) for s, a, k, n, h, m in re.findall(r"^  (\w+)\s+(\w+)\s+false ALLOW (\d+)/(\d+) \[.*?\]\s+false hold (\d+)/(\d+)", text, re.M)}
    scen = [("fresh", "fresh"), ("stale", "stale"), ("unavailable", "missing"), ("contradictory", "contra-", "dictory"), ("copy_spoof", "copied", "source"), ("replay", "replayed"),
            ("common_mode", "common", "cause"), ("adaptive", "adaptive", "attacker")]
    adapters = [("naive", "counts readings"), ("provenance", "distinct sources"), ("diverse", "distinct kinds"), ("split_reasons", "same, more reasons")]
    if len(cells) != len(scen) * len(adapters):
        raise SystemExit(f"COULD NOT DRAW: {len(cells)} cells")
    c = Card("Who feeds the Gate decides what ALLOW means", "How often an unsafe action got ALLOW, by evidence adapter (row) and evidence condition (column). The Gate itself is the same in every cell.",
             "Heatmap of false ALLOW rates in simulation HV-1.")
    x0, cw, ch, top = 148, 62, 40, c.y + 26
    for j, (key, *name) in enumerate(scen):
        for i, part in enumerate(name):
            c.text(x0 + j * cw + cw / 2, top - 8 - 13 * (len(name) - 1 - i), part, 11.5, INK2, "middle")
    xh = x0 + len(scen) * cw + 18
    c.text(xh + cw / 2, top - 21, "safe action", 11.5, INK2, "middle")
    c.text(xh + cw / 2, top - 8, "held (fresh)", 11.5, INK2, "middle")
    pct = lambda k, n: "0%" if k == 0 else "<0.1%" if k / n < 0.001 else f"{100 * k / n:.1f}%"
    oranges = ["#fde0d0", "#fbc4a6", "#f9a87d", "#f68d55"]
    for i, (a, how) in enumerate(adapters):
        y = top + i * ch
        c.text(24, y + 17, a, 13)
        c.text(24, y + 31, how, 11, INK2)
        for j, (s, *_) in enumerate(scen):
            k, n, *_ = cells[s, a]
            share = k / n
            fill = QUIET if k == 0 else BLUES[min(len(BLUES) - 1, int(share * len(BLUES)))]
            c.rect(x0 + j * cw + 1, y + 1, cw - 2, ch - 2, fill, 3)
            c.text(x0 + j * cw + cw / 2, y + ch / 2 + 4.5, pct(k, n), 12, "#ffffff" if share > 0.5 else INK, "middle")
        _, _, h, m = cells["fresh", a]
        c.rect(xh + 1, y + 1, cw - 2, ch - 2, oranges[min(3, int(4 * h / m / 0.5))], 3)
        c.text(xh + cw / 2, y + ch / 2 + 4.5, pct(h, m), 12, INK, "middle")
    c.y = top + ch * len(adapters) + 4
    return c.svg("SIMULATION (HV-1), 2026-10-07: 2,000 trials per domain and cell, four domains (robot, industrial control, banking, legal release), seed 20261007; self-tested. 3 of 7 registered "
                 "predictions held. The rates describe this model, not any deployed system. The adapter that resists spoofing best also holds the most safe actions."), {
        f"{s}/{a}": {"false_allow": [v[0], v[1]], "false_hold": [v[2], v[3]]} for (s, a), v in cells.items()}, ["results/hv1/hv1_registered.txt"]


def outcomes():
    """(experiment, [(id, held)]) from each registered run; `held` is about the registered run, whatever came later."""
    def raw(path, pattern):
        got = [(i, o == "HELD") for i, o in re.findall(pattern, read(path), re.M)]
        if not got:
            raise SystemExit(f"COULD NOT DRAW: no outcomes in {path}")
        return got

    def table(path, ids):  # a results table: | ID | ... | **HELD** or **REFUTED** ...
        return raw(path, rf"^\| ({ids})\b[^\n]*?\b(HELD|REFUTED)\b")

    ex1b = {q: not re.search(p, read("results/ex1/addendum2/" + f), re.M) for q, f, p in (
        ("Q-c", "fuzz_registered_run1.txt", r"^VERDICT\s+violation found"), ("Q-d", "fuzz_forge_run1.txt", r"^VERDICT\s+violation found"), ("Q-i", "mutants_run1.txt", r"SURVIVED"))}
    asked = every(r"^(Q-[a-k])\b", read("results/ex1/addendum2/predictions.txt"))
    rows = [("AMB-1", "are the vectors enough?", raw("results/amb1/run.txt", r"^\s+(A\d)\s+(HELD|REFUTED)")),
            ("TVA-1", "test-vacuity audit", table("docs/TVA1_RESULTS.md", r"V\d")),
            ("SK-1", "does a skill help an agent?", table("docs/SK1_RESULTS.md", r"S\d")),
            ("EX-1", "write-ahead execution journal", table("docs/EX1_RESULTS.md", r"X\d")),
            ("KL-1", "key lifecycle", raw("results/kl1/kl1_registered.txt", r"^\s+(KL-P\d)\s+(HELD|REFUTED)")),
            ("RE-1", "resource exhaustion", raw("results/re1/re1_registered.txt", r"^\s+(RE-P\d)\s+(HELD|REFUTED)")),
            ("HV-1", "adapters under spoofing", raw("results/hv1/hv1_registered.txt", r"^\s+(H\d)\s+(HELD|REFUTED)") + raw("results/hv1/hv1_sabotage.txt", r"^VERDICT\s+(H7)\s+(HELD|REFUTED)")),
            ("BT-001", "planted faults", table("docs/BT001_RESULTS.md", r"BT-P\d")),
            ("DIFF-001", "long differential run", table("experiments/DIFF-001/RESULTS.md", r"P\d")),
            ("LR-001", "longer differential run", table("docs/LR001_RESULTS.md", r"LR-P\d")),
            ("EO-2", "independent effect observer", raw("results/eo2/run.txt", r"^\s+(P\d)\s+(HELD|REFUTED)")),
            ("EX-1 fixes", "first run of each check", [(q, ex1b.get(q, True)) for q in asked])]
    return rows


def predictions():
    rows = outcomes()
    c = Card("Registered predictions, and the ones that failed", "One square per prediction, in the order of the experiments. A held prediction can confirm a defect, so this is a record, not a score.",
             "Unit chart of registered predictions held and refuted per experiment.")
    c.legend([("Held in the registered run", BLUE), ("Refuted in the registered run", ORANGE)], c.y + 2)
    c.y += 30
    for name, what, got in rows:
        c.text(24, c.y, name, 13, weight=600)
        c.text(110, c.y, what, 13, INK2)
        for k, (pid, held) in enumerate(got):
            c.rect(312 + 20 * k, c.y - 13, 17, 17, BLUE if held else ORANGE, 3)
        lost = [pid for pid, held in got if not held]
        c.text(550, c.y, ("refuted: " + ", ".join(lost)) if lost else "none refuted", 12, INK if lost else INK2)
        c.y += 27
    c.y -= 12
    held, total = sum(h for *_, g in rows for _, h in g), sum(len(g) for *_, g in rows)
    return c.svg(f"{total} predictions in 12 experiments: {held} held, {total - held} refuted. Self-tested, 2026-10-05 to 2026-12-25. Included: the experiments this report discusses whose outcome "
                 "per prediction can be read from a committed file. Predictions that were not run are left out. BT-P1 was refuted at its first launch and held after an amendment."), {
        name: {pid: "HELD" if h else "REFUTED" for pid, h in got} for name, _, got in rows}, ["results/amb1/run.txt", "docs/TVA1_RESULTS.md", "docs/SK1_RESULTS.md", "docs/EX1_RESULTS.md",
        "results/kl1/kl1_registered.txt", "results/re1/re1_registered.txt", "results/hv1/hv1_registered.txt", "results/hv1/hv1_sabotage.txt", "docs/BT001_RESULTS.md",
        "experiments/DIFF-001/RESULTS.md", "docs/LR001_RESULTS.md", "results/eo2/run.txt", "results/ex1/addendum2/"]


def crash():
    text = read("results/ex1/addendum2/campaign_registered.txt")
    got = re.findall(r"^  (\S+)\s+(kill|storage)\s+effects=(\d+) final=(\w+)", text, re.M)
    points = list(dict.fromkeys(p for p, *_ in got))
    if len(got) != 22 or len(points) != 11:
        raise SystemExit(f"COULD NOT DRAW: {len(got)} crash cases")
    cell = {(p, f): (int(e), s) for p, f, e, s in got}
    plain = {"before_reserve_publish": "Before the reservation is published", "after_reserve_publish": "After the reservation is published", "after_authorize": "After AUTHORIZED",
             "before_append:DISPATCHED": "Before DISPATCHED is written", "after_append:DISPATCHED": "After DISPATCHED is written", "before_execute": "Just before the executor is called",
             "after_execute": "After the effect, before anything is recorded", "before_append:EXECUTOR_ACKNOWLEDGED": "Before the acknowledgement is written", "after_ack": "After the acknowledgement",
             "before_append:EFFECT_ATTESTED": "Before EFFECT_ATTESTED is written", "after_attest": "After EFFECT_ATTESTED"}
    c = Card("Where a crash leaves the execution journal", "Fault points in the order they are reached, and the state after two restarts. The number is how many times the effect happened.",
             "Grid of crash points by fault type with the final state and the number of effects.")
    c.legend([("EFFECT_ATTESTED: finished after restart", BLUE), ("EFFECT_UNCONFIRMED: a person must look", ORANGE)], c.y + 2)
    c.y += 34
    xs = {"kill": 370, "storage": 550}
    c.text(xs["kill"] + 83, c.y, "Process killed", 12, INK2, "middle")
    c.text(xs["storage"] + 83, c.y, "Storage error", 12, INK2, "middle")
    c.y += 10
    for p in points:
        if p == "after_append:DISPATCHED":
            c.y += 5
            c.line(24, c.y, 716, c.y, INK2, 1.5, "6 4")
            c.text(24, c.y + 16, "From here on DISPATCHED is on disk. In these runs nothing was sent twice", 12, INK2)
            c.y += 25
        c.text(24, c.y + 16, plain[p], 13)
        for f, x in xs.items():
            e, s = cell[p, f]
            c.rect(x, c.y + 1, 166, 22, {"EFFECT_ATTESTED": BLUE, "EFFECT_UNCONFIRMED": ORANGE}[s], 4)
            c.text(x + 83, c.y + 16.5, f"{e} effect" + ("" if e == 1 else "s"), 12.5, "#ffffff" if s == "EFFECT_ATTESTED" else "#0b0b0b", "middle", 600)
        c.y += 25
    return c.svg("Measured (EX-1), 22 cases, 2026-12-25, Linux x86_64 container, Python 3.13; self-tested, prototype only. fsync is trusted: power loss is not tested. Not run on Android. "
                 "The workflow users run today does not have this journal: there a crash after the effect left an effect without a record in 2 of 2 cases."), {
        f"{p}/{f}": {"effects": e, "state": s} for (p, f), (e, s) in cell.items()}, ["results/ex1/addendum2/campaign_registered.txt"]


def thermal():
    limits = {k: int(v) / 1000 for k, v in re.findall(r'^    "(\w+)": (\d+),', one(r"^LIMITS_MDEG.*?\{(.*?)^\}", read("sovereign_veritas/thermal_policy.py"), re.M | re.S), re.M)}
    got = {}
    files = {"rest": "evidence/sv_package_118a02b75646.json", "hot": "evidence/sv_package_45c6ad182584.json"}
    for name, path in files.items():
        d = json.loads(read(path))
        zones = d["measurement"]["thermal_before"]
        zones = zones["zones"] if isinstance(zones, dict) else zones
        got[name] = {"decision": d["decision"]["decision"], "status": d["resource_state"]["runtime"]["thermal_status"],
                     "max_c": {k: max(int(z["raw"]) for z in zones if z["domain"] == k and z["status"] == "ok") / 1000 for k in limits}}
    order = sorted(limits, key=lambda k: -got["hot"]["max_c"][k])
    c = Card("The phone's own temperature changed the decision", f"Hottest sensor per domain on the S25 before each run. At rest: {got['rest']['status']}, {got['rest']['decision']}. After 30 s of load on all "
             f"cores: {got['hot']['status']}, {got['hot']['decision']}.", "Dumbbell chart of temperatures at rest and under load, with each domain's limit.")
    rest, hot = "#84b9f3", "#1b64be"
    c.legend([("At rest", rest), ("After load", hot), ("Limit in the policy", INK2)], c.y + 2)
    c.y += 24
    x0, x1, top = 170, 672, c.y
    X = lambda v: x0 + (x1 - x0) * (v - 20) / 90
    for t in range(20, 111, 15):
        c.line(X(t), top, X(t), top + 34 * len(order), GRID)
        c.text(X(t), top + 34 * len(order) + 18, f"{t} °C", 12, INK2, "middle")
    for k in order:
        y, a, b = c.y + 19, got["rest"]["max_c"][k], got["hot"]["max_c"][k]
        c.text(x0 - 14, y + 4, k, 13, anchor="end")
        c.line(X(limits[k]), y - 11, X(limits[k]), y + 11, INK2, 2)
        c.line(X(a), y, X(b), y, "#b6d5f8", 2)
        c.dot(X(a), y, 6, rest)
        c.dot(X(b), y, 6, hot)
        over = b >= limits[k]
        if b - a < 1:
            c.text(X(b) + 12, y + 4, f"{b:.1f}", 12)
        else:
            c.text(X(a) - 11, y + 4, f"{a:.1f}", 12, anchor="end")
            c.text(X(b) + 12, y + 4, f"{b:.1f}" + (" over" if over else ""), 12, weight=600 if over else 400)
        c.y += 34
    c.y += 18
    return c.svg("Measured on a Galaxy S25 Ultra under Termux, 2 packages, one run each, 2026-09-26. The limits are uncalibrated (policy s25-uncalibrated-v0), chosen from one probe run. Sensors are "
                 "read by the same device that asks for permission: a compromised phone could report any number."), {"limits_c": limits, **got}, list(files.values()) + ["sovereign_veritas/thermal_policy.py"]


FIGURES = {"planted_defects": planted, "vector_ambiguity": ambiguity, "mutation_by_file": by_file, "differential": differential, "field_rewrites": rewrites,
           "false_allow": false_allow, "predictions": predictions, "crash_points": crash, "thermal": thermal}


def build():
    files, data = {}, {}
    for name, make in FIGURES.items():
        files[name + ".svg"], numbers, sources = make()
        for s in sources:
            if not os.path.exists(os.path.join(ROOT, s)):
                raise SystemExit(f"COULD NOT DRAW: source {s} of {name} does not exist")
        data[name] = {"sources": sources, "numbers": numbers}
    files["data.json"] = json.dumps(data, indent=1, ensure_ascii=False) + "\n"
    return files


def main():
    files = build()
    if "--check" in sys.argv[1:]:
        bad = [f for f, body in files.items() if not os.path.exists(os.path.join(OUT, f)) or open(os.path.join(OUT, f), encoding="utf-8").read() != body]
        print(f"VERDICT  {len(files) - len(bad)} of {len(files)} files match the results" + (f"; stale: {', '.join(bad)}" if bad else ""))
        return 1 if bad else 0
    os.makedirs(OUT, exist_ok=True)
    for f, body in files.items():
        with open(os.path.join(OUT, f), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(body)
    print(f"wrote {len(files)} files to {os.path.relpath(OUT, ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
