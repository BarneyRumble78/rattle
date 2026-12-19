# contractlint: clauses that may say less than they read

Rattle's threat model lists ways in which a contract is accepted without any warning and yet
means something other than it appears to
([`THREAT_MODEL_DETAILS.md`, "Contracts that mislead"](../../rattle/docs/THREAT_MODEL_DETAILS.md#contracts-that-mislead)).
The best-known one: `Some LIMIT` in a pattern binds a new variable and matches any `Some`.

`contractlint.py` reads `.rt` files as text and points at clauses that match the cases a text
scan can see. It needs Python 3 only: no compiler, no AnTT, so it runs on a Mac.

```sh
python3 community/contractlint/contractlint.py path/to/crate      # warnings
python3 community/contractlint/contractlint.py --info path        # plus low-priority reminders
python3 community/contractlint/contractlint.py --rules            # what each rule looks for
python3 community/contractlint/contractlint.py --json path
python3 community/contractlint/selftest.py
```

| Rule | Flags | Example |
|---|---|---|
| CL001 | a name in capitals inside a pattern | `elim result [ Some LIMIT ↦ … ]` |
| CL002 | a `Type::Variant` path inside a pattern | `Some Hue::Warm`, `let (Hue::Warm , n) = result` |
| CL003 | a literal with a suffix, sign or quotes inside a pattern | `Some 1u8`, `Some -1`, `Some 'a'` |
| CL004 | an operator with no spaces inside a pattern | `x∷[]`, `n+1` |
| CL005 | a parameter's name inside a pattern | `elim got [ Some wanted ↦ … ]` |
| CL006 | a `λ`, `let` or quantifier that binds a parameter's name again | `(n : ℕ) → result ≡ n` |
| CL007 | `--` inside a clause: the rest of the line is a comment | `result ≡ n -- × (result < 10)` |
| CL008 | `.new` in a `requires` or an invariant | `requires { length queue.new ≡ 0 }` |
| CL009 | an existential over a struct from `types`, which ignores its invariant | `(it : types.Tally) × …` |
| CL010 | an equation between two values whose type hides its contents | `result ≡ a` for `Cell<u8>` |
| CL101 | (reminder) `-`, `/` or `^`: stops at 0, division by 0 is 0, power | |
| CL102 | (reminder) a clause cites a constant of the code through `types.` | |

## What it is not

It is a reading aid. It resolves no names and knows no types beyond the text of a signature, so:

- **It has false alarms.** A trait that happens to be called `Cell` trips CL010; a constructor
  spelled in capitals trips CL001; rebinding a parameter's name on purpose trips CL006.
- **It misses most of the list.** Renamed imports, operators redefined by a crate, clauses in
  `specs/` files, positional parameters, `specs/Allows.antt` entries and everything else that
  needs the compiler's view of names are out of its reach. The threat model's own advice stands:
  if you do not trust a clause's author, state what you need yourself and have it proved.
- **A clean run proves nothing.** It means only that these patterns were not found.

On upstream's own tree (8,002 `.rt` files, 19 December 2026) it gives 54 warnings. Many of them
are in upstream's test cases for exactly these behaviours, which is where one would expect them.
