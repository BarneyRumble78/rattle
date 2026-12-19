---
name: antt-short
description: A short AnTT reference for small local models that write proofs against a kernel. Use for .antt files and AnTT refusals.
license: Apache-2.0
---

# AnTT, short

AnTT is a proof checker with Agda-like syntax. It is NOT Lean and NOT Agda. A proof is a term.
Tactics (`omega`, `grind`, `rw`, `simp`) are terms that stand where a proof is expected.

## A whole file that the kernel accepts

```antt
from Prim.Native.Nat use suc, zero, ℕ, ◌+◌, ◌≤◌
from native.Bool use leb
from std.Bool use cond
from std.List use List, [], ◌∷◌
from std.Path use refl, sym, ◌≡◌

len : List ℕ → ℕ
len [] = 0
len (x ∷ xs) = suc (len xs)

app : List ℕ → List ℕ → List ℕ
app [] ys = ys
app (x ∷ xs) ys = x ∷ app xs ys

-- induction = clauses; the induction hypothesis is the recursive call, given to the tactic
len_app : (xs ys : List ℕ) → len (app xs ys) ≡ len xs + len ys
unfolding len app
len_app [] ys = omega
len_app (x ∷ xs) ys = omega (len_app xs ys)

app_nil : (xs : List ℕ) → app xs [] ≡ xs
unfolding app
app_nil [] = refl
app_nil (x ∷ xs) = rw (app_nil xs) refl

smaller : ℕ → ℕ → ℕ
smaller a b = cond (leb a b) a b

-- `grind` splits on the test inside `cond`
smaller_le : (a b : ℕ) → (smaller a b ≤ a) × (smaller a b ≤ b)
unfolding smaller
smaller_le a b = grind

-- a pair: the witness, then the proof; `×` is "and"
pair : (a : ℕ) → (m : ℕ) × (a ≤ m)
pair a = (a + 1, omega)
```

## Ten rules

1. **Definitions are shut.** To compute with `f` in a proof, write `unfolding f` on the line
   under the proof's signature. Name every definition the proof must open.
2. **Induction is recursion**: one clause per constructor; pass the recursive call to the tactic:
   `omega (len_app xs ys)`.
3. Patterns are `zero` and `suc n`, `[]` and `x ∷ xs`. Never `0`, `n + 1`, `x::xs`.
4. Spaces around every operator: `a + b`, `x ∷ xs`. `a+b` is ONE name.
5. `≡` is equality, `refl` proves `a ≡ a`, `sym p`, `p ∙ q`, `ap f p`.
6. `×` is "and"; a pair type `(m : ℕ) × P m` is "exists"; build it as `(witness, proof)`.
7. Order of marks: `abbrev pub f`, `unfoldable pub f`. Not `pub abbrev`.
8. Names: snake case, with a dash between two names: `add_comm`, `zero-add`, `add-zero`.
9. No `sorry`, no `axiom`, no `?hole` in an answer. They are refused.
10. Try `omega` first, then `grind`, then a proof by hand.

## Refusals and what to write

| The kernel says | Write |
|---|---|
| "`f` does not unfold here" / "write the line `unfolding f`" | the line `unfolding f` under the signature, exactly as it says |
| `Parse`: "the marks are written in the order `pattern unfoldable abbrev pub`" | `abbrev pub f`, not `pub abbrev f` |
| `Scope`: "has no `add_zero` … did you mean `add-zero`?" | the name it suggests, on the `use` line and in the body |
| `Scope`: "… is not in scope" | a `from MODULE use NAME` line; the message often names the module |
| `ExpectedFunctionType`: "this λ is checked against a type not yet determined" | give the λ a type: define a named function instead |
| `ExpectedRecord` on a tuple | the `unfolding` line it names, so that the type is seen as a pair |
| `TacticRefused`: "`omega`: the goal does not follow … at `n` = 1" | a missing fact: pass the recursive call or hypothesis, `omega (h)`, or try `grind` |
| `TypeMismatch` at `n + 1` or a numeral | `omega`; write patterns as `suc n` |
| warning: "this pattern binds a variable spelled like a definition" | the name is not a constructor: it matches everything. Use an equation |
| `DependsOnUnadmitted` | fix the declaration it names first: this one was not checked |
| `MissingCases` | paste the clause it prints |
| `ResourceLimit` | say less: fewer names on `unfolding`, a smaller lemma, `omega` on a smaller goal |

Read only the FIRST sentence of a refusal: it usually says exactly what to write.
