#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""contractlint: flag Rattle contract clauses that may say less than they read.

Rattle's threat model lists ways in which a `requires` or `ensures` clause is accepted with no
warning and yet means something other than it appears to (rattle/docs/THREAT_MODEL_DETAILS.md,
"Contracts that mislead"). This tool reads `.rt` files as TEXT and points at clauses that match
the cases a text scan can see. It runs anywhere Python 3 does: no compiler, no AnTT.

    contractlint.py PATH...            # files or folders
    contractlint.py --info PATH...     # also the low-priority reminders
    contractlint.py --json PATH...
    contractlint.py --rules            # what each rule looks for, and which case it comes from

It is a reading aid, not a checker. It resolves no names and knows no types beyond what a
signature's text shows, so it has false alarms and it misses things: most of the threat model's
cases need the compiler's own view. A clean run means only that these patterns were not found.

Exit status: 0 nothing at warning level, 1 warnings found, 2 wrong call.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys

CLAUSE_WORDS = ("requires", "ensures", "panics_only_if", "total_if", "invariant", "limited_to")

RULES = {
    "CL001": ("warning", "a name in capitals inside a pattern",
              "A constant's name in a pattern binds a new variable and matches anything: `Some LIMIT` "
              "matches any `Some`. Write an equation instead: `result ≡ Some types.LIMIT`."),
    "CL002": ("warning", "a `Type::Variant` path inside a pattern",
              "A variant written as `Color::Red` binds a variable wherever the value is not that enum "
              "itself (a reference, a cell, a wrapper, a type parameter), and always in a `let`."),
    "CL003": ("warning", "a literal with a suffix, a sign or quotes inside a pattern",
              "`Some 1u8`, `Some -1` and `Some 'a'` each bind a variable and match any `Some`."),
    "CL004": ("warning", "an operator with no spaces around it inside a pattern",
              "Without spaces an operator is part of a name: the pattern `x∷[]` is one variable that "
              "matches any list, and so is `n+1`."),
    "CL005": ("warning", "a parameter's name inside a pattern",
              "A parameter's name in a pattern binds a new variable; it does not compare with the parameter."),
    "CL006": ("warning", "a `λ`, `let` or quantifier binds a parameter's name again",
              "Inside it the name no longer means the parameter, or `result`."),
    "CL007": ("warning", "`--` inside a clause",
              "A clause is AnTT, where `--` starts a comment: the rest of the line is not part of the contract."),
    "CL008": ("warning", "`.new` in a precondition or an invariant",
              "A reference's `.new` in a `requires` or an invariant can make the contract empty."),
    "CL009": ("warning", "an existential over a struct from `types`",
              "An existential over a struct ignores its invariant, so a proof can make up a value that no "
              "program could hold. State the invariant beside it."),
    "CL010": ("warning", "an equation on a value whose type hides its contents",
              "A clause sees nothing inside a Cell, RefCell, OnceCell, Mutex, RwLock, OnceLock, LazyCell, "
              "LazyLock, TakeOnce, atomic or Weak, and any two C function pointers, Wakers or unread "
              "MaybeUninits are equal. `result ≡ a` then holds of a function that returns something else."),
    "CL101": ("info", "subtraction, division or `^` in a clause",
              "In AnTT `-` stops at 0, a division by 0 gives 0, and `^` is a power, not exclusive or."),
    "CL102": ("info", "a clause cites a constant of the code through `types.`",
              "`types.LIMIT` is whatever the code defines: editing the constant changes every claim that "
              "cites it. Inside a module it is still the crate root's; the module's is `types.MODULE-LIMIT`."),
}

OPAQUE = ("Cell", "RefCell", "OnceCell", "Mutex", "RwLock", "OnceLock", "LazyCell", "LazyLock", "TakeOnce",
          "Weak", "Waker", "MaybeUninit")
OPAQUE_RE = re.compile(r"\b(?:" + "|".join(OPAQUE) + r"|Atomic[A-Za-z0-9]+)\b|extern\s+\"C\"\s+fn")

# Names that stand in patterns as constructors of the logic or the prelude.
KNOWN_CONSTRUCTORS = {"Some", "None", "Ok", "Err", "inl", "inr", "tt", "true", "false", "zero", "suc",
                      "refl", "yes", "no"}
PATTERN_GLUE = "∷+*≡≤<>=/^"


