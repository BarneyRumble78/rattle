#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Every line of tests/misleading.rt marked `//~ RULE` is flagged with that rule and nothing else at
warning level is; tests/clean.rt has no warning."""
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import contractlint as cl  # noqa: E402

bad = 0
path = HERE / "tests" / "misleading.rt"
src = path.read_text()
want = {(i + 1, m.group(1)) for i, line in enumerate(src.splitlines()) for m in [re.search(r"//~ (CL\d+)", line)] if m}
got = {(f.line, f.rule) for f in cl.lint_text(src, str(path)) if cl.RULES[f.rule][0] == "warning"}
for line, rule in sorted(want - got):
    bad += 1
    print(f"MISSED     misleading.rt:{line} {rule}")
for line, rule in sorted(got - want):
    bad += 1
    print(f"UNEXPECTED misleading.rt:{line} {rule}")
clean = HERE / "tests" / "clean.rt"
for f in cl.lint_text(clean.read_text(), str(clean)):
    if cl.RULES[f.rule][0] == "warning":
        bad += 1
        print(f"FALSE ALARM clean.rt:{f.line} {f.rule} `{f.text}`")
used = {r for _, r in want}
for rid, (level, _, _) in cl.RULES.items():
    if level == "warning" and rid not in used:
        bad += 1
        print(f"NO TEST for {rid}")
print(f"{len(want)} expected finding(s); " + ("all hold" if not bad else f"{bad} problem(s)"))
sys.exit(1 if bad else 0)
