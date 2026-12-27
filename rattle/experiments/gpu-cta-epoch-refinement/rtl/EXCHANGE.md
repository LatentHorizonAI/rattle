# Projected word exchange

Run `python3 verify_exchange.py` from this directory with the same Yosys installation as the barrier checks. The recorded run in `exchange.json` passed two SAT induction checks on RTL and generic gates and found counterexamples for six faulty designs.

`exchange.sv` instantiates the 256-thread collector and its eight-warp scoreboard. On reset it latches an arbitrary block `b` in 0–63 and an arbitrary consumer `t` in 0–255. Each run tracks a single shared word for producer `p = (t + 33) mod 256`. The register starts unconstrained. A fresh producer arrival in even generation `2r` writes the word. A fresh consumer arrival in odd generation `2r + 1` commits an index and data word on the same clock edge.

For every arrival mask and tag, `exchange_contract.sv` checks that the word is valid once the producer has arrived and throughout the matching read phase. It checks that the retirement count equals the number of completed rounds plus a possible current-round commit. For the next retirement ordinal `r` starting at zero, the only permitted commit has

- word index `(64*r + b)*256 + t`
- word value `(64*r + b)*256 + p`

The proof checks a reset from arbitrary raw state and preservation under every edge satisfying the invariant. The selectors stay fixed across non-reset edges. Generation 16 entails exactly eight commits. A schedule that withholds an arrival need never reach generation 16.

This projection models accesses as atomic at fresh lane arrival, with no backpressure, external writers or aliasing. Its index counts words from the output base. It checks the commit interface and one shared register across arbitrary selectors. Storage of the full output array, concurrent RAM port arbitration, physical visibility, PTX translation and NVIDIA implementation equivalence remain outside the theorem.
