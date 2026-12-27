# M3: SIMT execution: divergence and reconvergence refine per-thread semantics

Module M3 of the cc-gpu-machine-model suite (crate `gpu_mm_simt`, theory `GpuSimt.antt`), built on
2026-12-27 by agent `cc-opus55-gpu-mm-m3` on geth. Revised on the same day by agent
`cc-opus55-gpu-mm-f3` after an independent verification (see *Independent verification (2026-12-27)*
and *Changes after review* near the end). The theory, the crate files, `receipts/`, `runs/` and
`mutants/` are unchanged byte for byte; everything added since is in `extras/` and `receipts/v2/`.

**What this is.** A precise, specification-level machine model of how one warp executes structured,
divergent control flow in the PTX/SIMT programming model as run on Turing sm_75 (GTX 1650 /
GTX 1660 SUPER). It comes with machine-checked theorems in AnTT, a C-ABI oracle written in Rattle
whose `ensures` clauses are proved against the model, deliberately wrong variants that the checkers
refuse, and a native test of the compiled oracle against independent Python references.

**What this is not.** It is not a proof about NVIDIA's hardware design: the RTL is proprietary and
not available. Nothing here has been compared with silicon yet; that is a later, separate step
(the demo program below is written out so the silicon harness can mirror it).

## The model (`GpuSimt.antt`)

* **Expressions** `Const n | Reg r | LaneId | Add | Sub | Mul | And | Xor | Lt | Eq`. Every value is
  a 32-bit word: `eval` wraps every result mod 2^32 (`w32`), `Sub` is `w32 (a + (2^32 - b))`,
  `And`/`Xor` are the bitwise operations, `Lt` (unsigned) and `Eq` give 1 or 0.
* **Statements** `Skip | Assign r e | Seq s t | If e s t | While fuel e s`; a condition holds when
  its value is nonzero (`nz`); `While` runs at most `fuel` iterations (recursion on the fuel).
* **Thread semantics** `exec s lane regs`, with `regs : ℕ → ℕ`.
* **Warp semantics** `wexec s active R`, with `active : ℕ → Bool` (the active lanes) and
  `R : ℕ → (ℕ → ℕ)` (lane ↦ register file):
  * `Assign` writes only active lanes;
  * `If e s t` splits the active set, using the state before the branch, into
    `taken_set = active ∧ cond ≠ 0` and `not_taken_set = active ∧ cond = 0`, runs `then` under the
    taken lanes and then `else` under the not-taken lanes on the result (serialized), and the
    statement after the branch runs under the original set again (reconvergence: `Seq` passes
    `active` on);
  * `While` runs the body under the lanes whose condition holds, iterates with that shrinking set
    (a lane that left never re-enters), and the caller's set is restored after the loop.
* **Scheduled warp semantics** `wexec_sched sch`: the same, except that a scheduler
  `sch : Expr → (ℕ → Bool) → (ℕ → ℕ → ℕ) → Bool` chooses at every `If` which side runs first; it may
  depend on the branch condition, the active set and the whole warp state at that branch. `wexec_else_first`
  is the schedule that always runs `else` first.
* **32-lane mask words.** Bit l of a word is lane l: `lane_bit m l = test_bit m l`, which is
  `(m / 2^l) % 2 = 1`. `mask_of p` is the word whose bit l is `p l` for l < 32. The oracle's words
  `taken_word`, `not_taken_word`, `reconverge_word`, `loop_continue_word` and `any_active_word` are
  defined from the lane-set operations (`mask_of (λ l. lane_bit a l && lane_bit c l)`, ...), not
  from the hardware bit operations; theorems then show they equal those operations.
* **Issue-count model** `cost s active R`: an `Assign` costs one issue if some lane below 32 is
  active (`issue active = cond (any_below 32 active) 1 0`) and nothing otherwise; a branch costs one
  such issue plus `then` under the taken lanes plus `else` under the not-taken lanes; a loop costs one
  such issue per test plus its body under the continuing lanes. Lanes 32 and above are free in this
  model (see Limits).

## Status at a glance