class Finding:
    def __init__(self, rule, path, line, col, text, clause):
        self.rule, self.path, self.line, self.col, self.text, self.clause = rule, path, line, col, text, clause

    def as_dict(self):
        level, title, why = RULES[self.rule]
        return {"rule": self.rule, "level": level, "path": self.path, "line": self.line, "column": self.col,
                "what": title, "found": self.text, "clause": self.clause, "why": why}


# --------------------------------------------------------------------------- reading the text


def blank_comments(src: str) -> str:
    """The source with Rust comments and string contents turned to spaces, positions kept.
    Clause bodies are found on this; their own text is then read from the original."""
    out, i, n = list(src), 0, len(src)
    while i < n:
        c = src[i]
        if src.startswith("//", i):
            j = src.find("\n", i)
            j = n if j < 0 else j
            for k in range(i, j):
                out[k] = " "
            i = j
        elif src.startswith("/*", i):
            depth, j = 1, i + 2
            while j < n and depth:
                if src.startswith("/*", j):
                    depth, j = depth + 1, j + 2
                elif src.startswith("*/", j):
                    depth, j = depth - 1, j + 2
                else:
                    j += 1
            for k in range(i, j):
                if out[k] != "\n":
                    out[k] = " "
            i = j
        elif c == '"':
            j = i + 1
            while j < n and src[j] != '"':
                j += 2 if src[j] == "\\" else 1
            for k in range(i + 1, min(j, n)):
                if out[k] != "\n":
                    out[k] = " "
            i = j + 1
        else:
            i += 1
    return "".join(out)


def matching(text: str, at: int, open_: str, close: str) -> int:
    """The index of the bracket that closes the one at `at`, or -1."""
    depth = 0
    for i in range(at, len(text)):
        if text[i] == open_:
            depth += 1
        elif text[i] == close:
            depth -= 1
            if depth == 0:
                return i
    return -1


CLAUSE_RE = re.compile(r"\b(" + "|".join(CLAUSE_WORDS) + r")\b(\s+[A-Za-z_][A-Za-z0-9_]*)?\s*\{")
FN_RE = re.compile(r"\bfn\s+([A-Za-z_][A-Za-z0-9_]*)")


def split_top(text: str, sep: str) -> list[tuple[int, str]]:
    """`text` cut at each `sep` that is inside no bracket; each part with its offset."""
    parts, depth, start = [], 0, 0
    i = 0
    while i < len(text):
        c = text[i]
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
        elif depth == 0 and text.startswith(sep, i):
            parts.append((start, text[start:i]))
            start = i + len(sep)
            i += len(sep)
            continue
        i += 1
    parts.append((start, text[start:]))
    return parts


def signature_before(clean: str, at: int) -> tuple[dict[str, str], str]:
    """The parameters (name → type text) and the return type of the function whose clauses stand at `at`."""
    fns = [m for m in FN_RE.finditer(clean, max(0, at - 4000), at)]
    if not fns:
        return {}, ""
    m = fns[-1]
    open_at = clean.find("(", m.end())
    if open_at < 0 or open_at > at:
        return {}, ""
    close_at = matching(clean, open_at, "(", ")")
    if close_at < 0 or close_at > at:
        return {}, ""
    # a body's brace between the signature and the clause means the clause is another item's
    between = clean[close_at:at]
    params = {}
    for _, part in split_top(clean[open_at + 1:close_at], ","):
        part = part.strip()
        if not part:
            continue
        if ":" in part:
            name, ty = part.split(":", 1)
            name = name.replace("mut ", " ").strip()
            if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
                params[name] = ty.strip()
        elif part.endswith("self"):
            params["self"] = part
    ret = ""
    rm = re.match(r"\)\s*->\s*([^{;]*?)\s*(?:\b(?:" + "|".join(CLAUSE_WORDS) + r"|where)\b|$)", between, flags=re.S)
    if rm:
        ret = rm.group(1).strip()
    return params, ret


# --------------------------------------------------------------------------- the rules


