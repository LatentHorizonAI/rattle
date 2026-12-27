# Static README edits (old -> new), part 1. Each old text must occur exactly once.
EDITS = []
def E(old, new):
    EDITS.append((old, new))

E("""Module M3 of the cc-gpu-machine-model suite (crate `gpu_mm_simt`, theory `GpuSimt.antt`), built on
2026-12-27 by agent `cc-opus55-gpu-mm-m3` on geth.
""", """Module M3 of the cc-gpu-machine-model suite (crate `gpu_mm_simt`, theory `GpuSimt.antt`), built on
2026-12-27 by agent `cc-opus55-gpu-mm-m3` on geth. Revised on the same day by agent
`cc-opus55-gpu-mm-f3` after an independent verification (see *Independent verification (2026-12-27)*
and *Changes after review* near the end). The theory, the crate files, `receipts/`, `runs/` and
`mutants/` are unchanged byte for byte; everything added since is in `extras/` and `receipts/v2/`.
""")

E("""* **Issue-count model** `cost s active R`: an `Assign` costs one issue if any of the 32 lanes is
  active; a branch costs one issue plus `then` under the taken lanes plus `else` under the not-taken
  lanes; a loop costs one issue per test plus its body under the continuing lanes.""",
"""* **Issue-count model** `cost s active R`: an `Assign` costs one issue if some lane below 32 is
  active (`issue active = cond (any_below 32 active) 1 0`) and nothing otherwise; a branch costs one
  such issue plus `then` under the taken lanes plus `else` under the not-taken lanes; a loop costs one
  such issue per test plus its body under the continuing lanes. Lanes 32 and above are free in this
  model (see Limits).""")

E("""## Theorems (`GpuSimt.antt`, all `pub`, checked with no hole, axiom or postulate)

Numbers refer to the task's required list. `R : ℕ → (ℕ → ℕ)` is a warp state, `active` a lane set.
""", """## Theorems (`GpuSimt.antt`, all `pub`, checked with no hole, axiom or postulate)

Numbers refer to the task's required list. `R : ℕ → (ℕ → ℕ)` is a warp state, `active` a lane set.
Each plain-English sentence carries the hypotheses of its AnTT statement. Theorems marked *(extras)*
were added after the review in `extras/review/src/SimtReview.antt`, a separate module that imports
the theory unchanged (its copy `extras/review/src/GpuSimt.antt` is byte-identical to `GpuSimt.antt`;
`receipts/v2/review_theory_sha256.txt`).
""")

E("""* `simt_refines_threads_sched`: the same for **every scheduler** `sch` of divergent branches.""",
"""* `simt_refines_threads_sched`: the same for **every scheduler**
  `sch : Expr → (ℕ → Bool) → (ℕ → ℕ → ℕ) → Bool`, which picks at each `If` which side runs first,
  from the condition, the active set and the warp state at that branch (it sees no history or
  program position; see Limits).""")

E("""* `lane_independent`: lane l's result depends only on `active l` and `R l`.
* `split_warp_independent`: for disjoint lane sets A and B, running a statement under A and then,
  on the result, under B gives every lane what running it once under A ∪ B gives;
  `split_warp_order_irrelevant`: B-then-A equals A-then-B.
* `groups_run_like_warp`: for any list of pairwise disjoint lane groups (`groups_disjoint`), for
  example one lane per group, running the statement group after group (`run_groups`) gives every
  lane what one SIMT execution under their union (`groups_union`) gives.""",
"""* `lane_independent`: if `active l ≡ active2 l` and `R l ≡ R2 l`, then
  `wexec s active R l ≡ wexec s active2 R2 l`: lane l's result depends only on its own membership
  and its own registers.
* `split_warp_independent`: if A and B are disjoint (`(A l && B l) ≡ false` for every lane l),
  running a statement under A and then, on the result, under B gives every lane what running it
  once under A ∪ B gives; `split_warp_order_irrelevant`: under the same disjointness hypothesis,
  B-then-A equals A-then-B. Without that hypothesis the statement is false:
  `split_warp_needs_disjointness` *(extras)* refutes it with a counterexample.
* `groups_run_like_warp`: for any list of lane groups that is pairwise disjoint (`groups_disjoint`:
  each group is disjoint from the union of the groups after it), running the statement group after
  group (`run_groups`) gives every lane what one SIMT execution under their union (`groups_union`)
  gives. One lane per group is an instance, but no corollary builds those singleton groups.""")

