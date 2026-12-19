#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
#
# doctor.sh: say what this machine can do with Rattle and AnTT, and what it cannot.
# Read-only: it installs nothing and changes nothing. Runs on macOS and Linux.
#
#   community/mac/doctor.sh            # human-readable report
#   community/mac/doctor.sh --probe    # also run the x86-64 AVX2 probe in a container (pulls a small image)
#
# Exit status: 0 if AnTT can be built and run here, 1 if not.

set -u
PROBE=0
[ "${1:-}" = "--probe" ] && PROBE=1

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
ok=0; warn=0; bad=0
row() { # status, label, detail
  case "$1" in
    ok)   ok=$((ok+1));     printf '  [ ok ] %-28s %s\n' "$2" "$3" ;;
    warn) warn=$((warn+1)); printf '  [warn] %-28s %s\n' "$2" "$3" ;;
    bad)  bad=$((bad+1));   printf '  [FAIL] %-28s %s\n' "$2" "$3" ;;
    info)                   printf '  [info] %-28s %s\n' "$2" "$3" ;;
  esac
}
have() { command -v "$1" >/dev/null 2>&1; }

OS="$(uname -s)"; ARCH="$(uname -m)"
echo "Rattle / AnTT doctor  (repository: $ROOT)"
echo
echo "Machine"
row info "system" "$OS $ARCH"

# --- memory and disk -------------------------------------------------------
if [ "$OS" = "Darwin" ]; then
  mem_bytes="$(sysctl -n hw.memsize 2>/dev/null || echo 0)"
  cores="$(sysctl -n hw.ncpu 2>/dev/null || echo 1)"
else
  mem_kb="$(awk '/^MemTotal:/ {print $2}' /proc/meminfo 2>/dev/null || echo 0)"
  mem_bytes=$((mem_kb * 1024))
  cores="$(getconf _NPROCESSORS_ONLN 2>/dev/null || echo 1)"
fi
mem_gib=$((mem_bytes / 1073741824))
row info "cores" "$cores"
if   [ "$mem_gib" -ge 12 ]; then row ok   "memory" "${mem_gib} GiB (the AnTT build needs about 9 GiB)"
elif [ "$mem_gib" -ge 9 ];  then row warn "memory" "${mem_gib} GiB: the AnTT build needs about 9 GiB; close other programs or build with -j2"
else                             row warn "memory" "${mem_gib} GiB: upstream says the AnTT build needs about 9 GiB. A 7 GiB machine has built it (this fork's CI), so try with -j2 and expect it to be slow"
fi
free_kb="$(df -Pk "$ROOT" | awk 'NR==2 {print $4}')"
free_gib=$((free_kb / 1048576))
if [ "$free_gib" -ge 15 ]; then row ok "free disk" "${free_gib} GiB"
else row warn "free disk" "${free_gib} GiB: an AnTT build tree takes several GiB; the Mathlib checkout and caches take more"
fi

# --- AnTT toolchain --------------------------------------------------------
echo
echo "AnTT (the proof checker)"
if have cc; then row ok "C compiler" "$(cc --version 2>/dev/null | head -1)"
elif [ "$OS" = "Darwin" ]; then row bad "C compiler" "none: run  xcode-select --install  (mimalloc needs one)"
else row bad "C compiler" "none: install gcc or clang (mimalloc needs one)"
fi
if have rustup; then
  row ok "rustup" "$(rustup --version 2>/dev/null | head -1)"
  pinned="$(awk -F'"' '/^channel/ {print $2}' "$ROOT/antt/rust-toolchain.toml" 2>/dev/null)"
  if [ -n "$pinned" ]; then
    if rustup toolchain list 2>/dev/null | grep -q "^$pinned"; then row ok "pinned toolchain" "$pinned installed"
    else row info "pinned toolchain" "$pinned not installed yet: cargo fetches it on the first build"
    fi
  fi
else
  row bad "rustup" "missing: see https://rustup.rs (cargo alone is not enough: the toolchain is pinned)"
fi