def patterns_in(body: str) -> list[tuple[int, str, str]]:
    """Every pattern of the clause: (offset, text, kind) with kind `elim` or `let`."""
    out = []
    for m in re.finditer(r"\belim\b", body):
        open_at = body.find("[", m.end())
        if open_at < 0:
            continue
        # (a scrutinee may itself hold brackets, as in `elim (f [ 1 ]) [ … ]`: take the last
        # bracket group that holds an arrow)
        close_at = matching(body, open_at, "[", "]")
        while close_at > 0 and "↦" not in body[open_at:close_at]:
            nxt = body.find("[", close_at)
            if nxt < 0:
                break
            open_at, close_at = nxt, matching(body, nxt, "[", "]")
        if close_at < 0:
            continue
        for off, arm in split_top(body[open_at + 1:close_at], "|"):
            if "↦" in arm:
                out.append((open_at + 1 + off, arm.split("↦", 1)[0], "elim"))
    for m in re.finditer(r"\blet\s+([^=\n]+?)\s*=(?!=)", body):
        pat = m.group(1)
        # `let x : T = e` is a typed binding, not a pattern
        if ":" in pat and "::" not in pat:
            pat = pat.split(":", 1)[0]
        out.append((m.start(1), pat, "let"))
    return out


TOKEN_RE = re.compile(r"[^\s(),]+")


def lint_clause(word: str, body: str, params: dict[str, str], ret: str) -> list[tuple[str, int, str]]:
    """(rule, offset in body, the text found) for one clause."""
    found = []
    names = set(params) | {"result"}

    for off, pat, kind in patterns_in(body):
        tokens = [(m.start(), m.group()) for m in TOKEN_RE.finditer(pat)]
        for i, (toff, tok) in enumerate(tokens):
            at = off + toff
            bare = tok.strip("[]{}")
            if not bare:
                continue
            if "::" in bare:
                found.append(("CL002", at, tok))
            elif re.fullmatch(r"-\d\w*|\d+(?:[iuf](?:8|16|32|64|128|size))|'(?:\\.|[^'])'|\"[^\"]*\"", bare):
                found.append(("CL003", at, tok))
            elif re.fullmatch(r"[A-Z][A-Z0-9_]+", bare) and bare not in KNOWN_CONSTRUCTORS:
                found.append(("CL001", at, tok))
            elif (any(g in bare for g in PATTERN_GLUE) and re.search(r"[A-Za-z0-9_\]]", bare)
                  and len(bare) > 1 and not bare.startswith("◌")):
                found.append(("CL004", at, tok))
            elif bare in names and bare != "result" and (i > 0 or kind == "let" or len(tokens) == 1):
                # (the head of an `elim` arm is a constructor; any other place binds)
                if not (kind == "elim" and i == 0 and len(tokens) > 1):
                    found.append(("CL005", at, tok))

    for m in re.finditer(r"λ\s*((?:[A-Za-z_][A-Za-z0-9_']*\s*)+)\.", body):
        for nm in m.group(1).split():
            if nm in names:
                found.append(("CL006", m.start(), f"λ {nm}."))
    for m in re.finditer(r"\(\s*((?:[A-Za-z_][A-Za-z0-9_']*\s+)*[A-Za-z_][A-Za-z0-9_']*)\s*:\s*[^()]*\)\s*(→|×)", body):
        for nm in m.group(1).split():
            if nm in names:
                found.append(("CL006", m.start(), f"({nm} : …) {m.group(2)}"))
    for m in re.finditer(r"\blet\s+([A-Za-z_][A-Za-z0-9_']*)\s*(?::[^=]*)?=(?!=)", body):
        if m.group(1) in names:
            found.append(("CL006", m.start(), f"let {m.group(1)} ="))

    # (inside a string, or glued into a name, `--` is no comment)
    for m in re.finditer(r"(?<![^\s(\[{])--", body):
        line_start = body.rfind("\n", 0, m.start()) + 1
        if body.count('"', line_start, m.start()) % 2 == 1:
            continue
        rest = body[m.start():].split("\n", 1)[0]
        found.append(("CL007", m.start(), rest.strip()[:60]))

    if word in ("requires", "invariant"):
        for m in re.finditer(r"[A-Za-z_)][A-Za-z0-9_.)]*\.new\b", body):
            found.append(("CL008", m.start(), m.group()))

    for m in re.finditer(r"\(\s*[A-Za-z_][A-Za-z0-9_']*\s*:\s*(types\.[A-Za-z0-9_.\-]+)[^()]*\)\s*×", body):
        found.append(("CL009", m.start(), m.group().strip()))

    if "≡" in body:
        # Only an equation between two VALUES is flagged (`result ≡ a`, `x.now ≡ y.now`): against a
        # constructor or a literal a lock's equation speaks of its level, which a clause does see.
        opaque = {n for n, t in params.items() if OPAQUE_RE.search(t)}
        if ret and OPAQUE_RE.search(ret):
            opaque.add("result")
        side = r"([a-z_][A-Za-z0-9_]*)((?:\.[a-z_][A-Za-z0-9_\-]*)*)"
        for m in re.finditer(r"(?<![A-Za-z0-9_.\-])" + side + r"\s*≡\s*" + side + r"(?![A-Za-z0-9_.\-(])", body):
            left, right = m.group(1), m.group(3)
            if left in names and right in names and (left in opaque or right in opaque):
                n = left if left in opaque else right
                ty = ret if n == "result" else params[n]
                found.append(("CL010", m.start(), f"{m.group().strip()}   ({n} : {ty[:40]})"))

    for m in re.finditer(r"(?<=\s)(-|/|\^)(?=\s)", body):
        found.append(("CL101", m.start(), m.group()))
    for m in re.finditer(r"\btypes\.(?:[a-z0-9_]+-)*[A-Z][A-Z0-9_]+\b", body):
        found.append(("CL102", m.start(), m.group()))
    return found