E("""* `uniform_branch_then` / `uniform_branch_else`: if every active lane's condition holds (fails),
  `wexec (If e s t) active R l ≡ wexec s active R l` (`≡ wexec t active R l`) for every lane;
  `uniform_branch_then_warp` / `uniform_branch_else_warp`: the same as warp-state equations.
* `uniform_then_no_divergence` / `uniform_else_no_divergence`: in a uniform branch the other side's
  lane set is empty; `uniform_then_else_side_noop`: that side then leaves any warp state unchanged.
* `loop_exits_when_no_lane_continues`: if no active lane's loop condition holds, the loop leaves
  the warp state unchanged.""",
"""* `uniform_branch_then` / `uniform_branch_else`: if every active lane's condition holds (fails), that
  is `active l ≡ true → nz (eval e l (R l)) ≡ true` (`≡ false`) for every lane l, then
  `wexec (If e s t) active R l ≡ wexec s active R l` (`≡ wexec t active R l`) for every lane;
  `uniform_branch_then_warp` / `uniform_branch_else_warp`: the same as warp-state equations. Without
  the uniformity hypothesis the statement is false: `uniform_branch_then_needs_uniformity` *(extras)*.
* `uniform_then_no_divergence` / `uniform_else_no_divergence`: under the same hypothesis, the other
  side's lane set is empty at every lane.
* `uniform_then_else_side_noop`: in a uniform-then branch, the `else` side, run under the not-taken
  set, leaves any warp state unchanged. `uniform_else_then_side_noop` *(extras, added after review)*:
  in a uniform-else branch, the `then` side, run under the taken set, leaves any warp state
  unchanged. Before the review only the uniform-then direction was a theorem.
* `loop_exits_when_no_lane_continues`: if no active lane's loop condition holds in `R`, then
  `wexec (While f e s) active R l ≡ R l` for every lane. It is a statement about the final state: the
  model loop still runs out its fuel with an empty lane set.""")

E("""* Word statements: `taken_not_taken_disjoint` (taken & not_taken = 0, every a, c),
  `taken_not_taken_cover` (taken | not_taken = active for active < 2^32),
  `reconverge_taken_not_taken`, `taken_within_active` (taken & active = taken),
  `not_taken_within_active`, `loop_continue_within_active`.""",
"""* Word statements: `taken_not_taken_disjoint` (taken & not_taken = 0, every a, c),
  `taken_not_taken_cover` (taken | not_taken = a, for a < 2^32; false without that bound:
  `cover_needs_bound` *(extras)*), `reconverge_taken_not_taken` (reconverge(taken, not_taken) = a, for
  a < 2^32), `taken_within_active` (taken & a = taken, every a, c), `not_taken_within_active` and
  `loop_continue_within_active` (likewise, every a, c).""")

E("""* Hardware forms (32-bit operands): `taken_word_hw` (= `a & c`), `not_taken_word_hw`
  (= `a & (2^32 - 1 - c)`, i.e. `a & ~c`), `reconverge_word_hw` (= `a | b`),
  `loop_continue_word_hw` (= `a & c`), `any_active_word_hw` (= `m != 0`), `any_active_zero`,
  `any_active_nonzero`.""",
"""* Hardware forms, for 32-bit operands (every argument < 2^32): `taken_word_hw` (= `a & c`),
  `not_taken_word_hw` (= `a & (2^32 - 1 - c)`, i.e. `a & ~c`), `reconverge_word_hw` (= `a | b`),
  `loop_continue_word_hw` (= `a & c`), `any_active_word_hw` (= `m != 0`); `any_active_zero`
  (`any_active_word 0 = 0`) and `any_active_nonzero` (`= 1` for m < 2^32 with m ≠ 0).
* The bit statements are close to definitional, since the words are defined as `mask_of` of the
  lane predicates, but they rest on the real lemma `mask_bits_bit`.""")

E("""* Bridge to the warp semantics: `taken_word_model`, `not_taken_word_model`,
  `loop_continue_word_model` (the oracle's word of the 32-lane masks is the mask of the model's
  `taken_set` / `not_taken_set` / loop continuation set), `reconverge_word_model` (the union of the
  two sides' masks is the original mask), `any_active_word_model`. Supporting lemmas:
  `mask_bits_bit`, `mask_bits_lt`, `lane_bit_mask_of`, `lane_bit_mask_of_high`, `mask_of_ext`,
  `mask_of_bits`, `word_eq_of_bits`, and `*_lt` bounds.""",
"""* Bridge to the warp semantics, on lanes 0..31 only (`mask_of` builds a 32-bit word and drops every
  lane from 32 on): `taken_word_model`, `not_taken_word_model`, `loop_continue_word_model` (the
  oracle's word of `mask_of active` and the condition ballot `mask_of (cond_ballot e R)` is the mask
  of the model's `taken_set` / `not_taken_set` / loop continuation set), `reconverge_word_model` (the
  union of the two sides' masks is `mask_of active`), `any_active_word_model`
  (`any_active_word (mask_of p)` is 1 exactly when some lane below 32 is in p). Supporting lemmas:
  `mask_bits_bit`, `mask_bits_lt`, `lane_bit_mask_of` (for l < 32), `lane_bit_mask_of_high` (for
  l ≥ 32), `mask_of_ext` (sets that agree on lanes below 32), `mask_of_bits` (a < 2^32),
  `word_eq_of_bits` (two words below 2^32 with the same bits 0..31), and `*_lt` bounds.""")