| check | result | receipt |
|---|---|---|
| theory `GpuSimt.antt`, standalone, fresh cache, then `antt-core --kernel both` | 174 declarations admitted, 0 rejected, 0 holes; 6142 kernel items checked by both kernels; `ANTT_CORE_DUAL_RC=0` | `receipts/dual_kernel.txt` |
| crate `gpu_mm_simt`, every stage (bodies, object, imports, theorem, typing, verdict `-O3 --no-fallback`) | status `passed`, forbidden-token scan empty | `runs/final/build_receipt.json` |
| mutants | 18 of 18 REJECTED, target refused in 18 (for m11, m12, m15 and m17 through the refusal site; see *Mutants* on how strong each refusal is), confirming counterexample for all 7 crate mutants | `receipts/mutants.json` |
| native test (`python3 -I`) | 5,349,302 cases, 0 mismatches; 4,000 warp simulations, 0 lane mismatches | `receipts/native_test.json` |
| review lemmas `extras/review` (7 new `pub` theorems and 6 helper lemmas over the unchanged theory), fresh cache, then `antt-core --kernel both` | `SimtReview.antt`: 13 declarations admitted, 0 rejected, 0 holes (187 in the library, the theory's 174 included); 6,181 kernel items checked by both kernels in 52 modules; `ANTT_CORE_DUAL_RC=0` | `receipts/v2/review_check.txt`, `receipts/v2/review_dual_kernel.txt` |
| review mutants (`extras/review-mutants`) | 17 of 17 REJECTED | `receipts/v2/extras_mutants.json` |
| adapted crate mutants m11a, m12a, m15a, m17a (`extras/crate-mutants-adapted`) | 4 of 4 REJECTED, each at the false equation | `receipts/v2/crate_mutants_adapted.json` |
| independent verification (another agent) | rebuild byte-identical, dual kernel passed, 10 of 10 extra mutants rejected, native re-test 0 mismatches | `verify/` (section below) |

## Theorems (`GpuSimt.antt`, all `pub`, checked with no hole, axiom or postulate)

Numbers refer to the task's required list. `R : ℕ → (ℕ → ℕ)` is a warp state, `active` a lane set.
Each plain-English sentence carries the hypotheses of its AnTT statement. Theorems marked *(extras)*
were added after the review in `extras/review/src/SimtReview.antt`, a separate module that imports
the theory unchanged (its copy `extras/review/src/GpuSimt.antt` is byte-identical to `GpuSimt.antt`;
`receipts/v2/review_theory_sha256.txt`).

**(1) SIMT refines threads (main result).**
* `simt_refines_threads : wexec s active R l ≡ cond (active l) (exec s l (R l)) (R l)` for every
  statement `s`, active set, warp state and lane `l`: an active lane ends with exactly the registers
  its own thread computes; an inactive lane keeps its registers. Proof by induction on `s`; the
  `While` case is `loop_refines`, by induction on the fuel, generalized over the active set and state.
* `simt_refines_threads_warp`: the same as one equation of warp states (with `fun_ext`).
* `simt_refines_threads_sched`: the same for **every scheduler**
  `sch : Expr → (ℕ → Bool) → (ℕ → ℕ → ℕ) → Bool`, which picks at each `If` which side runs first,
  from the condition, the active set and the warp state at that branch (it sees no history or
  program position; see Limits).
* `active_lane_is_thread`: `active l ≡ true → wexec s active R l ≡ exec s l (R l)`.

**(2) Branch order is irrelevant.**
* `branch_order_irrelevant : wexec_else_first s active R l ≡ wexec s active R l` (else-first at every
  branch gives every lane the same registers), a corollary of `simt_refines_threads` and
  `simt_refines_threads_sched`.
* `schedule_irrelevant`: any two schedulers give every lane the same registers;
  `wexec_is_then_first`: `wexec` is the then-first schedule.

**Lanes do not interact (independent thread scheduling, at statement granularity).**
* `lane_independent`: if `active l ≡ active2 l` and `R l ≡ R2 l`, then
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
  gives. One lane per group is an instance, but no corollary builds those singleton groups.

**(3) Uniform branches (no divergence) and loops.**
* `uniform_branch_then` / `uniform_branch_else`: if every active lane's condition holds (fails), that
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
  model loop still runs out its fuel with an empty lane set.

**(4) Inactive lanes are untouched.**
* `inactive_untouched : active l ≡ false → wexec s active R l ≡ R l` for every statement
  (`inactive_untouched_sched` for every scheduler); `empty_mask_noop`: with no lane active a statement
  does nothing.

**The split itself (lane sets).** `split_disjoint` (taken ∧ not-taken = false),
`split_reconverges` (taken ∨ not-taken = active, the reconvergence identity), `taken_within`,
`not_taken_within` (both lie within the active set).

**(5) Mask algebra on 32-bit words (used by the oracle).**
* Bit statements, every lane l < 32: `taken_word_bit` (bit l of `taken_word a c` is
  `bit l of a ∧ bit l of c`), `not_taken_word_bit` (`∧ ¬ bit l of c`), `reconverge_word_bit`,
  `loop_continue_word_bit`, `taken_not_taken_bit_disjoint`, `taken_not_taken_bit_cover`,
  `taken_bit_within`, `not_taken_bit_within`, `loop_continue_bit_within`.
* Word statements: `taken_not_taken_disjoint` (taken & not_taken = 0, every a, c),
  `taken_not_taken_cover` (taken | not_taken = a, for a < 2^32; false without that bound:
  `cover_needs_bound` *(extras)*), `reconverge_taken_not_taken` (reconverge(taken, not_taken) = a, for
  a < 2^32), `taken_within_active` (taken & a = taken, every a, c), `not_taken_within_active` and
  `loop_continue_within_active` (likewise, every a, c).
* Hardware forms, for 32-bit operands (every argument < 2^32): `taken_word_hw` (= `a & c`),
  `not_taken_word_hw` (= `a & (2^32 - 1 - c)`, i.e. `a & ~c`), `reconverge_word_hw` (= `a | b`),
  `loop_continue_word_hw` (= `a & c`), `any_active_word_hw` (= `m != 0`); `any_active_zero`
  (`any_active_word 0 = 0`) and `any_active_nonzero` (`= 1` for m < 2^32 with m ≠ 0).
* The bit statements are close to definitional, since the words are defined as `mask_of` of the
  lane predicates, but they rest on the real lemma `mask_bits_bit`.
* Bridge to the warp semantics, on lanes 0..31 only (`mask_of` builds a 32-bit word and drops every
  lane from 32 on): `taken_word_model`, `not_taken_word_model`, `loop_continue_word_model` (the
  oracle's word of `mask_of active` and the condition ballot `mask_of (cond_ballot e R)` is the mask
  of the model's `taken_set` / `not_taken_set` / loop continuation set), `reconverge_word_model` (the
  union of the two sides' masks is `mask_of active`), `any_active_word_model`
  (`any_active_word (mask_of p)` is 1 exactly when some lane below 32 is in p). Supporting lemmas:
  `mask_bits_bit`, `mask_bits_lt`, `lane_bit_mask_of` (for l < 32), `lane_bit_mask_of_high` (for
  l ≥ 32), `mask_of_ext` (sets that agree on lanes below 32), `mask_of_bits` (a < 2^32),
  `word_eq_of_bits` (two words below 2^32 with the same bits 0..31), and `*_lt` bounds.

**(6) Issue-count model.** `issue active` is 1 if some lane below 32 is active and 0 otherwise; lanes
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
  bound needs the cost equations of `Assign`, `Seq` and `While`, which only the theory file can give.

**The demo program.** `demo_exec_closed` (for lane < 2^32 and x < 2^32, its thread semantics equals 8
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
* a = 2^32, c = 0: the union of two words below 2^32 is below 2^32, so it cannot equal a.

**The review project** *(extras)*. `extras/review/src/SimtReview.antt` holds 7 `pub` theorems
(`uniform_else_then_side_noop`, `issue_busy`, `branch_cost_splits`, `divergent_branch_cost_both_sides`,
`uniform_branch_then_needs_uniformity`, `split_warp_needs_disjointness`, `cover_needs_bound`) and 6
private helper lemmas (`cond_one_true`, `any_below_of_lane`, `and_true_r`, `and_not_true_r`,
`and_false_l_of_r`, `not_taken_after_then`). It imports the theory as the sibling module
`gpumodel.GpuSimt` (the byte copy) and can use only what the theory makes visible: `abbrev pub`
definitions compute there, while plain `pub` ones (`cost`, `any_below`, `taken_word`, `run_groups`,
...) are opaque and known only through the theory's exported lemmas. Every `pub` theorem has at least
two deliberately wrong variants that the checker refuses (see *Mutants*).

## The oracle (`simt.rt`, crate `gpu_mm_simt`)

C-ABI exports in `runs/final/gpu_mm_simt_proved.so` (scalar `u32` arguments and results). Each
`ensures` clause gives the result exactly, as a function of the theory; the Rattle theorem, typing
and verdict stages check the code against it for every `u32` input.

| export | contract | body |
|---|---|---|
| `gpu_mm_simt_taken(active, cnd)` | `result ≡ taken_word active cnd` | `active & cnd` |
| `gpu_mm_simt_not_taken(active, cnd)` | `result ≡ not_taken_word active cnd` | `active & !cnd` |
| `gpu_mm_simt_reconverge(a, b)` | `result ≡ reconverge_word a b` | `a \| b` |
| `gpu_mm_simt_loop_continue(active, cnd)` | `result ≡ loop_continue_word active cnd` | `active & cnd` |
| `gpu_mm_simt_any_active(mask)` | `result ≡ any_active_word mask` | `if mask != 0 { 1 } else { 0 }` |
| `gpu_mm_simt_demo(lane, x)` | `result ≡ demo_exec lane x` | 1 branch + 8 guarded loop steps |

`cnd` is the warp's condition word (bit l = lane l's condition holds, e.g. a ballot of it). The
contract functions are defined from the model's lane sets. Composing an export's contract with
`taken_word_model` (or `not_taken_word_model`, `loop_continue_word_model`) shows that, given
`mask_of active` and the ballot word `mask_of (cond_ballot e R)`, the proved code returns the 32-lane
mask of `wexec`'s `taken_set` (`not_taken_set`, loop continuation set). That takes two facts; no
single theorem states it.
`demo_exec lane x` is `exec demo_prog lane (demo_init x)` read at register r1; the proof chains the
helper contracts (`demo_init_impl`, `demo_body_impl`, `demo_step_impl`) with `demo_exec_unrolled`.

### The demo program, for the silicon harness

Registers start at 0 except r0 = x; the result is r1; all arithmetic is on 32-bit unsigned words
(add/sub/mul wrap, compares unsigned). As C / CUDA, with `lane` = `%laneid` and `x` the lane's input:

```c
unsigned r1, r2 = 0;
if ((lane & 1u) == 0u) r1 = x + lane; else r1 = x ^ 0x5A5A5A5Au;
for (int fuel = 0; fuel < 8; ++fuel) {            /* While 8 (r2 < (lane & 7)) */
    if (!(r2 < (lane & 7u))) break;
    if ((r1 & 1u) == 1u) r1 = r1 * 3u + 1u; else r1 = r1 - r2;
    r2 = r2 + 1u;
}
/* expected: r1 == gpu_mm_simt_demo(lane, x) */
```

Since `lane & 7 ≤ 7`, the fuel never binds, so a plain `while (r2 < (lane & 7u))` is the same
program. In the theory (`demo_prog`):

```
Seq (If (Eq (And LaneId (Const 1)) (Const 0))
        (Assign 1 (Add (Reg 0) LaneId))
        (Assign 1 (Xor (Reg 0) (Const 1515870810))))
    (While 8 (Lt (Reg 2) (And LaneId (Const 7)))
        (Seq (If (Eq (And (Reg 1) (Const 1)) (Const 1))
                 (Assign 1 (Add (Mul (Reg 1) (Const 3)) (Const 1)))
                 (Assign 1 (Sub (Reg 1) (Reg 2))))
             (Assign 2 (Add (Reg 2) (Const 1)))))
```

The warp diverges three ways: even and odd lanes take different sides of the first branch, the trip
count `lane & 7` differs per lane (the loop mask shrinks lane by lane), and the inner branch depends
on data. `demo_warp_lane` says that each active lane l, started from `demo_init (X k)` in every lane k,
still ends with `demo_exec l (X l)` in r1; the export's contract equates that with
`gpu_mm_simt_demo(l, X l)` for 32-bit arguments (two facts).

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
silicon check stays the per-lane comparison of the demo program with `gpu_mm_simt_demo`.

## Proved versus tested

* **Proved in AnTT** (machine-checked, no hole, axiom or postulate; checked by `antt` and again,
  from a fresh cache, by the independent `antt-core` with both kernels): every theorem above. They
  are statements about the model.
* **Trusted base of the AnTT proofs.** Both AnTT kernels accept answers from the native ℕ extension:
  the project file sets `"native-extensions": ["nat"]`, and `antt-core` runs with
  `--allow-native-ext nat`. In `receipts/dual_kernel.txt`, `antt check` reports that native code
  answered in the checks of 939 kernel items, and `antt-core --kernel both` reports that 1,258 of the
  6,142 items it checked took an answer from native code. For the review lemmas,
  `receipts/v2/review_check.txt` reports 951 kernel items and
  `receipts/v2/review_dual_kernel.txt` reports 1,278 of 6,181 items. Those answers are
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
  17 of 17 review mutants (`receipts/v2/extras_mutants.json`) and 4 of 4
  adapted crate mutants (`receipts/v2/crate_mutants_adapted.json`). The independent verifier's own
  10 of 10 mutants are in `verify/mutants/`.
* **Not done here:** any comparison with real sm_75 silicon (the separate silicon step).

## Limits (what the model leaves out)

* **Specification level.** This is the PTX/SIMT programming-model view of one warp. It is not
  NVIDIA's RTL, not the SASS-level mechanism (BSSY/BSYNC convergence barriers, WARPSYNC, the
  per-thread program counters and convergence optimizer of Volta and Turing), and has no timing.
* **Structured control flow only:** no `bra` to arbitrary labels, no break/continue/early return,
  no `exit` of some lanes, no indirect branches, calls or traps.
* **Registers only.** No memory (shared, global, local), atomics, barriers (`bar.sync`), fences, or
  warp collectives (`shfl`, `vote`, `ballot`, `match`, `redux`). Warp collectives inside divergent
  code are out of scope here; M2 covers collectives on converged warps. Lanes interact only through
  memory, which this module does not model, which is why independent thread scheduling does not
  change per-lane results here. What is proved about scheduling: every choice of which side of each
  divergent branch runs first (state-dependent choices included: the scheduler sees the condition,
  the active set and the warp state at that branch, but no history or program position) gives the
  same per-lane results, and so does running the warp as two disjoint lane groups one after the
  other in either order, or as any finite sequence of pairwise disjoint groups (one lane at a time is
  an instance, though no corollary builds those singleton groups). Finer
  interleavings (switching between paths in the middle of a side, or between groups in the middle
  of a statement) are not modeled as such.
* **Loops are fuel-bounded.** The warp loop keeps iterating with an empty lane set until the fuel
  runs out, which changes nothing (`loop_exits_when_no_lane_continues`); hardware leaves the loop as
  soon as no lane continues. The issue-count model charges nothing for such idle iterations
  (`cost_idle`).
* **Lanes.** Active sets range over all naturals; the 32-bit mask words cover lanes 0..31, and the
  bridge theorems relate the two on lanes below 32. `LaneId` is taken mod 2^32: the demo export
  accepts any `u32` lane, but hardware lanes are 0..31.
* **Values.** 32-bit unsigned words only: no signed compare, shifts, division, floating point or
  64-bit values. The model does not say whether a compiler turns a CUDA `if` into a branch or into
  predication; at the PTX/SIMT level both give the same per-lane results, which is what the
  theorems are about.
* **Cost.** The issue-count model counts warp-instruction issues, not cycles: no latency, dual
  issue, scoreboard or reconvergence overhead. It also treats lanes 32 and above as free: `issue`
  counts only lanes 0..31 (`any_below 32`), while `wexec` acts on every lane in ℕ, so a statement
  whose active set holds only lanes 32 and above changes those lanes' registers but costs 0
  (`cost_idle`'s hypothesis, `any_below 32 active ≡ false`, is exactly this case). The cost theorems
  say nothing about such lanes.
* **Trust.** The two AnTT kernels, including the answers both accept from the native ℕ extension
  (`native-extensions: nat`; the counts are under *Proved versus tested*); the pinned Rattle
  compiler build and the core-library contracts it uses; and for the `.so` the native backend, the
  linker and libc. The verdict itself says "No theorem covers the executable.", so the `.so` is
  tested, not proved: the native test covers it empirically only. The verdict's `.axioms` file
  carries the driver's standard sentence about `main` and lists no axiom. Nothing here ran on a GPU.

## Prior art and how this relates

* `origin/experiments/gpu-execution-proof` (Rattle repository): a fixed-program PTX CTA model
  (a sum4 kernel, epoch-tagged shared memory, a 5-stage `shfl.down`, a 1D grid bijection). It proves
  facts about fixed programs and has no general divergence/reconvergence semantics; this module
  proves the warp-to-thread refinement for every structured program of its language.
* OpenRattle's Lean `ptx-model` (`remotes/private/experiments/native-windows/open-rattle`): an
  executable model of a PTX-like subset with sequential thread execution, CTA barrier phases and
  barrier-divergence detection, without a theorem that masked warp execution refines per-thread
  execution.
* Dot's `simt-generation-trace` (c4167f29ca01610fe790ba0fc554e400915f8ce5) and
  `warp-collective-agreement` (ee9c4f621ed43a970489bfb2df0470f793d1e99b): barrier-generation traces
  under arbitrary per-event active predicates, and whole-warp collective agreement. They cover
  synchronization and collectives; this module covers register-only structured divergence and
  reconvergence. The two meet exactly where this module stops (collectives inside divergent code).
* This suite's `shared/CONVENTIONS.md`: 32-bit words as ℕ mod 2^32, bit k of x is (x / 2^k) % 2,
  lanes 0..31, export names `gpu_mm_<module>_<name>`.

## Reproduce

```sh
W=/mnt/geth-vol1/cc-gpu-machine-model-20261227; M=$W/m3-simt
$W/tools/antt_check.sh --fresh --dual $M/antt $M/GpuSimt.antt > $M/receipts/dual_kernel.txt 2>&1
python3 $W/tools/build_crate.py $M $M/runs/NEW_DIR           # runs/final was built this way
python3 $M/mutants.py $M/receipts/mutants.json                # 18 mutants, every one REJECTED
python3 -I $M/test_native.py $M/runs/final/gpu_mm_simt_proved.so $M/receipts/native_test.json
# added after review (each check goes through tools/gate.sh)
$M/extras/review/make_receipts.sh          # receipts/v2/review_theory_sha256.txt, review_check.txt, review_dual_kernel.txt
python3 -I $M/extras/review-mutants/run_mutants.py prepare
$W/tools/gate.sh antt python3 -I $M/extras/review-mutants/run_mutants.py run $M/receipts/v2/extras_mutants.json
python3 -I $M/extras/crate-mutants-adapted/run_crate_mutants.py prepare
python3 -I $M/extras/crate-mutants-adapted/run_crate_mutants.py run $M/receipts/v2/crate_mutants_adapted.json
```

History: `runs/r01`..`runs/r05` are theorem-stage iterations, `runs/r06` a first full build.
`runs/r07-superseded-final` is the first final build, made before `lane_independent`,
`split_warp_independent`, `split_warp_order_irrelevant` and `loop_exits_when_no_lane_continues` were
added; `runs/r08-superseded-final` the second, made before `groups_run_like_warp` was added. Both
were renamed, not removed, and their libraries have the same hash as the final one (the theory
changes added theorems only; the code did not change). `runs/final` is the final build of the
files listed below. The AnTT caches of earlier mutant checks were overwritten with empty
files to keep the folder under its 200 MB cap (`mutants/CACHES_EMPTIED.txt`); their logs are kept.

## Native test detail (`receipts/native_test.json`)

| export | cases | mismatches |
|---|---|---|
| `gpu_mm_simt_taken` | 1,010,404 | 0 |
| `gpu_mm_simt_not_taken` | 1,010,404 | 0 |
| `gpu_mm_simt_reconverge` | 1,010,404 | 0 |
| `gpu_mm_simt_loop_continue` | 1,010,404 | 0 |
| `gpu_mm_simt_any_active` | 1,000,102 | 0 |
| `gpu_mm_simt_demo` | 307,584 | 0 |

Mask exports: all 10,404 pairs of 102 edge masks (0, all ones, single lanes, all-but-one, prefixes,
alternating, ...), and for `gpu_mm_simt_any_active` the 102 edge masks themselves, are checked against the
per-lane set reference only. The 1,000,000 random pairs from four distributions are checked against two
references: the per-lane set formulation, vectorized lane by lane, and plain PTX `and`/`not`/`or`/`setp.ne`
operators (they disagree with each other 0 times on those pairs). The mask algebra (taken & not_taken = 0,
taken | not_taken = active, both within active) is checked on the native results of the 10^6 random pairs
only (0 violations). So the operator reference and the algebra check do not run on the edge pairs. Demo
export: every lane 0..31 with 3,212 inputs, and 512 edge or random lanes (≥ 32 included) with 400 inputs,
against an AST interpreter and a C-like rendering of the program text (0 disagreements between the two).
Warp simulation: 2,000 random active masks (a third of them full) with random per-lane inputs, each run
then-first and else-first (4,000 runs) by a 32-lane masked simulator; each lane's r1 is compared with the
export for active lanes and with the unchanged register for inactive lanes (0 mismatches).

## Mutants (`receipts/mutants.json`, written by `mutants.py`)

| id | kind | wrong variant | target | verdict |
|---|---|---|---|---|
| m01 | theory | wrong split: the else side runs under the taken lanes | `simt_refines_threads` | REJECTED (exit 1) |
| m02 | theory | Assign writes inactive lanes too (the active mask is ignored) | `simt_refines_threads` | REJECTED (exit 1) |
| m03 | theory | the then side's writes are lost: the else side starts from the pre-branch state | `simt_refines_threads` | REJECTED (exit 1) |
| m04 | theory | off-by-one fuel: a thread runs one more loop iteration than the warp | `simt_refines_threads` | REJECTED (exit 1) |
| m05 | theory | wrong 32-bit Sub semantics (adds); the demo program's closed form must fail | `demo_body_r1_eq` | REJECTED (exit 1) |
| m06 | theory | off-by-one lane count: the mask word holds 31 lanes (proofs adapted to 31) | `lane_bit_mask_of` | REJECTED (exit 1) |
| m07 | theory | the not-taken word drops the complement of the condition (proofs adapted) | `not_taken_word_bit` | REJECTED (exit 1) |
| m08 | theory | dropped hypothesis a < 2^32 of the cover theorem; its use in the proof is replaced by a naive `omega`, which prints the counterexample a = 4294967296 (the weakened statement is also proved false: `cover_needs_bound`, extras) | `taken_not_taken_cover` | REJECTED (exit 1) |
| m09 | theory | dropped uniformity hypothesis of uniform_branch_then; the hypothesis is replaced by a naive `refl`, so the refusal (a `refl` type mismatch) shows only that this naive proof fails (the weakened statement is proved false separately: `uniform_branch_then_needs_uniformity`, extras) | `uniform_branch_then` | REJECTED (exit 1) |
| m10 | theory | the loop body runs under the whole active set, not the lanes whose condition holds | `loop_refines` | REJECTED (exit 1) |
| m11 | crate | gpu_mm_simt_not_taken body computes the taken lanes; refused at the hand-written proof term in `Lib.antt` (adapted variant: m11a) | `gpu_mm_simt_not_taken` | REJECTED (exit 1) |
| m12 | crate | gpu_mm_simt_any_active inverted (idle reported active, active reported idle); refused at the hand-written proof term in `Lib.antt` (adapted variant: m12a) | `gpu_mm_simt_any_active` | REJECTED (exit 1) |
| m13 | crate | demo loop guard off by one (<= instead of <) | `demo_step_impl` | REJECTED (exit 1) |
| m14 | crate | demo loop body computes 3*r1 + 2 | `demo_body_impl` | REJECTED (exit 1) |
| m15 | crate | gpu_mm_simt_reconverge body intersects instead of joining; refused at the hand-written proof term in `Lib.antt` (adapted variant: m15a) | `gpu_mm_simt_reconverge` | REJECTED (exit 1) |
| m16 | crate | demo first branch xors the wrong constant | `demo_init_impl` | REJECTED (exit 1) |
| m17 | crate | demo export repeats loop step 6 as its last step (an extra iteration when lane & 7 = 7); refused at the hand-written proof term in `Lib.antt` (adapted variant: m17a) | `gpu_mm_simt_demo` | REJECTED (exit 1) |
| m18 | theory | dropped disjointness of the two lane groups (a lane in both would run the statement twice); the hypothesis is replaced by a naive `refl`, so the refusal shows only that this naive proof fails (the weakened statement is proved false separately: `split_warp_needs_disjointness`, extras) | `split_warp_independent` | REJECTED (exit 1) |

Theory mutants are checked with `tools/antt_check.sh` on a copy under `mutants/mNN/`; crate mutants with the
theorem stage (`tools/build_crate.py --upto theorem`). The receipt records each edit, command, exit code, first
error line, the refused declarations, and for crate mutants the counterexample input.

**How strong each refusal is** (found by the independent verification):
* m08, m09 and m18 drop a hypothesis and replace its use with a naive `omega` or `refl`. m08's `omega`
  prints the counterexample a = 4294967296. For m09 and m18 the refusal is a `refl` type mismatch, so it
  shows only that the naive proof fails, not that the weakened statement is false. All three weakened
  statements are now proved false in `extras/review` (`cover_needs_bound`,
  `uniform_branch_then_needs_uniformity`, `split_warp_needs_disjointness`), each by a concrete
  counterexample that the checker evaluates.
* m11, m12, m15 and m17 are refused at the hand-written proof term in `Lib.antt` (a type mismatch; their
  `refused_declarations` lists are empty), not by a tactic on the false equation. Their counterexamples
  still show that the bodies are wrong, so 18 of 18 stands. The adapted variants below keep each wrong body
  and replace that export's proof with an honest best attempt, so that the refusal lands on the false
  equation.

### Adapted crate mutants (`extras/crate-mutants-adapted/`, `receipts/v2/crate_mutants_adapted.json`)

4 of 4 REJECTED at the theorem stage (`tools/build_crate.py --upto theorem`). Each keeps the builder's wrong body exactly and changes only that export's proof in `Lib.antt`; the other exports' proofs are unchanged. The model values in the last column come from the proved library `runs/final/gpu_mm_simt_proved.so`.

| id | builder mutant | export | adapted proof | where and how the checker refused it | counterexample | verdict |
|---|---|---|---|---|---|---|
| m11a | m11 | `gpu_mm_simt_not_taken` | bit by bit (`word_eq_of_bits`, `test_bit-bit_and`, `not_taken_word_bit`); the per-lane identity `(x && y) ≡ (x && not y)` proved case by case, each case by `refl` | `Lib.antt:27`, clause `not_taken_bit_attempt true false = refl`: computed, `Path Bool false true` expected and `Path Bool false false` found. An active lane whose condition is clear is in the not-taken set, but the body's bit is 0 (at the false equation) | (1, 1): body 1, proved library 0; (0xffffffff, 0): body 0, proved library 4294967295; (0xf0f0f0f0, 0xff00ff00): body 4026593280, proved library 15728880 | REJECTED (exit 1) |
| m12a | m12 | `gpu_mm_simt_any_active` | each branch hands `omega` the branch's value (`way.value-is`) and the model's value (`any_active_nonzero`, or `any_active_zero` after rewriting the mask to 0), as verifier mutant v10 did | `Lib.antt:34`, the `mask != 0` branch: `omega` fails at `known.if-mask-ne0.value` = 0, `any_active_word known.args.mask` = 1, `known.args.mask` = 1. The body returns 0 for mask 1, the model 1 (at the false equation) | (0): body 1, proved library 0; (1): body 0, proved library 1; (0x80000000): body 0, proved library 1 | REJECTED (exit 1) |
| m15a | m15 | `gpu_mm_simt_reconverge` | bit by bit (`word_eq_of_bits`, `test_bit-bit_and`, `reconverge_word_bit`); the per-lane identity `(x && y) ≡ (x \|\| y)` proved case by case, each case by `refl` | `Lib.antt:32`, clause `reconverge_bit_attempt false true = refl`: computed, `Path Bool false true` expected and `Path Bool false false` found. A lane in b but not in a is in the union, but the body's bit is 0 (at the false equation) | (0, 1): body 0, proved library 1; (1, 0): body 0, proved library 1; (0xf000f000, 0xf000f0): body 0, proved library 4042322160 | REJECTED (exit 1) |
| m17a | m17 | `gpu_mm_simt_demo` | the step contracts are chained as in the original proof, with the 8th step's counter 6, and `grind` is asked for the one remaining equation `demo_iter lane V 6 ≡ demo_iter lane V 7`, given `lane & 7 ≤ 7` | `Lib.antt:43`, `last_step_attempt`: `grind` fails at `bit_and lane 7` = 7, `demo_iter lane V 6` = 4294967290, `demo_iter lane V 7` = 0 (so V = 0, even): when lane & 7 = 7, step 6 runs the body again (V − 6 mod 2^32) where the model's step 7 leaves V unchanged (at the false equation) | (7, 0): body 2273806144, proved library 2273806150; (0xf, 1): body 2526451368, proved library 2526451374; (0x1f, 0x5a5a5a5a): body 4294967234, proved library 4294967240 | REJECTED (exit 1) |

### Review mutants (`extras/review-mutants/`, `receipts/v2/extras_mutants.json`)

17 of 17 deliberately wrong variants of the review lemmas are REJECTED, each with its target among the refused declarations. Each `mNN/` is a copy of `extras/review` with one edit of `src/SimtReview.antt`; m01 to m16 were checked in one gate slot and m17 (added later) in a second one, all with one shared cache (the frozen theory is checked once and reused; a mutated module is always checked afresh). `omega` reports values of its atoms, which need not be a realizable state; where it matters the table says so.

| id | theorem | wrong variant | how the checker refused it | verdict |
|---|---|---|---|---|
| m01 | `uniform_else_then_side_noop` | wrong side: claims the ELSE side (not-taken set) is a no-op in a uniform-else branch; the proof is adapted to that side, with grind asked for the per-lane emptiness | `grind` refuses the per-lane emptiness of the not-taken set, with a counterexample: `e` = `LaneId`, lane 0 active, condition value 0, so lane 0 is in the not-taken set and the `else` side does run (at the false fact) | REJECTED (exit 1) |
| m02 | `uniform_else_then_side_noop` | dropped uniformity hypothesis; the per-lane emptiness of the taken set is asked of grind | `grind` refuses the per-lane emptiness of the taken set, with a counterexample: `e` = `LaneId`, lane 1 active, condition value 1, so lane 1 is in the taken set (at the false fact) | REJECTED (exit 1) |
| m03 | `uniform_else_then_side_noop` | the dropped-hypothesis statement at a concrete instance where every lane takes `then` (condition 1, then = r0 := 1, all lanes, registers 0), closed by refl: lane 0's r0 computes to 1, not 0 | by evaluation: `refl` is refused because the left side computes to 1 (`expected 1 ≡ 0, found 1 ≡ 1`), at the false equation | REJECTED (exit 1) |
| m04 | `issue_busy` | off-by-one lane bound l < 33 (lane 32 is not a hardware lane and is not counted by issue); the proof passes the bound on through omega | `omega` refuses the bound `l < 32` from `l < 33`, at l = 32 (at the false fact) | REJECTED (exit 1) |
| m05 | `issue_busy` | wrong value: a busy lane set issues 0 instructions; omega is given the true fact (issue = 1) | weak control: refused before the false step, by a `CannotInfer` on the untyped fact handed to `omega`; m17 is the same mutant done properly | REJECTED (exit 1) |
| m06 | `branch_cost_splits` | no shared branch issue: the whole-warp cost claimed equal to the two halves' costs, same omega proof | `omega` refuses the equation, at whole-warp cost 1, `issue active` = 1 and 0 for every other atom (values of its atoms; the statement is false for real, e.g. for every branch that diverges on lanes below 32) | REJECTED (exit 1) |
| m07 | `branch_cost_splits` | the taken half's branch issue left out of the left side, same omega proof | `omega` refuses the equation, at taken-half cost 1, `issue T` = 1 and 0 for every other atom (false for real whenever the taken half issues) | REJECTED (exit 1) |
| m08 | `divergent_branch_cost_both_sides` | divergent cost claimed equal to the sum of the two uniform halves (the shared issue, +1, left out) | `omega` refuses the second equation, at whole-warp cost 1, taken-half cost 2, not-taken-half cost 0, all three issues 1 (at the false equation: the shared issue is missing) | REJECTED (exit 1) |
| m09 | `divergent_branch_cost_both_sides` | dropped hypothesis that some lane below 32 takes `else` (the branch may then be uniform); the proof keeps everything else and loses the fact issue(not_taken) = 1 | `omega` refuses the second equation, at `issue N` = 0, whole-warp cost 1, taken-half cost 1, not-taken-half cost 0; a real instance: a uniform-then branch `If e Skip t` (at the false equation) | REJECTED (exit 1) |
| m10 | `divergent_branch_cost_both_sides` | off-by-one bound l1 < 33 on the taken lane (lane 32 is free in the cost model); the bound is passed to issue_busy through omega | `omega` refuses the bound `l1 < 32` from `l1 < 33`, at l1 = 32 (lane 32 is free in the cost model; at the false fact) | REJECTED (exit 1) |
| m11 | `uniform_branch_then_needs_uniformity` | refute the TRUE theorem (uniformity hypothesis restored) with the same witness; the witness must then be shown uniform, by refl | by evaluation: the witness must now be shown uniform, and its `refl` is refused (`Path Bool false true` expected, `Path Bool false false` found): condition 0 makes no lane take `then` | REJECTED (exit 1) |
| m12 | `uniform_branch_then_needs_uniformity` | a witness on which the equation holds (condition 1: every lane takes `then`); the claimed difference 0 vs 1 is checked by evaluation | by evaluation: with condition 1 both sides compute to 1, so the claimed difference is refused (`Path ℕ 0 1` expected, `Path ℕ 1 1` found) | REJECTED (exit 1) |
| m13 | `split_warp_needs_disjointness` | refute the TRUE theorem (disjointness restored) with the same overlapping witness; the witness must then be shown disjoint, by refl | by evaluation: the witness must now be shown disjoint, and its `refl` is refused (`expected true && true ≡ false`) | REJECTED (exit 1) |
| m14 | `split_warp_needs_disjointness` | a disjoint witness (B empty), on which the equation holds; the claimed difference 1 vs 2 is checked by evaluation | by evaluation: with B empty both sides compute to 1, so the claimed difference is refused (`expected 1 ≡ 2, found 1 ≡ 1`) | REJECTED (exit 1) |
| m15 | `cover_needs_bound` | refute the TRUE theorem (bound a < 2^32 restored) with the same witness a = 2^32; the bound for the witness is asked of omega | `omega` refuses the witness's bound: the goal has no unknown and computes to 4294967297 ≤ 4294967296 | REJECTED (exit 1) |
| m16 | `cover_needs_bound` | an in-range witness a = 2^32 - 1, on which the equation can hold; omega must find a contradiction | `omega` finds no contradiction: the union of the two words can be 2^32 − 1 (it reports `bit_or (taken_word 4294967295 0) (not_taken_word 4294967295 0)` = 4294967295) | REJECTED (exit 1) |
| m17 | `issue_busy` | m05 again with the true fact under a typed let, so that omega reads it (m05's own refusal is a CannotInfer on the untyped fact, a weak control): a busy lane set issues 0 instructions | `omega`, handed the true fact `issue p ≡ 1` under a typed `let`, refuses the false goal `issue p ≡ 0`, at `issue p` = 1 (at the false equation) | REJECTED (exit 1) |

## Independent verification (2026-12-27)

After the build, an independent verifier agent rechecked this module. It modified nothing outside
`verify/` (27 MB). Its verdict: **confirmed with notes**. The builder's claims hold; it found five
defects, all of severity *note*, none of which makes a claim false (they are listed, with what was
done about each, under *Changes after review*). The verdict itself is a workflow output that is not
stored on geth; this section summarises it, and the evidence is in `verify/`.

| check | result | files |
|---|---|---|
| independent rebuild (`tools/build_crate.py`, every stage up to verdict `-O3 --no-fallback`) | passed; forbidden-token scan empty, `unproved_option_used` false, no axiom in the `.axioms` file; library sha256 `1c15f782…7a36`, byte-identical to `runs/final`, with the same source, specs, proofs, compiler, profile and core-input hashes | `verify/rebuild/build_receipt.json`, `verify/rebuild.log` |
| fresh dual-kernel check | `antt check`: 174 declarations admitted (172 named ones plus 2 data types), 0 rejected, 0 with holes, `ANTT_CHECK_RC=0`; `antt-core --kernel both`: 50 modules, 6,142 items, 1,258 of them answered by native code, passed, `ANTT_CORE_DUAL_RC=0` | `verify/dual_kernel.txt` (cache `verify/antt/cache-fresh-1798338928541294137`) |
| extra mutants of its own | 10 of 10 refused at the theorem stage (exit 1); for each, a concrete input where the mutant differs from the model while the proved library returns the model's value. They also cover `gpu_mm_simt_taken` and `gpu_mm_simt_loop_continue`, which no builder mutant touched | `verify/my_mutants.py`, `verify/mutants/v01`..`v10`, `verify/mutants/my_mutants.json`, `verify/mutants/v10_result.json`, `verify/mutants/run_all.log` |
| native re-test (`python3 -I test_native.py`) | 5,349,302 cases, 0 mismatches; 4,000 warp simulations, 0 lane mismatches; the same per-export counts as `receipts/native_test.json` (same seed); the references judged independent of the Rattle code | `verify/native/native_test_final.json`, `verify/native/native_test_final.log` |
| values computed by hand from the PTX/CUDA semantics | 21 of 21 equal to the library's (including the sub and add wraps, lane 31, lane 32 and lane 0xFFFFFFFF) | `verify/native/spot_check.py`, `verify/native/spot_check.out` |
| statement audit | 20 claim groups audited: 19 confirmed, 1 overstated (the uniform-branch "other side is a no-op" group: no theorem for the uniform-else direction) | summarised here |
| receipts and README | all 12 sha256 values in the README matched the files; every number matched a receipt; the prior-art descriptions matched their sources | `verify/prior_gpu_exec_specs.txt` |

How the verifier's mutants were refused: v01, v02, v04, v06 and v08 at the `Lib.antt` proof term;
v05, v07 and v09 by the default tactic on the false goal; v03 on a missing branch-field name; v10
(v03 with `Lib.antt` adapted) by `omega`, with the counterexample mask = 1. That last one is the
pattern that the adapted crate mutants m11a, m12a, m15a and m17a follow.

## Changes after review

Every defect, suggested README fix and audit note of the verification, and what was done. No frozen
file was changed: the theory, `SpecLib.antt`, `Lib.antt`, `simt.rt`, `crate.json`, `runs/`,
`mutants/`, `mutants.py`, `test_native.py`, `receipts/dual_kernel.txt`, `receipts/mutants.json` and
`receipts/native_test.json` are byte-identical to the ones the verifier checked (their sha256 values below are unchanged). New proofs are in `extras/`, new
receipts in `receipts/v2/`; the previous README is kept as `README_v1.md`.

| # | finding (verification) | what was done |
|---|---|---|
| 1 | defect (note): the uniform-branch claim "that side then leaves any warp state unchanged" was a theorem only for a uniform-then branch | added `uniform_else_then_side_noop` (*extras*, both kernels; mutants m01 to m03); (3) now names both directions and says the second was added after review |
| 2 | defect (note): the silicon advice for masks was circular (both sides computed `active & ballot`) | replaced by per-lane flags set inside the side each lane executes, balloted after `__syncwarp()` and compared with `gpu_mm_simt_taken` / `_not_taken` / `_reconverge`, with a loop variant; the per-lane `gpu_mm_simt_demo` comparison stays the main silicon check |
| 3 | defect (note): the cost model sees only lanes 0..31, while `wexec` acts on every lane | the model section, (6) and the Limits *Cost* bullet say that lanes 32 and above are free and that `cost_idle` is stated for `any_below 32 active ≡ false`; added `issue_busy` (a set with a lane below 32 issues exactly one instruction) |
| 4 | defect (note): weak negative controls: m08, m09, m18 replace a proof with a naive `omega` or `refl`; m11, m12, m15, m17 are refused at the hand-written proof term | the mutant table now says so; the weakened statements of m08, m09 and m18 are proved false (`cover_needs_bound`, `uniform_branch_then_needs_uniformity`, `split_warp_needs_disjointness`); new adapted crate mutants m11a, m12a, m15a, m17a in `extras/crate-mutants-adapted/` are refused at the false equation. `mutants.py` and `receipts/mutants.json` are unchanged |
| 5 | defect (note): `divergent_branch_cost` is the definition of `cost` restated, proved by `refl` | (6) marks it as definitional; added theorems with content: `branch_cost_splits` and `divergent_branch_cost_both_sides`. Left open (documented): a lower bound such as "each side costs at least one issue" for arbitrary sides, because the frozen theory's `cost` cannot be opened from outside and only its `If` equation is exported |
| 6 | README fix: the native-test detail | *Native test detail* now says that the operator reference and the mask-algebra check run on the 10^6 random pairs only and that the 10,404 edge pairs use the per-lane set reference only |
| 7 | audit note: the scheduler of `simt_refines_threads_sched` sees no history or program position, and paths cannot interleave inside a side | said in (1) and in Limits |
| 8 | audit note: in `groups_run_like_warp`, "one lane at a time" is only an example; no corollary builds singleton groups | said in the theorem list and in Limits. Not added: `run_groups` and `groups_union` are plain `pub` in the frozen theory, so the extras cannot compute with them, and the theory exports no lemma about them besides `groups_run_like_warp` |
| 9 | audit note: `loop_exits_when_no_lane_continues` is a statement about the final state | said in (3) |
| 10 | audit note: the bridge lemmas hold on lanes below 32 only, and linking an export to `wexec` takes two facts | said in (5) and in the oracle section |
| 11 | task: name the trusted base | *Proved versus tested* gives the native ℕ extension's counts from the dual-kernel receipts (theory: 939 items in `antt check`, 1,258 of 6,142 in `antt-core`; review lemmas: 951 and 1,278 of 6,181) and names the Rattle compiler, its core-library contracts and the backend, link and libc; the Limits *Trust* bullet matches |
| 12 | task: the `.so` is tested, not proved | *Proved versus tested* quotes the verdict, "No theorem covers the executable.", and says that the library is covered by the native test only |
| 13 | task: every plain-English claim keeps the hypotheses of its AnTT statement | rewritten where a hypothesis was missing or implicit: `simt_refines_threads_sched`, `lane_independent`, `split_warp_independent` and `split_warp_order_irrelevant`, `groups_run_like_warp`, the uniform-branch theorems, `loop_exits_when_no_lane_continues`, `taken_not_taken_cover`, `reconverge_taken_not_taken`, the hardware forms, `any_active_nonzero`, the bridge and supporting lemmas, `cost_idle`, the uniform-branch costs (`issue active` may be 0) and the demo theorems |
| 14 | process | a scratch file of this fix, written by mistake into the builder's `scratch/` folder (`f3_mutants_view.txt`, a view of `receipts/mutants.json`), was moved to `extras/_work/`; nothing was deleted. The other scratch checks of this fix are in `extras/_work/`; `extras/_work/t1/` shows, on stand-ins, how the adapted crate-mutant proofs are refused and that the same per-bit proof shape proves the correct `taken` body. Review mutant m05 turned out weak (refused by a `CannotInfer` before the false step), so m17 repeats it properly; `extras/review-mutants/run_mutants_v1.py` is the runner as it was before m17 and the `run OUT.json mNN` option were added. The first run of `run_crate_mutants.py` stopped with an `IndexError` when it reached m15a, whose build a second chain had started in parallel and not yet finished (`extras/crate-mutants-adapted/run_all.log`); m17a was then built on its own, the runner now waits for such builds (`run_crate_mutants_v1.py` is the version before that fix), and `receipts/v2/crate_mutants_adapted.json` was written by a second run that reused the four `run1/` builds |

## Files and receipts (sha256)

| file | sha256 |
|---|---|
| `GpuSimt.antt` | `964a4c42eb3f7149484336877428d216ba34373383ca96005a816f6c05d87d49` |
| `SpecLib.antt` | `74a36e1dbc490e68f1119a83f2b9fdad7a2965c0e99b1703c547704e075c6416` |
| `Lib.antt` | `5bf8ba1696007b8ee387c12ce716dd55e4320c136ce7a87cfdc744c0f290d2c7` |
| `simt.rt` | `3e858be94b322512d816c11258352dc7fa0de96dfcd894d2c340fe34d6711642` |
| `crate.json` | `a41a8613cb9a2f730aa164cbc85486b11ab71821f86636e43ae1aa61b088460e` |
| `mutants.py` | `3529d7ca07d6f4e5146820d9ba80aa46cb3e58b9f33b83692906f0c962050c21` |
| `test_native.py` | `c45091c0a2a9e3882c4934207b209f18a4c0e662acd61d9b5180eea7239a5159` |
| `runs/final/build_receipt.json` | `bf219ce09aef9938f0a064482b8098fdaaf3d8b729c2e54332f819a89cc90d20` |
| `runs/final/gpu_mm_simt_proved.so` | `1c15f7821ec337111b849388ae9b9f687b3c984b39320bb0a2dc8d16e66b7a36` |
| `receipts/dual_kernel.txt` | `1f1796c9e3cd11b3160cd38336c46308d5a6689360edfcfb24cf06052b5df277` |
| `receipts/mutants.json` | `de37810d4d2d637738d571b890b4388cc63936104e43ef64fbe333d9ba93f21b` |
| `receipts/native_test.json` | `5d58a0a11a8cb358cc0b2298df2bcdd63725951d55e23f66e19e85b5e6cd5307` |
| `extras/review/antt-project.json` | `c0aadd4aaec3c21c77609c33f3de3a4d3df6dff33c6682da46afc09f72aa8b57` |
| `extras/review/src/Lib.antt` | `baf6e824697f9c5e777916d452613b8f2d8ede063ed0abe237f00b308f409a79` |
| `extras/review/src/GpuSimt.antt` | `964a4c42eb3f7149484336877428d216ba34373383ca96005a816f6c05d87d49` |
| `extras/review/src/SimtReview.antt` | `7b6753d5e3c8983c022468b840926dc54a6ba92ae58e488b2a5f843b225da28d` |
| `extras/review/make_receipts.sh` | `c724dd9d1006f03f792571fc390fcb2a6c7ca7e0780ac8bb6b4d10e948881f01` |
| `extras/review-mutants/run_mutants.py` | `8ff226ba7f703c221319001a227c1a2657a52808049f6d360592c19b0909890f` |
| `extras/crate-mutants-adapted/run_crate_mutants.py` | `951e57d4cbe7d5c883e4efdc4b293fca128d6725e8680bdfd39304b68f4032ea` |
| `receipts/v2/review_theory_sha256.txt` | `a7972bd5c4f771d785636d45ad3712dc5077c8f49b28368b3d678078d2505a7c` |
| `receipts/v2/review_check.txt` | `514c499666d820746a17dde8d95703fd58799d66a9c427f5e0e4688853120470` |
| `receipts/v2/review_dual_kernel.txt` | `326bae9b4d3cb7b81f01f1825305c6e77e56a9e2f2f2438785a262790f75b456` |
| `receipts/v2/extras_mutants.json` | `8cb786b585d9bef95c0e0c06d7a2c4e4754d41b210128ac3c22171d95692299e` |
| `receipts/v2/crate_mutants_adapted.json` | `8c0bcd85523d7fc4f178fc09f7562edddc405d55a40ae103a832a006b8daa598` |
| `README_v1.md` | `9870c2cfda8c2af1037ea45fe138decb4abeb444c35628cfff2698ca392cb970` |

Added after review (the first twelve rows are unchanged): the review project and its byte copy of the
theory, the scripts of this revision, its receipts, and the README before this revision.
`runs/final/gpu_mm_simt_proved.so` is the library the build receipt names (`library_sha256` =
`1c15f7821ec337111b849388ae9b9f687b3c984b39320bb0a2dc8d16e66b7a36`).
