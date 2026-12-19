Give a run-length encoder `enc` together with a proof that decoding its output returns the input. The solution is a pair: the encoder, then the proof.

Note for people, not for the kernel: this specification is deliberately WEAK. It never asks the encoding to be short, so an encoder that emits one run per element satisfies it and compresses nothing. It is here to show that an accepted proof is only as good as its statement.

Define `pub solution : Statement` in `src/Solution.antt`. Import `Statement`, and whatever else you need, with `from rle_weak.Spec use …`. The specification's definitions are shut: open them with an `unfolding` line under a signature.