ANTT="$ROOT/antt/target/release/antt"
if [ -x "$ANTT" ]; then
  row ok "antt binary" "$ANTT"
  # Does this build know which build it is? If not, the cache is off (upstream issue #6).
  tmp="$(mktemp -d)"; mkdir -p "$tmp/src"
  printf '{"name": "doctor", "mounts": {}}\n' > "$tmp/antt-project.json"
  : > "$tmp/src/Lib.antt"
  out="$( (cd "$tmp" && ANTT_CACHE_DIR="$tmp/cache" "$ANTT" check src) 2>&1)"; st=$?
  if printf '%s' "$out" | grep -qi "cannot tell which build"; then
    row warn "antt cache" "OFF: this binary cannot identify its own build, so every run re-elaborates its imports. Verdicts are unaffected. Fixed in this fork for macOS (see community/mac/QUICKSTART.md)"
  elif [ $st -eq 0 ]; then
    row ok "antt cache" "on (the binary identifies its own build)"
  else
    row warn "antt smoke check" "antt exited $st on an empty project: $(printf '%s' "$out" | head -1)"
  fi
  rm -rf "$tmp"
  if [ "$OS-$ARCH" != "Linux-x86_64" ]; then
    row warn "verdicts on this target" "upstream vouches for AnTT on x86-64 Linux only; the proved (slow) kernel recheck is Linux-only"
  fi
else
  row info "antt binary" "not built: (cd antt && cargo build --release -p antt -p antt-core), about 10-15 min"
fi

# --- the Rattle compiler ---------------------------------------------------
echo
echo "Rattle (the compiler)"
if [ -x "$ROOT/rattle/build/rattle" ]; then row ok "rattle binary" "$ROOT/rattle/build/rattle"; fi
if [ "$OS-$ARCH" = "Linux-x86_64" ]; then
  if grep -qw avx2 /proc/cpuinfo 2>/dev/null; then row ok "x86-64-v3 (AVX2)" "present"
  else row bad "x86-64-v3 (AVX2)" "this processor lacks AVX2: Rattle and its output will not run"
  fi
  if grep -qw avx512f /proc/cpuinfo 2>/dev/null; then row ok "AVX-512" "present (the zlib demo's assembly can run)"
  else row info "AVX-512" "absent: the zlib demo's AVX-512 path cannot execute here; its proofs still check"
  fi
  if [ "$mem_gib" -ge 30 ]; then row ok "bootstrap memory" "${mem_gib} GiB (bootstrap wants 32 GiB)"
  else row warn "bootstrap memory" "${mem_gib} GiB: the 4-6 hour bootstrap wants 32 GiB; expect swapping or failure"
  fi
else
  row warn "native compiler" "not supported: Rattle targets x86-64 Linux only. On this machine use AnTT natively and bootstrap the compiler on an x86-64 Linux box"
  runner=""
  for c in docker podman; do have "$c" && { runner="$c"; break; }; done
  for vm in orb limactl colima; do have "$vm" && row info "found" "$vm"; done
  if [ -z "$runner" ]; then
    row info "x86-64 emulation" "no docker/podman found: cannot run x86-64 Linux output here"
  elif [ $PROBE -eq 1 ]; then
    flags="$("$runner" run --rm --platform linux/amd64 alpine:3 sh -c 'grep -m1 -w flags /proc/cpuinfo' 2>&1)"
    if printf '%s' "$flags" | grep -qw avx2; then
      row ok "AVX2 under emulation" "the x86-64 guest reports avx2: small Rattle outputs should run (slowly)"
    elif printf '%s' "$flags" | grep -qw flags; then
      row bad "AVX2 under emulation" "the x86-64 guest does not report avx2: Rattle outputs will die with SIGILL. Do not start a bootstrap here"
    else
      row warn "AVX2 under emulation" "probe could not run: $(printf '%s' "$flags" | head -1)"
    fi
    row info "AVX-512 under emulation" "never available under Rosetta"
  else
    row info "AVX2 under emulation" "not probed: rerun with --probe ($runner will pull alpine:3 for linux/amd64)"
  fi
fi

echo
echo "Summary: $ok ok, $warn warnings, $bad failures"
if [ "$bad" -gt 0 ]; then echo "AnTT cannot be built here until the failures above are fixed."; exit 1; fi
echo "AnTT can be built and run here."
