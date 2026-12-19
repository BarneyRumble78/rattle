# From Lean 4 to AnTT, side by side

Nine things a Lean user writes on day one, each next to the AnTT that does the same.

- **The AnTT is checked.** Every AnTT line here is in [`src/`](src), which the kernel accepts
  (`antt check --no-cache src`, exit status 0), and CI checks it again on every change.
- **The Lean is not checked here**: it is written from Lean 4's documentation, for comparison
  only.

For everything else, read [the AnTT skill](../../skills/antt/SKILL.md), which has a longer table of
Lean habits to drop, and [the primer](../../antt/docs/primer.md).

```sh
cd community/lean-to-antt && ../../antt/target/release/antt check src
```

## 1. Definitions are shut — [`Defs.antt`](src/Defs.antt)

```lean
def double (n : Nat) : Nat := n + n
example : double 3 = 6 := rfl
```

```antt
pub double : ℕ → ℕ
double n = n + n

pub double_three : double 3 ≡ 6
unfolding double
double_three = refl
```

The biggest surprise. Without the `unfolding double` line AnTT refuses `refl`: "`double` does not
unfold here". A definition does not compute for its users until a declaration opens it. Use
`abbrev` for what should always unfold. In return, a shut call is compared by its arguments
alone, which keeps checks fast and predictable.

## 2. Induction is recursion — [`Induction.antt`](src/Induction.antt)

```lean
theorem len_app (xs ys : List Nat) : (xs ++ ys).length = xs.length + ys.length := by
  induction xs with
  | nil => simp
  | cons x xs ih => simp [ih]; omega
```

```antt
pub len_app : (xs ys : List ℕ) → len (app xs ys) ≡ len xs + len ys
unfolding len app
len_app [] ys = omega
len_app (x ∷ xs) ys = omega (len_app xs ys)
```

There is no `induction` tactic. Write the cases as clauses. The induction hypothesis is the
recursive call, handed to the tactic in its list.

## 3. Tactics are terms — [`Rewrite.antt`](src/Rewrite.antt)

| Lean | AnTT |
|---|---|
| `by rw [h]` | `rw h refl` |
| `by rw [h] at k; exact k` | `rw h at k` |
| `by simp [a, b]` | `simp (a, b)`: the list is all it uses |
| `by omega` | `omega` |
| `(h₁.trans h₂).symm` | `sym (p ∙ q)` |
| `Nat.add_comm a b` | `add_comm a b` (from `native.Nat`) |

There is no goal state and no `by` block. A tactic stands where a proof is expected and is
checked against that place's type.

## 4. Structures and existentials — [`Records.antt`](src/Records.antt)

```lean
structure Span where
  lo : Nat
  hi : Nat
  ordered : lo ≤ hi

example (a b : Nat) (h : a + 2 ≤ b) : ∃ m, a < m ∧ m < b := ⟨a + 1, by omega, by omega⟩
```

```antt
pub record Span : Type 0 where
  lo : ℕ
  hi : ℕ
  ordered : lo ≤ hi

pub between : (a b : ℕ) → a + 2 ≤ b → (m : ℕ) × (a < m) × (m < b)
between a b h = (a + 1, omega, omega)
```

`∃` is a pair type with the witness in it, and `∧` is `×`. A pair type is flat: the three parts
above are `.0 .1 .2`, not nested pairs. For a truncated `∃` there is `∥ … ∥₁`.

## 5. Type classes are records — [`Classes.antt`](src/Classes.antt)

```lean
def twice [Mul α] (a : α) : α := a * a
```

```antt
pub twice : {A : Type 0} ⦃m : Monoid A⦄ → A → A
twice ⦃m⦄ a = m.op a a

instance abbrev pub nat_add : Monoid ℕ
nat_add = record { op = λ a b. a + b; unit = 0; assoc = add_assoc; left = zero-add; right = add-zero }
```

The class is an ordinary `record`, the instance argument is written in `⦃ ⦄`, and an instance is
declared with `instance abbrev`.

## 6. Matching, and the trap — [`Matching.antt`](src/Matching.antt)

```antt
pub LIMIT : ℕ
LIMIT = 10

pub is_limit : Option ℕ → Bool
is_limit none = false
is_limit (some LIMIT) = true      -- binds a new variable called LIMIT: matches EVERY some

pub surprise : is_limit (some 3) ≡ true
unfolding is_limit
surprise = refl                   -- accepted
```

Lean behaves the same way: a name in a pattern that is not a constructor binds a variable. AnTT
warns here ("this pattern binds a variable spelled like a definition"). Inside a **Rattle
contract** that warning is not shown, which is why Rattle's threat model lists `Some LIMIT` as a
contract that misleads. Write an equation instead: `result ≡ some LIMIT`.
[`community/contractlint`](../contractlint/README.md) looks for this in `.rt` files.

## 7. `if`, and deciding — [`Deciding.antt`](src/Deciding.antt)

```lean
def smaller (a b : Nat) : Nat := if a ≤ b then a else b
theorem smaller_le (a b : Nat) : smaller a b ≤ a ∧ smaller a b ≤ b := by
  unfold smaller; split <;> omega
```

```antt
pub smaller : ℕ → ℕ → ℕ
smaller a b = cond (leb a b) a b

pub smaller_le : (a b : ℕ) → (smaller a b ≤ a) × (smaller a b ≤ b)
unfolding smaller
smaller_le a b = grind
```

`if` on a Boolean test is `cond`. `grind` splits on the test, so no `split` is needed.

## 8. Equality is a path — [`Paths.antt`](src/Paths.antt)

| Lean | AnTT |
|---|---|
| `a = b`, `rfl` | `a ≡ b`, `refl` |
| `Eq.symm`, `Eq.trans` | `sym`, `p ∙ q` |
| `congrArg f h` | `ap f p` |
| `funext h` (an axiom-backed theorem) | `fun_ext h`, a plain definition: `λ i x. h x i` |
| `propext`, `Classical.choice` | opt-in axioms (`lem`, `ac`), listed in the project file |

`≡` is a cubical path type, so function extensionality computes. A `λ` needs a known type:
`(λ n. n + 1) ≡ …` alone is refused with `ExpectedFunctionType`. Name the functions, or write
`◌≡◌ {A = ℕ → ℕ}`.

## 9. Sections — [`Sections.antt`](src/Sections.antt)

```lean
section
variable {α : Type} (f : α → α)
def iterate : Nat → α → α
  | 0, a => a
  | n + 1, a => f (iterate n a)
end
```

```antt
mod _ {A : Type 0} (f : A → A) where
  pub iterate : ℕ → A → A
  iterate zero a = a
  iterate (suc n) a = f (iterate n a)
```

Patterns are `zero` and `suc n`, never `0` or `n + 1`.
