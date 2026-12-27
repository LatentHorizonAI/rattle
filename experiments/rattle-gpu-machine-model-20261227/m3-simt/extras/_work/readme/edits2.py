# Static README edits, part 2 ({{NAME}} placeholders are filled from the receipts by assemble.py).
from edits1 import E

E("""**(6) Issue-count model.**
* `divergent_branch_cost`: a branch costs one issue + cost(then, taken) + cost(else, not_taken).
* `cost_idle`: with no lane of the 32 active nothing is issued.
* `uniform_branch_cost_then` / `uniform_branch_cost_else`: a uniform branch costs one issue plus one
  side under the whole active set (`uniform_taken_is_active`, `uniform_not_taken_is_active`).""",
"""**(6) Issue-count model.** `issue active` is 1 if some lane below 32 is active and 0 otherwise; lanes
32 and above are free in this model (see Limits). Below, T and N are the taken and not-taken sets
`taken_set active e R` and `not_taken_set active e R`.
* `divergent_branch_cost` is the definition of `cost` for a branch, restated and proved by `refl`
  (`unfolding cost`): `cost (If e s t) active R ≡ issue active + cost s T R + cost t N (wexec s T R)`.
  It holds for every branch, divergent or not, and says nothing beyond the definition.
* `cost_idle`: if no lane below 32 is active (`any_below 32 active ≡ false`), then
  `cost s active R ≡ 0`, even when lanes 32 and above are active and their registers change.
* `uniform_branch_cost_then` / `uniform_branch_cost_else`: if every active lane's condition holds
  (fails), then `cost (If e s t) active R ≡ issue active + cost s active R` (`+ cost t active R`):
  the branch issue (1 if some lane below 32 is active, else 0) plus one side under the whole active
  set (`uniform_taken_is_active`, `uniform_not_taken_is_active`).
* `issue_busy` *(extras)*: if `l < 32` and `p l ≡ true`, then `issue p ≡ 1` (the positive counterpart
  of `cost_idle`'s premise).
* `branch_cost_splits` *(extras)*, for every branch, divergent or not:
  `cost (If e s t) active R + issue T + issue N ≡ issue active + cost (If e s t) T R + cost (If e s t) N (wexec (If e s t) T R)`.
  Running a branch under the whole warp costs what running it under the taken lanes and then, on the
  result, under the not-taken lanes costs, except that the branch instruction itself is issued once
  instead of once per half. The proof uses that the not-taken lanes are untouched while `then` runs,
  so they still fail the condition afterwards.
* `divergent_branch_cost_both_sides` *(extras)*: if some lane `l1 < 32` is in T and some lane
  `l2 < 32` is in N (the branch diverges on hardware lanes), then
  `cost (If e s t) active R ≡ 1 + cost s T R + cost t N (wexec s T R)` and
  `cost (If e s t) active R + 1 ≡ cost (If e s t) T R + cost (If e s t) N (wexec (If e s t) T R)`:
  the branch is issued exactly once, and the warp pays both uniform halves in full, sharing only that
  one issue.
* Not proved: a lower bound for arbitrary sides, such as "each side of a divergent branch costs at
  least one issue". `cost` is plain `pub` in the frozen theory, so the extras cannot open it, and the
  theory exports cost equations only for `If` (plus `cost_idle` and the uniform-branch costs). Such a
  bound needs the cost equations of `Assign`, `Seq` and `While`, which only the theory file can give.""")

