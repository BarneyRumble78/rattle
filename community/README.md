# Community hub: Rattle and AnTT on a Mac, with honest proof harnesses

This folder is an unofficial, community addition to a fork of
[anthropics/rattle](https://github.com/anthropics/rattle). Upstream is a research preview that is
not maintained and does not accept contributions. Nothing here is endorsed by Anthropic.

Everything in this folder sits outside upstream's own files, is Apache-2.0, and is written so
that any fork (or upstream) can copy it without a rebase. The one change to upstream code in this
fork is the macOS cache fix, which is upstream PR #83 by kimjooyoon, cherry-picked unchanged.

| Path | What it is | Needs |
|---|---|---|
| [`mac/QUICKSTART.md`](mac/QUICKSTART.md) | Getting AnTT running natively on Apple Silicon, and what cannot run there | a Mac |
| [`mac/doctor.sh`](mac/doctor.sh) | Read-only readiness check for macOS and Linux | bash |
| [`lean-to-antt/`](lean-to-antt/README.md) | Nine Lean 4 habits next to the AnTT that does the same; every AnTT example checked in CI | AnTT |
| [`learn/proofs-for-14-year-olds.md`](learn/proofs-for-14-year-olds.md) | A first look at machine-checked proofs, with a weak-claim lesson; every example kernel-checked in CI | nothing to read; AnTT to try |
| [`GLOSSARY.md`](GLOSSARY.md) | The words the READMEs assume you know | nothing |
| [`INDEX.md`](INDEX.md) | Triage of upstream issues, PRs and known holes | nothing |
| [`proofloop/`](proofloop/README.md) | Kernel-as-judge proof loop for local models: sealed specs, receipts, a vacuity tool, repeated runs with paired comparisons, and error-to-fix traces | AnTT, Python 3, a local model |
| [`contractlint/`](contractlint/README.md) | Text linter for Rattle contract clauses that may say less than they read | Python 3 |
| [`claims/`](claims/README.md) | The claim (`main`'s contract and the crate's marks) of each of upstream's 134 example programs on one page | Python 3 |
| [`mathlib-explorer/`](mathlib-explorer/README.md) | Static, searchable website of the Mathlib translation: names, import lines, statements, source links | Python 3 |
| [`editors/`](editors/README.md) | VS Code extension (upstream's grammar plus `antt lsp`), Neovim and Helix settings, and a language-server smoke test | AnTT, Node for packaging |
| [`../.github/workflows/antt.yml`](../.github/workflows/antt.yml) | CI that builds and tests AnTT on Linux x86-64 and macOS arm64 and publishes binaries with hashes | GitHub Actions |

## What we do not claim

- A proof accepted by AnTT says that AnTT's kernel accepted that term for that statement. It
  does not say the statement means what you intended. Read
  [`antt/docs/what-accepted-says.md`](../antt/docs/what-accepted-says.md) and
  [the threat model](../rattle/docs/THREAT_MODEL.md).
- Upstream vouches for AnTT on x86-64 Linux only. macOS results here are tested, not vouched for.
- Binaries published by this fork's CI add this fork and GitHub's runners to your trusted base.
  Build your own for anything that matters; the hashes are there so that you can compare.
