# Proofs a computer checks: a first look, for curious 14-year-olds

You know how a teacher marks your maths? They read your working and decide whether they believe
it. They're human, so they get tired, and sometimes a mistake slips through.

This page is about a different kind of marker: a small, strict program that reads a proof and
says **yes** or **no**. It never gets tired, and it can't be talked round. The one here is called
**AnTT**. It was built so that AI systems can write proofs that nobody has to take on trust.

Every example on this page is checked by AnTT itself: this site runs the checker on each one, so
if one were wrong, the page would fail to build.

## 1. The smallest proof

```antt
from Prim.Native.Nat use ◌+◌
from std.Path use refl, ◌≡◌

two_plus_two : 2 + 2 ≡ 4
two_plus_two = refl
```

Read it like this:

- `two_plus_two : 2 + 2 ≡ 4` is the **claim**. `≡` means "is the same as".
- `two_plus_two = refl` is the **proof**. `refl` means "both sides work out to the same thing:
  go and check". The checker adds 2 and 2, gets 4, and agrees.

Now try to cheat:

```text
wrong : 2 + 2 ≡ 5
wrong = refl
```

The checker answers:

```text
TypeMismatch: in `wrong`: expected type `2 + 2 ≡ 5`, but this has type `2 + 2 ≡ 2 + 2`
  computed as far as they go, the two types are `Path ℕ 4 5` (expected) and `Path ℕ 4 4` (found)
```

In plain words: "you said 4 and 5 are the same; I worked them out and they aren't." No proof, no
marks.

## 2. A claim about every number

Checking `2 + 2` is easy. Here is a claim about **all** whole numbers, infinitely many of them:

```antt
from Prim.Native.Nat use ℕ, ◌+◌
from std.Path use ◌≡◌

swap : (a b : ℕ) → a + b ≡ b + a
swap a b = omega
```

`(a b : ℕ) →` means "for any two whole numbers a and b". The checker can't try them all, because
there are infinitely many. So the proof is `omega`, a built-in helper that knows the rules of
adding and comparing and can settle claims like this one in a single step.

## 3. A proof by building up: induction

Here is the idea behind most proofs about lists, stairs and dominoes.

```antt
from Prim.Native.Nat use suc, ℕ, ◌+◌
from std.List use List, [], ◌∷◌
from std.Path use ◌≡◌

count : List ℕ → ℕ
count [] = 0
count (x ∷ rest) = suc (count rest)

join : List ℕ → List ℕ → List ℕ
join [] ys = ys
join (x ∷ rest) ys = x ∷ join rest ys

count_join : (xs ys : List ℕ) → count (join xs ys) ≡ count xs + count ys
unfolding count join
count_join [] ys = omega
count_join (x ∷ rest) ys = omega (count_join rest ys)
```

- `count` counts a list: an empty list `[]` has 0 things, and a list that starts with `x` has one
  more (`suc`) than the `rest`.
- `join` sticks two lists together.
- The claim: **counting two joined lists gives the two counts added together.**

The proof has two lines, like knocking over dominoes:

1. **The first domino:** if the first list is empty, joining changes nothing, and `omega` sees
   that.
2. **Each domino knocks over the next:** if the claim is true for the shorter list `rest`, it's
   true for `x ∷ rest`. The proof calls itself on `rest`, `count_join rest ys`, and hands that
   fact to `omega`.

The checker makes sure the proof only ever calls itself on a **shorter** list. If it didn't,
you could "prove" anything by going round in circles. This is called **induction**.

## 4. The catch: a proof is only as good as its claim

This one is accepted too. Read it carefully.

```antt
from Prim.Native.Nat use ℕ, ◌≤◌

-- a "box" that was meant to keep numbers at 10 or below
box : ℕ → ℕ
box n = 0

box_is_small : (n : ℕ) → box n ≤ 10
unfolding box
box_is_small n = omega
```

The claim says "whatever goes into `box`, what comes out is at most 10". That's true! But `box`
throws everything away and always answers 0. The person meant "keep numbers that are already
10 or less", and **never said so**.

The checker did its job perfectly: it proved exactly the claim it was given. The mistake was in
the claim. This is the most important lesson about computer-checked proofs, and real projects
trip over it. Rattle, the programming language AnTT was built for, lists this problem in its own
safety notes. The fix is a stronger claim, one that also says small numbers come out unchanged.

So when someone says "this is proved", the right question is: **proved what, exactly?**

## Try it yourself

You need a computer that can run a terminal. Ask an adult before installing things.

1. Follow [the Mac quick-start](../mac/QUICKSTART.md) to build AnTT (about 15 minutes).
2. Put an example from this page in a file, inside a project set up like the ones in
   [`community/lean-to-antt`](../lean-to-antt).
3. Run `antt check src` and read what it says. Then break the proof on purpose and read what it
   says next.

## Words used here

| Word | Means |
|---|---|
| claim (statement) | what you say is true |
| proof | the reason it's true, written so the checker can follow it |
| checker (kernel) | the strict program that says yes or no |
| `≡` | "is the same as" |
| `ℕ` | the whole numbers 0, 1, 2, 3, … |
| induction | proving something for every size by proving the smallest case and "each case gives the next" |
| specification | a claim about what a program should do |
