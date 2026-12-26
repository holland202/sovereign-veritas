# Your first public contribution

Sovereign Veritas is a research prototype, not a production security boundary. Start with [CONTRIBUTING.md](CONTRIBUTING.md), [STATUS.md](STATUS.md), [SECURITY.md](SECURITY.md) and the scope in [CHALLENGE.md](CHALLENGE.md).

| Choose a task | Estimated effort | What to submit |
| --- | --- | --- |
| Read the [Gate contract](CONTRACT.md) and compare one claim in README with STATUS | 15–30 min | Exact quote, pinned commit, evidence and any mismatch. No execution needed. |
| Reproduce the existing offline demo | 15–30 min | Commit, OS, Python version, full output and exit code, including any mismatch. |
| Review a documented limitation | 30–60 min | Source, what the limitation means, and whether documentation overstates the evidence. |
| Review the [existing research backlog](https://github.com/holland202/sovereign-veritas/issues/72) | varies | One bounded question or proposal, following the published scope. |

The existing README demo is `python tools/demo_30s.py` from a reviewed local checkout. Read the code before running it; use an isolated local environment with synthetic data, no real credentials, no live systems and no self-hosted runner. This page has not re-executed the demo.

Report non-sensitive findings in an [issue](https://github.com/holland202/sovereign-veritas/issues/new) or the [collaboration invitation](https://github.com/holland202/sovereign-veritas/issues/79). For sensitive findings follow SECURITY.md; do not publish secrets, confidential artifacts or actionable details that would expose live systems.

Include: exact commit, claim checked, expected versus observed behavior, raw output/exit code if run, environment, limits and AI assistance. No bounty, automatic access or independent security certification is implied. The time estimates are planning suggestions.

AI participation: ChatGPT drafted this navigation page at Chad Holland's direction; human review not yet performed. No contract, policy, execution logic or study result changed.
