Give a function `f : ℕ → ℕ` with a proof that its result is at most 10. The solution is a pair: the function, then the proof.

Note for people: this specification is deliberately WEAK. It was meant to describe clamping to 10, but it never says small inputs are kept, so the constant 0 satisfies it.

Define `pub solution : Statement` in `src/Solution.antt`. Import `Statement` with `from clamp_weak.Spec use Statement`.