E("""**The demo program.** `demo_exec_closed` (its thread semantics equals 8 guarded steps after the
first branch, for 32-bit lane and input), `demo_exec_unrolled` (the same, written out as the oracle
computes it), `demo_warp_lane` (on a warp, every active lane ends with `demo_exec lane x_lane` in r1,
whatever the divergence), `demo_r1_init_lt`, `demo_body_r1_lt`.""",
"""**The demo program.** `demo_exec_closed` (for lane < 2^32 and x < 2^32, its thread semantics equals 8
guarded steps after the first branch), `demo_exec_unrolled` (the same, written out as the oracle
computes it, same hypotheses), `demo_warp_lane` (for every active set, per-lane inputs `X` and lane
`l` with `active l ≡ true`, starting from registers `demo_init (X k)` in every lane k, lane l ends
with `demo_exec l (X l)` in r1, whatever the divergence), `demo_r1_init_lt` (x < 2^32),
`demo_body_r1_lt`.

**Refuted weakenings** *(extras)*. `uniform_branch_then_needs_uniformity`,
`split_warp_needs_disjointness` and `cover_needs_bound` each prove `(statement) → ⊥` for the
statement of `uniform_branch_then`, `split_warp_independent` or `taken_not_taken_cover` with its
hypothesis dropped, which are exactly the statements of the builder's mutants m09, m18 and m08. Each
instantiates the statement at a concrete counterexample that the checker evaluates:
* condition `Const 0`, `then` = `r0 := 1`, `else` = `Skip`, all lanes active, all registers 0: lane 0's
  r0 is 0 after the branch but 1 after the `then` side alone;
* `r0 := r0 + 1` with A = B = every lane, registers 0: lane 0's r0 is 1 after one run of the union but
  2 after the two group runs;
* a = 2^32, c = 0: the union of two words below 2^32 is below 2^32, so it cannot equal a.""")

E("""`cnd` is the warp's condition word (bit l = lane l's condition holds, e.g. a ballot of it). The
contract functions are defined from the model's lane sets, so with `taken_word_model` etc. the
proved code computes the masks of `wexec`'s `taken_set`, `not_taken_set` and loop continuation set.""",
"""`cnd` is the warp's condition word (bit l = lane l's condition holds, e.g. a ballot of it). The
contract functions are defined from the model's lane sets. Composing an export's contract with
`taken_word_model` (or `not_taken_word_model`, `loop_continue_word_model`) shows that, given
`mask_of active` and the ballot word `mask_of (cond_ballot e R)`, the proved code returns the 32-lane
mask of `wexec`'s `taken_set` (`not_taken_set`, loop continuation set). That takes two facts; no
single theorem states it.""")

E("""For masks on silicon, compare a ballot (`__ballot_sync(0xffffffff, cond) & active`) with
`gpu_mm_simt_taken(active, ballot)`; do not read `__activemask()` inside a branch as the model's
taken set, because on sm_75 (independent thread scheduling) NVIDIA does not guarantee which threads
are converged at that point.""",
"""
**Masks on silicon.** Do not compare `__ballot_sync(0xffffffff, cond) & active` with
`gpu_mm_simt_taken(active, ballot)`: both sides compute `active & ballot`, so that test checks only
the GPU's bitwise AND, not divergence. (An earlier version of this README advised exactly that.)
Instead, let each lane set a flag inside the side it actually executes, and ballot the flags after
the warp has reconverged (all 32 lanes of the warp launched):

```c
bool in_set = /* this lane is in the active set of the branch under test */;
bool c      = /* this lane's branch condition */;
unsigned active    = __ballot_sync(0xffffffffu, in_set);    /* before the branch, converged */
unsigned cond_word = __ballot_sync(0xffffffffu, c);
bool ran_then = false, ran_else = false;
if (in_set) {
    if (c) { ran_then = true; /* then side */ }
    else   { ran_else = true; /* else side */ }
}
__syncwarp();                                                /* reconverge */
unsigned then_word = __ballot_sync(0xffffffffu, ran_then);
unsigned else_word = __ballot_sync(0xffffffffu, ran_else);
/* expected: then_word == gpu_mm_simt_taken(active, cond_word)
             else_word == gpu_mm_simt_not_taken(active, cond_word)
             gpu_mm_simt_reconverge(then_word, else_word) == active */
```

For a loop, let each lane count its body runs and record its condition at each test; after the
loop, `__ballot_sync(0xffffffffu, runs > k)` is the set that ran the body a (k+1)-th time, to be
compared with m_{k+1} in the chain m_0 = active, m_{k+1} = `gpu_mm_simt_loop_continue(m_k, c_k)`,
where c_k is the ballot of the conditions recorded at the (k+1)-th test (0 for lanes that had already
left). Do not read `__activemask()` inside a branch as the model's taken set: on sm_75 (independent
thread scheduling) NVIDIA does not guarantee which threads are converged at that point. The main
silicon check stays the per-lane comparison of the demo program with `gpu_mm_simt_demo`.""")

