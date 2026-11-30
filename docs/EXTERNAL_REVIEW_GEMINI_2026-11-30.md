# External static review response — Gemini browser gate (2026-11-29)

2026-11-30. ChatGPT (GPT-6.2), at owner direction; human review: direction only. Status: STATIC REVIEW / NOT REPRODUCED / NO SECURITY CERTIFICATION.

## Provenance

Owner supplied a Gemini analysis titled Formal Gate Architecture of sovereign-veritas-lab.html. The report describes a truncated excerpt. The HTML was not obtained or executed; no file of that name appears in the reviewed tracked tree. Browser author and exact revision are unverified. This is our analysis, not republication of the transcript or HTML. No external redistribution permission is inferred.

Reviewed public main at [2ceaadd4aca2f534975ebde085af340c15392619](https://github.com/holland202/sovereign-veritas/commit/2ceaadd4aca2f534975ebde085af340c15392619): CONTRACT.md, sovereign_veritas/decision.py, sovereign_veritas/evidence.py, ports/python_independent/independent_gate.py, docs/GATE_CONTRACT.md, docs/ISSUE_4_RESPONSE.md, docs/SV_GATE_1_SCOPE.md, tests/test_gate_contract.py, tests/test_malformed_input.py and selected checker/consumer lines. GitHub source read only; local git network DNS failed. No new execution results claimed.

## Rebuttal matrix

| ID | Claim | Disposition and evidence |
|---|---|---|
| N01 | First fatal reason dominates and erases DEFER reasons; fixed order | SPECIFIED. CONTRACT.md Rules explicitly require this, and decision.py implements it. Diagnostic completeness is a separate objective; kernel evidence_required is outside the frozen output pair. |
| N02 | Multiple runtime faults collapse; cool, low, constrained healthy | SPECIFIED. Rules 7–8 explicitly enumerate these categories and one reason. Not a physical safety guarantee. |
| N03 | Parent is checked only one hop | KNOWN LIMIT. Rule 5 explicitly states this. Nick's issue #4 B5 was accepted; G1-7 scopes full-chain, cycle and gap validation. Not new. |
| N04 | Omitted action binding, allowlist, quality floor, or step count can skip checks | SPECIFIED / BOUNDARY QUESTION. Rules 6, 10–13 are conditional. decision.py calls step bound advisory; B6 and G1-6 already track missing steps. An optional restriction is not a mandatory authorization policy. Whether an untrusted request can remove trusted policy or binding must be assessed at the integration boundary, not inferred from a pure function. |
| N05 | Missing or nonnumeric quality becomes zero; zero floor accepts it | SPECIFIED / FOLLOW-UP. Rule 10 and evidence.py quality_or_default explicitly distinguish numbers from strings and booleans. Top-level nonnumeric values do not fall through. A zero floor does not prove evidence presence. Consider explicit presence requirements in a versioned strict profile. |
| N06 | Bad step metadata DEFER, valid excess REFUSE | SPECIFIED. Rule 11; DEFER grants no authorization. |
| N07 | Python truthiness versus strict boolean identity | SPECIFIED. Contract expressly defines both. |
| N08 | JS integer and rounding divergences | KNOWN PORTING TRAPS. Rule 11 distinguishes JSON integer lexemes from fractional/exponent forms. Formatting explicitly gives 0.03125 -> 0.0312 versus JS toFixed -> 0.0313. docs/GATE_CONTRACT.md F4 and C1 cover this; test_gate_contract.py pins quality formatting. A JS port that disagrees is not conformant on those cases. Actual browser divergence unverified. |
| N09 | JS arrays narrower than Python tuple/set allowlists | CORRECTION. Frozen wire contract rule 12 requires a JSON array, not arbitrary Python collections. Kernel's native API also accepts tuple/set/frozenset; these are outside the wire contract. Array.isArray alone is not a divergence here. Rule 13 also specifies Python equality, including 1 == true; check the JS port. |
| N10 | Null containers can throw instead of REFUSE | OUT-OF-DOMAIN / INTEGRATION QUESTION. Input contract declares object/null types. Independent Python port validates containers and CLI rejects malformed input; gate checker treats crash/nondecision as COULD NOT RUN exit 2; test_c4_a_broken_program_could_not_run_never_passes covers it. Package verifier has separate malformed-input regressions. None proves browser handlers or all executors fail closed; exception != REFUSE and != ALLOW. |
| N11 | 4690 vectors comprise structured lattice | CORRECT WITH QUALIFICATION. 4608 lattice + 62 standard JSON single-fault + 20 extra pins. Finite corpus agreement is not universal equivalence; no browser pass count or digest established here. |
| N12 | Browser only simulates, does not authenticate evidence or perform external actions | AGREES / SCOPE. Gate decides over supplied inputs, not reality. CONTRACT.md distinguishes package checks; issue #4 B1–B3/B9 already acknowledges limits. No implication that entire repository lacks package authentication; consumer CLI requires signature options. |
| N13 | Independent Python port attribution | CORRECTION. CONTRACT.md credits OpenAI Codex at Putluru Sandeep's direction (PR #86); repository owner is not necessarily author of that port or browser artifact. |

## Existing evidence (repository-reported, not rerun)

CONTRACT.md reports five implementations and 4690 vectors, digest 44823d0ff707213ae8bc310ed8b21e135f8e742fd8834e8f9474743d3a250628. Four implementations share Claude as author; independent Python port contributor-reported and repository-rerun. docs/GATE_CONTRACT.md reports 22/23 mutant rules pinned, one unreachable, not 23/23. None of this establishes browser parity.

Earlier review: [issue #4](https://github.com/holland202/sovereign-veritas/issues/4), docs/ISSUE_4_RESPONSE.md B1–B11 and docs/SV_GATE_1_SCOPE.md G1-5–G1-7. These are prior acknowledgments, not proof the next version is implemented.

## Candidate follow-ups (proposals only, not preregistered or run)

1. Obtain permission and exact browser artifact with SHA-256. Run frozen checker independently; capture every mismatch and exact ordered reasons. Anti-vacuity: always-ALLOW and crashing controls must fail; compare numeric lexeme, tie-rounding and equality pins. Do not modify frozen vectors to accommodate a port.
2. Audit malformed-input handling at browser/UI and actual executor boundaries: distinguish invalid input, exception, DEFER and REFUSE; assert no simulated or real effect for non-ALLOW or missing verdict; valid control must still work. Keep tests local and harmless.
3. Assess whether strict-profile quality presence, action binding and step_count are mandatory and cannot be stripped by untrusted callers. Missing versus explicit zero quality should be distinguishable if presence is a requirement. Compare valid controls and versioned policy; do not silently change /0.
4. Cross-reference G1-7 rather than duplicate the full-chain work. Consider a separate diagnostic trace that preserves all observed soft faults while leaving frozen verdict/reason semantics untouched.

No confirmed new vulnerability, new conformance result, implementation change or claim of independent validation from this intake. Claude is asked to review the matrix and prioritize only evidence-backed gaps; owner approval before any new contract version or experiment campaign.
