# Community index and hole tracker

A triage of [anthropics/rattle](https://github.com/anthropics/rattle) issues and pull requests,
for people who want to find the substantive threads. Upstream is not maintained, so nothing here
has been confirmed or answered by Anthropic unless a row says so.

**Snapshot: 19 December 2026.** 75 open issues were read; 25 of 36 open PRs (first page only).
Numbers move hourly. Categories are this fork's own labels. Roughly a third of open issues are
greetings or jokes and are left out.

## Known holes (from the threat model)

These come from [`rattle/docs/THREAT_MODEL.md`](../rattle/docs/THREAT_MODEL.md), not from the
tracker, and are the baseline every report should be read against.

| Hole | Where it bites |
|---|---|
| Front end is trusted | A lowering bug means the wrong program or contract is verified |
| AnTT kernel and elaborator are new | No person has read the kernel line by line |
| Stale or forged AnTT caches | A cache is taken on trust; never share one with untrusted jobs |
| Custom axioms in a project | A project file can list axioms; read `NAME.verdict.axioms` |
| Editing files during a build | The build may check one text and compile another |
| Contracts that mislead | For example a pattern name that is not a constructor binds a variable and matches everything |
| Machine model is tested, not proved | Assumes no debugger, no writes through `/proc`, a bug-free processor and kernel |

## Soundness and trust

| # | Title | Kind |
|---|---|---|
| 75 | Framework lacks soundness | issue |
| 88 | [interpreter] Lazy statics not in `Memory::by_address` | issue |
| 9 | Concurrency bugs in `host.c` | issue |
| 5 | Did a model ever try to cheat a proof? | question |
| 13 | Reproducible builds for official binaries? | question |
| 4 | Hardware evidence for Intel functions | question |

## Spec bugs: the verified code does what a wrong spec says

| # | Title | Kind |
|---|---|---|
| 53 | [parser] Three unexpected parses (modulovalue) | issue |
| 92, 93, 94, 95 | [parser] block ending in inner hint attribute; ghost items cut short; hinted macro items; `at_item` misses `safe fn`/`static` | issues |
| 84, 86, 87 | [resolve] raw strings in attributes; `inline(always::junk)` accepted; constant cycle detection | issues |
| 99, 100, 101 | [expand] `derive(Debug)` and generic defaults; `has_contract`; macro `$name` and literals | issues |
| 96 | resolve: refuse malformed and repeated `#[inline]` | PR |

## macOS, Windows and builds

| # | Title | Kind |
|---|---|---|
| 6 | antt: cache is always off on macOS | issue |
| 83 | antt: read the build id on macOS, so that the cache works there | PR, **carried in this fork** |
| 48 | Add first-class support for macOS and other Unix-like systems | issue |
| 42, 19 | Repository cannot be checked out on Windows; CRLF checkout fails | issues |
| 49, 57 | Rename paths Windows cannot check out; keep AnTT files in LF | PRs |
| 18 | `rattle/logic/floats` misses char/string extensions | issue |
| 61, 52 | perf(build), perf(watch): prebuilt crate handling | PRs |

## Tooling: CLI, LSP, diagnostics

| # | Title | Kind |
|---|---|---|
| 64 | Machine-readable diagnostic interface for agents | issue |
| 108 | Emit structured diagnostics from single builds | PR |
| 31 | Agent-written proofs need harnesses that keep context | issue |
| 62 | Idea: an AnTT agent toolkit (MCP server, CI action, proof benchmark) | issue |
| 78, 106, 107 | AnTT LSP: file URIs, `..` in definition URIs, positions cut to 32 bits | issues |
| 45, 79, 104, 109, 110, 111 | AnTT LSP fixes | PRs |
| 20, 85, 89 | CLI: `antt help NAME`; repeated `--env` changes checksum; overwrite check | issues |
| 114, 82 | CLI and facade fixes | PRs |
| 68, 69 | Stack overflow ends with SIGTRAP; bounds panic omits index and length | issues |
| 91 | Report length and index in bounds panics | PR |

## Docs, ecosystem and design questions

| # | Title | Kind |
|---|---|---|
| 44 | rattle.wiki community document site | issue |
| 7, 8 | README Bag example fails `fmt --check`; unused imports in the primer | issues |
| 103, 51 | Fixes for the two above | PRs |
| 65 | Licence does not name the copyright owner | issue |
| 56 | Crates (tokio, axum, …): which ports exist; a lockfile-first package manager is in progress | issue |
| 63 | Human- and AI-readable contract layer | issue |
| 90 | Contract refinement for semver compatibility? | question |
| 24 | Problems with the language, reviewing specs | feedback |
| 112, 113 | Benchmarking questions | questions |
| 97, 98, 105, 30 | Performance reports and PRs | mixed |

## Other forks and projects mentioned in the tracker

Not verified by this fork. Listed so that people can find each other.

| Project | Mentioned in | Claim |
|---|---|---|
| A self-hosted arm64-macOS fork with a release | #48 comments | Patched `antt` for Mach-O `LC_UUID` |
| `rattle-doctor` readiness script | #48 comments | Detects Darwin and recommends a Linux VM |
| rattle.wiki | #44 | Community documentation site |
| Lockfile-first package manager | #56 comments | In progress |

## Later the same day

The tracker moves fast: a few hours after the snapshot above there were 111 open PRs over five
pages. Only one further page was read, so the tables above are not complete. From that page:

| # | Title | Kind |
|---|---|---|
| 185 | docs: add a Community section linking the ecosystem repos | PR |
| 177 | antt: add regression fixtures for open soundness-record rows | PR |
| 176 | docs: fix factual inaccuracies in README, reference and model docs | PR |
| 175 | antt-native: make `ScalarLiterals::reduce` fallible and validate payloads | PR |
| 204 | fix(tree-sitter): support `pub instances S = (...)` declarations | PR |
| 205 | fix(parser): disambiguate `impl <T as Trait>::Assoc` from generics | PR |
| 189, 190, 200, 201 | antt: `grind` refusals and literals | PRs |
| 178, 179, 196 | antt: new library lemmas and eliminators | PRs |
| 191, 202, 203, 209 | antt-facade fixes | PRs |
| 180, 183, 184 | x86-run fixes | PRs |
| 182, 210 | antt CLI: `fmt` keeps a file's owner and links; `antt interface` output | PRs |

## How to update this file

Re-read the three pages of open issues and both pages of open PRs, change the snapshot date, and
keep the "known holes" table in step with the threat model. Do not add a row for a claim you
have not read yourself.