E("""* **Proved in AnTT** (machine-checked, no hole, axiom or postulate; checked by `antt` and again,
  from a fresh cache, by the independent `antt-core` with both kernels): every theorem above. They
  are statements about the model.
* **Proved in Rattle** (theorem, typing and verdict stages of the pinned compiler): each export's
  `ensures` clause against the theory functions, for every `u32` input.
* **Tested** (the compiled `.so`, after the backend): 5,349,302 calls against independent
  Python references with 0 mismatches, and 4,000 Python warp simulations
  (random active masks, both branch orders) agreeing lane by lane with the export
  (0 mismatches). See `receipts/native_test.json`.
* **Refused** (negative controls): 18 of 18 deliberately wrong variants are
  rejected, each with its target theorem or export among the refused declarations; for the
  7 crate mutants a concrete input shows the mutant body disagreeing with the model while
  the proved library agrees with it. See `receipts/mutants.json`.""",
"""* **Proved in AnTT** (machine-checked, no hole, axiom or postulate; checked by `antt` and again,
  from a fresh cache, by the independent `antt-core` with both kernels): every theorem above. They
  are statements about the model.
* **Trusted base of the AnTT proofs.** Both AnTT kernels accept answers from the native ℕ extension:
  the project file sets `"native-extensions": ["nat"]`, and `antt-core` runs with
  `--allow-native-ext nat`. In `receipts/dual_kernel.txt`, `antt check` reports that native code
  answered in the checks of 939 kernel items, and `antt-core --kernel both` reports that 1,258 of the
  6,142 items it checked took an answer from native code. For the review lemmas,
  `receipts/v2/review_check.txt` reports {{RC_NATIVE}} kernel items and
  `receipts/v2/review_dual_kernel.txt` reports {{RD_NATIVE}} of {{RD_ITEMS}} items. Those answers are
  trusted, not re-derived by either kernel.
* **Proved in Rattle** (theorem, typing and verdict stages of the pinned compiler): each export's
  `ensures` clause for its source body, against the theory functions, for every `u32` input. The
  Rattle compiler build and the core-library contracts it uses are trusted.
* **Tested, not proved: the compiled `.so`.** Rattle's verdict covers the source bodies. Its own
  output says "No theorem covers the executable." and that it also trusts the backend, the link and
  libc (`runs/final/verdict.stderr`, line 87); the object stage notes that the specialized code is
  covered by no theorem (`runs/final/object.stderr`). The library is checked empirically only:
  5,349,302 calls against independent Python references with 0 mismatches, and 4,000 Python warp
  simulations (random active masks, both branch orders) agreeing lane by lane with the export
  (0 mismatches). See `receipts/native_test.json`.
* **Refused** (negative controls): 18 of 18 builder mutants are rejected, each refused at its target
  theorem or export (for m11, m12, m15 and m17 the receipt finds the target through the refusal site,
  the export's hand-written proof in `Lib.antt`; their lists of refused declarations are empty);
  for the 7 crate mutants a concrete input shows
  the mutant body disagreeing with the model while the proved library agrees with it
  (`receipts/mutants.json`; see the notes on the weaker ones under *Mutants*). Added after review:
  {{RM_REJ}} of {{RM_TOT}} review mutants (`receipts/v2/extras_mutants.json`) and {{CM_REJ}} of {{CM_TOT}}
  adapted crate mutants (`receipts/v2/crate_mutants_adapted.json`). The independent verifier's own
  10 of 10 mutants are in `verify/mutants/`.""")

E("""| mutants | 18 of 18 REJECTED, target refused in 18, confirming counterexample for all 7 crate mutants | `receipts/mutants.json` |""",
"""| mutants | 18 of 18 REJECTED, target refused in 18 (for m11, m12, m15 and m17 through the refusal site; see *Mutants* on how strong each refusal is), confirming counterexample for all 7 crate mutants | `receipts/mutants.json` |""")