def lint_text(src: str, path: str) -> list[Finding]:
    clean = blank_comments(src)
    line_starts = [0]
    for i, c in enumerate(src):
        if c == "\n":
            line_starts.append(i + 1)

    def where(pos: int) -> tuple[int, int]:
        lo, hi = 0, len(line_starts) - 1
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if line_starts[mid] <= pos:
                lo = mid
            else:
                hi = mid - 1
        return lo + 1, pos - line_starts[lo] + 1

    out = []
    for m in CLAUSE_RE.finditer(clean):
        open_at = m.end() - 1
        close_at = matching(clean, open_at, "{", "}")
        if close_at < 0:
            continue
        # the clause's own text comes from the original, with Rust's // comments blanked only:
        # inside a clause `--` is the comment that matters, and strings are AnTT's
        body = src[open_at + 1:close_at]
        params, ret = signature_before(clean, m.start())
        shown = " ".join(body.split())
        shown = shown if len(shown) <= 140 else shown[:137] + "…"
        for rule, off, text in lint_clause(m.group(1), body, params, ret):
            line, col = where(open_at + 1 + off)
            out.append(Finding(rule, path, line, col, text, f"{m.group(1)} {{ {shown} }}"))
    return out


# --------------------------------------------------------------------------- the command


def files_of(paths: list[str]) -> list[pathlib.Path]:
    out = []
    for p in paths:
        p = pathlib.Path(p)
        if p.is_dir():
            out += sorted(q for q in p.rglob("*.rt") if q.is_file())
        elif p.is_file():
            out.append(p)
        else:
            raise SystemExit(f"contractlint: {p}: no such file or folder")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("paths", nargs="*")
    ap.add_argument("--info", action="store_true", help="also show the low-priority reminders (CL1xx)")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--rules", action="store_true", help="list the rules and stop")
    ap.add_argument("--only", help="comma-separated rule ids to keep")
    ap.add_argument("--summary", action="store_true", help="counts by rule only")
    args = ap.parse_args(argv)
    if args.rules:
        for rid, (level, title, why) in RULES.items():
            print(f"{rid} [{level}] {title}\n    {why}")
        return 0
    if not args.paths:
        ap.print_usage(sys.stderr)
        return 2
    only = set(args.only.split(",")) if args.only else None
    findings, read = [], 0
    for f in files_of(args.paths):
        try:
            src = f.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        read += 1
        for x in lint_text(src, str(f)):
            level = RULES[x.rule][0]
            if (level == "info" and not args.info) or (only and x.rule not in only):
                continue
            findings.append(x)
    warnings = sum(RULES[x.rule][0] == "warning" for x in findings)
    if args.json:
        print(json.dumps([x.as_dict() for x in findings], indent=2, ensure_ascii=False))
    elif args.summary:
        counts = {}
        for x in findings:
            counts[x.rule] = counts.get(x.rule, 0) + 1
        for rid in sorted(counts):
            print(f"{rid} {counts[rid]:6d}  {RULES[rid][1]}")
        print(f"{read} file(s), {warnings} warning(s), {len(findings) - warnings} reminder(s)")
    else:
        for x in findings:
            level, title, why = RULES[x.rule]
            print(f"{x.path}:{x.line}:{x.col}: {level} {x.rule}: {title}: `{x.text}`")
            print(f"    in  {x.clause}")
            print(f"    why {why}")
        print(f"{read} file(s), {warnings} warning(s), {len(findings) - warnings} reminder(s)", file=sys.stderr)
    return 1 if warnings else 0


if __name__ == "__main__":
    sys.exit(main())
