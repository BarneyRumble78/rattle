# Glossary

Plain-language meanings of the words the Rattle and AnTT documents assume. Each entry points to
the upstream file that defines the term properly.

| Term | Meaning | Read |
|---|---|---|
| **Rattle** | A Rust-like language whose functions carry contracts that are proved, down to the bytes of an x86-64 Linux executable. | `rattle/README.md` |
| **AnTT** | The proof assistant (a cubical type theory, Agda-like syntax) in which Rattle's contracts and proofs are written. Pronounced "ant". Usable on its own. | `antt/README.md` |
| **Contract** | The `requires { … }` (what a caller must guarantee) and `ensures { … }` (what the function guarantees back) on a Rattle function. | `rattle/docs/GUIDE.md` |
| **Spec** | The AnTT definitions that a contract refers to. A proof shows the code meets the spec; nothing shows the spec says what you meant. | `rattle/docs/THREAT_MODEL.md` |
| **Proof obligation** | A statement the compiler derives from a function and its contract and that must be proved before a proved build succeeds. | `rattle/docs/BY_HAND.md` |
| **MIR** | The compiler's intermediate representation. Rattle's formal semantics, and all proofs, are about MIR, not about source text. | `rattle/README.md` |
| **Front end** | The part that turns source into MIR. It is trusted, not proved: a bug there means the wrong program gets verified. | `rattle/docs/THREAT_MODEL.md` |
| **Backend** | The part that turns MIR into x86 machine code. It is proved to preserve the program's meaning. | `rattle/compiler/backend/refinement/README.md` |
| **Kernel** | The small core of AnTT that rechecks every term. AnTT has a fast kernel (trusted) and a slow one (partly proved, Linux-only). | `antt/docs/overview.md` |
| **Elaborator** | Turns the text you write into core terms for the kernel. Trusted to produce the statement you intended. | `antt/docs/overview.md` |
| **Verdict** | The outcome of a check: accepted, refused, wrong call, or a limit met (exit 0, 1, 2, 3). | `antt/docs/what-accepted-says.md` |
| **Hole** | A `?name` placeholder in a proof. Allowed only with `--allow-holes`; a final check refuses them. | `antt/docs/primer-goals.md` |
| **Axiom** | A statement accepted without proof. Refused unless the project file lists it, so a proof cannot add its own. | `skills/antt/SKILL.md` |
| **Tactic** | In AnTT a tactic (`omega`, `simp`, `rw`, `grind`) is a term standing where a proof is expected. There are no tactic scripts. | `antt/docs/primer-tactics.md` |
| **Unfolding** | Definitions are shut by default: they do not compute for their users until an `unfolding` line opens them. | `skills/antt/SKILL.md` |
| **Native extension** | Kernel-side fast arithmetic and similar (for example `nat`). Trusted when enabled. | `antt/docs/native-extensions.md` |
| **Cache / build id** | AnTT caches checked declarations, keyed by which build of the checker wrote them. A cache is trusted; do not share one with people you do not trust. | `antt/docs/packaging.md` |
| **Trusted base** | Everything that must be right for a verdict to mean what it says: kernel, elaborator, front end, toolchain, the machine model. | `rattle/docs/THREAT_MODEL.md` |
| **x86 model** | A formal model of x86 processors and Linux processes. Proofs end at this model; its match with real hardware is tested, not proved. | `x86-model/README.md` |
| **Bootstrap** | Building the Rattle compiler from source: AnTT runs a first compiler, which builds the real one, which rebuilds itself until two builds match byte for byte. | `rattle/bootstrap/README.md` |
| **`--unproved` build** | A build that skips all proofs. Fast, and carries no guarantee at all. | `rattle/README.md` |
| **x86-64-v3** | The processor level Rattle assumes: x86-64 with AVX2. | `rattle/docs/THREAT_MODEL.md` |
| **Vacuous spec** | A spec so weak that a useless implementation satisfies it, for example a compressor spec that never requires the output to be smaller. | `community/proofloop/README.md` |
| **Receipt** | In this fork's proof loop: a JSON record of the hashes of the sealed spec, the solution, the checker binary and the verdict, so that a claimed result can be rechecked. | `community/proofloop/README.md` |
