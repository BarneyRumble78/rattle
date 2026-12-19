# Rattle and AnTT on Apple Silicon: quick start

Short version: **AnTT, the proof checker, builds and runs natively on an Apple Silicon Mac.
The Rattle compiler does not**; it targets x86-64 Linux with AVX2 and has to be built elsewhere.

Run the readiness check first. It changes nothing on your machine:

```sh
community/mac/doctor.sh
```

## 1. AnTT natively (about 10-15 minutes, about 9 GiB of memory, free)

```sh
xcode-select --install                 # a C compiler, for mimalloc
curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh
git clone --depth 1 https://github.com/BarneyRumble78/rattle.git
cd rattle/antt
cargo build --release -p antt -p antt-core
cargo test -p antt --test fixture_gate       # a second, debug build; expect 11 of 11
export PATH="$PWD/target/release:$PATH"
```

Run the gate with plain `cargo test`, not `--release`: two of its tests refuse to run without
debug assertions. The pinned nightly toolchain is fetched by cargo from `rust-toolchain.toml`. Copy folders such
as `lib/` with `cp -rL`, because some files are symlinks into `third_party/`.

Then check a module of the primer's project:

```sh
cd docs/primer && antt check src/Snippets.antt     # exit status 0: accepted
```

(`antt check src` on the whole primer ends with status 1 on purpose: `Holes.antt` is there to
show what holes look like.)

Start reading at [`antt/docs/primer.md`](../../antt/docs/primer.md).

## 2. What is different on a Mac

| Topic | Status |
|---|---|
| Cache | Upstream's cache is always off on macOS (issue #6), because the binary identifies itself through `/proc/self/exe` and an ELF build id. This fork carries upstream PR #83 (kimjooyoon), which reads the Mach-O `LC_UUID` instead. Verdicts are the same either way; without the fix every run re-elaborates its imports. |
| Vouched-for target | Upstream tested AnTT extensively only on x86-64 Linux. Treat a macOS verdict as a strong hint and recheck important theorems on Linux. |
| Proved (slow) kernel | `antt-core`'s `proved` kernel is Linux-only. The final-recheck recipe in `antt/README.md` needs Linux for that kernel. |
| Rattle compiler | Not available. See section 3. |
| AVX-512 code | Cannot execute on any Mac, native or emulated. The zlib demo's AVX-512 path will not run. Its proofs still check, because checking a proof does not execute the instructions. |

## 3. The Rattle compiler

The bootstrap takes four to six hours on 12 cores and wants 32 GiB of memory on x86-64 Linux
with AVX2. On a 32 GB Mac a virtual machine cannot be given that much. The practical routes:

1. **Build once on an x86-64 Linux machine** (a rented cloud server costs money, roughly a few
   euros for the hours needed; delete it afterwards). Check `grep -m1 avx2 /proc/cpuinfo`, then:
   ```sh
   (cd antt && rustup target add x86_64-unknown-linux-musl)
   cd rattle && ./bootstrap.sh
   sha256sum build/rattle
   ```
   Keep the hash with the binary. A rebuild from an existing compiler takes about 45 minutes.
2. **Emulation on the Mac** (free, slow, may not work). Run `community/mac/doctor.sh --probe`
   first. If the x86-64 guest does not report `avx2`, stop: Rattle's output will die with an
   illegal-instruction signal. Reports on whether Rosetta for Linux exposes AVX2 conflict.

Do not use a compiler binary from a stranger without a published hash and build recipe: the
threat model already trusts the `rattle` executable and its bootstrap.

## 4. Local models

[`community/proofloop`](../proofloop/README.md) runs a local model (Ollama, LM Studio, or any
OpenAI-compatible server) against sealed AnTT tasks, with the kernel as the only judge. It needs
only the `antt` binary from step 1.
