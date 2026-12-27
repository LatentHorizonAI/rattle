# M3: SIMT execution: divergence and reconvergence refine per-thread semantics

Module M3 of the cc-gpu-machine-model suite (crate `gpu_mm_simt`, theory `GpuSimt.antt`), built on
2026-12-27 by agent `cc-opus55-gpu-mm-m3` on geth.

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
  `sch : Expr → (ℕ → Bool) → (ℕ → ℕ → ℕ) → Bool` chooses at every divergent branch which side runs
  first; it may depend on the branch, the active set and the whole warp state. `wexec_else_first`
  is the schedule that always runs `else` first.
* **32-lane mask words.** Bit l of a word is lane l: `lane_bit m l = test_bit m l`, which is
  `(m / 2^l) % 2 = 1`. `mask_of p` is the word whose bit l is `p l` for l < 32. The oracle's words
  `taken_word`, `not_taken_word`, `reconverge_word`, `loop_continue_word` and `any_active_word` are
  defined from the lane-set operations (`mask_of (λ l. lane_bit a l && lane_bit c l)`, ...), not
  from the hardware bit operations; theorems then show they equal those operations.
* **Issue-count model** `cost s active R`: an `Assign` costs one issue if any of the 32 lanes is
  active; a branch costs one issue plus `then` under the taken lanes plus `else` under the not-taken
  lanes; a loop costs one issue per test plus its body under the continuing lanes.

## Status at a glance

| check | result | receipt |
|---|---|---|
| theory `GpuSimt.antt`, standalone, fresh cache, then `antt-core --kernel both` | 174 declarations admitted, 0 rejected, 0 holes; 6142 kernel items checked by both kernels; `ANTT_CORE_DUAL_RC=0` | `receipts/dual_kernel.txt` |
| crate `gpu_mm_simt`, every stage (bodies, object, imports, theorem, typing, verdict `-O3 --no-fallback`) | status `passed`, forbidden-token scan empty | `runs/final/build_receipt.json` |
| mutants | 18 of 18 REJECTED, target refused in 18, confirming counterexample for all 7 crate mutants | `receipts/mutants.json` |
| native test (`python3 -I`) | 5,349,302 cases, 0 mismatches; 4,000 warp simulations, 0 lane mismatches | `receipts/native_test.json` |

## Theorems (`GpuSimt.antt`, all `pub`, checked with no hole, axiom or postulate)

Numbers refer to the task's required list. `R : ℕ → (ℕ → ℕ)` is a warp state, `active` a lane set.

**(1) SIMT refines threads (main result).**
* `simt_refines_threads : wexec s active R l ≡ cond (active l) (exec s l (R l)) (R l)` for every
  statement `s`, active set, warp state and lane `l`: an active lane ends with exactly the registers
  its own thread computes; an inactive lane keeps its registers. Proof by induction on `s`; the
  `While` case is `loop_refines`, by induction on the fuel, generalized over the active set and state.
* `simt_refines_threads_warp`: the same as one equation of warp states (with `fun_ext`).
* `simt_refines_threads_sched`: the same for **every scheduler** `sch` of divergent branches.
* `active_lane_is_thread`: `active l ≡ true → wexec s active R l ≡ exec s l (R l)`.

**(2) Branch order is irrelevant.**
* `branch_order_irrelevant : wexec_else_first s active R l ≡ wexec s active R l` (else-first at every
  branch gives every lane the same registers), a corollary of `simt_refines_threads` and
  `simt_refines_threads_sched`.
* `schedule_irrelevant`: any two schedulers give every lane the same registers;
  `wexec_is_then_first`: `wexec` is the then-first schedule.

**Lanes do not interact (independent thread scheduling, at statement granularity).**
* `lane_independent`: lane l's result depends only on `active l` and `R l`.
* `split_warp_independent`: for disjoint lane sets A and B, running a statement under A and then,
  on the result, under B gives every lane what running it once under A ∪ B gives;
  `split_warp_order_irrelevant`: B-then-A equals A-then-B.
* `groups_run_like_warp`: for any list of pairwise disjoint lane groups (`groups_disjoint`), for
  example one lane per group, running the statement group after group (`run_groups`) gives every
  lane what one SIMT execution under their union (`groups_union`) gives.

**(3) Uniform branches (no divergence) and loops.**
* `uniform_branch_then` / `uniform_branch_else`: if every active lane's condition holds (fails),
  `wexec (If e s t) active R l ≡ wexec s active R l` (`≡ wexec t active R l`) for every lane;
  `uniform_branch_then_warp` / `uniform_branch_else_warp`: the same as warp-state equations.
* `uniform_then_no_divergence` / `uniform_else_no_divergence`: in a uniform branch the other side's
  lane set is empty; `uniform_then_else_side_noop`: that side then leaves any warp state unchanged.
* `loop_exits_when_no_lane_continues`: if no active lane's loop condition holds, the loop leaves
  the warp state unchanged.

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
  `taken_not_taken_cover` (taken | not_taken = active for active < 2^32),
  `reconverge_taken_not_taken`, `taken_within_active` (taken & active = taken),
  `not_taken_within_active`, `loop_continue_within_active`.
* Hardware forms (32-bit operands): `taken_word_hw` (= `a & c`), `not_taken_word_hw`
  (= `a & (2^32 - 1 - c)`, i.e. `a & ~c`), `reconverge_word_hw` (= `a | b`),
  `loop_continue_word_hw` (= `a & c`), `any_active_word_hw` (= `m != 0`), `any_active_zero`,
  `any_active_nonzero`.
* Bridge to the warp semantics: `taken_word_model`, `not_taken_word_model`,
  `loop_continue_word_model` (the oracle's word of the 32-lane masks is the mask of the model's
  `taken_set` / `not_taken_set` / loop continuation set), `reconverge_word_model` (the union of the
  two sides' masks is the original mask), `any_active_word_model`. Supporting lemmas:
  `mask_bits_bit`, `mask_bits_lt`, `lane_bit_mask_of`, `lane_bit_mask_of_high`, `mask_of_ext`,
  `mask_of_bits`, `word_eq_of_bits`, and `*_lt` bounds.

**(6) Issue-count model.**
* `divergent_branch_cost`: a branch costs one issue + cost(then, taken) + cost(else, not_taken).
* `cost_idle`: with no lane of the 32 active nothing is issued.
* `uniform_branch_cost_then` / `uniform_branch_cost_else`: a uniform branch costs one issue plus one
  side under the whole active set (`uniform_taken_is_active`, `uniform_not_taken_is_active`).

**The demo program.** `demo_exec_closed` (its thread semantics equals 8 guarded steps after the
first branch, for 32-bit lane and input), `demo_exec_unrolled` (the same, written out as the oracle
computes it), `demo_warp_lane` (on a warp, every active lane ends with `demo_exec lane x_lane` in r1,
whatever the divergence), `demo_r1_init_lt`, `demo_body_r1_lt`.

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
contract functions are defined from the model's lane sets, so with `taken_word_model` etc. the
proved code computes the masks of `wexec`'s `taken_set`, `not_taken_set` and loop continuation set.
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
on data. `demo_warp_lane` says each active lane still ends with `gpu_mm_simt_demo(lane, x)`.
For masks on silicon, compare a ballot (`__ballot_sync(0xffffffff, cond) & active`) with
`gpu_mm_simt_taken(active, ballot)`; do not read `__activemask()` inside a branch as the model's
taken set, because on sm_75 (independent thread scheduling) NVIDIA does not guarantee which threads
are converged at that point.

## Proved versus tested

* **Proved in AnTT** (machine-checked, no hole, axiom or postulate; checked by `antt` and again,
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
  the proved library agrees with it. See `receipts/mutants.json`.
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
  divergent branch runs first (state-dependent choices included) gives the same per-lane results,
  and so does running the warp as two disjoint lane groups one after the other in either order, or
  as any finite sequence of pairwise disjoint groups (one lane at a time included). Finer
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
  issue, scoreboard or reconvergence overhead.
* **Trust.** The two AnTT checkers, the pinned Rattle compiler build and the core-library contracts
  it uses, and for the `.so` the native backend, linker and libc (the verdict itself says no theorem
  covers the executable; the native test covers it empirically). The verdict's `.axioms` file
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

Mask exports: all 10,404 pairs of 102 edge masks (0, all ones, single
lanes, all-but-one, prefixes, alternating, ...) plus 1,000,000 random pairs from four distributions; two
references (per-lane sets, and plain PTX `and`/`not`/`or`/`setp.ne` operators; they disagree with each other
0 times), and the mask algebra checked on the native results
(0 violations). Demo export: every lane 0..31 with 3,212 inputs, and 512 edge or random
lanes (≥ 32 included) with 400 inputs, against an AST interpreter and a C-like rendering of the program text
(0 disagreements between the two).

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
| m08 | theory | dropped hypothesis a < 2^32 of the cover theorem (the bound is then attempted by omega) | `taken_not_taken_cover` | REJECTED (exit 1) |
| m09 | theory | dropped uniformity hypothesis of uniform_branch_then (attempted by refl) | `uniform_branch_then` | REJECTED (exit 1) |
| m10 | theory | the loop body runs under the whole active set, not the lanes whose condition holds | `loop_refines` | REJECTED (exit 1) |
| m11 | crate | gpu_mm_simt_not_taken body computes the taken lanes | `gpu_mm_simt_not_taken` | REJECTED (exit 1) |
| m12 | crate | gpu_mm_simt_any_active inverted (idle reported active, active reported idle) | `gpu_mm_simt_any_active` | REJECTED (exit 1) |
| m13 | crate | demo loop guard off by one (<= instead of <) | `demo_step_impl` | REJECTED (exit 1) |
| m14 | crate | demo loop body computes 3*r1 + 2 | `demo_body_impl` | REJECTED (exit 1) |
| m15 | crate | gpu_mm_simt_reconverge body intersects instead of joining | `gpu_mm_simt_reconverge` | REJECTED (exit 1) |
| m16 | crate | demo first branch xors the wrong constant | `demo_init_impl` | REJECTED (exit 1) |
| m17 | crate | demo export repeats loop step 6 as its last step (an extra iteration when lane & 7 = 7) | `gpu_mm_simt_demo` | REJECTED (exit 1) |
| m18 | theory | dropped disjointness of the two lane groups (a lane in both would run the statement twice; attempted by refl) | `split_warp_independent` | REJECTED (exit 1) |

Theory mutants are checked with `tools/antt_check.sh` on a copy under `mutants/mNN/`; crate mutants with the
theorem stage (`tools/build_crate.py --upto theorem`). The receipt records each edit, command, exit code, first
error line, the refused declarations, and for crate mutants the counterexample input.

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

`runs/final/gpu_mm_simt_proved.so` is the library the build receipt names (`library_sha256` =
`1c15f7821ec337111b849388ae9b9f687b3c984b39320bb0a2dc8d16e66b7a36`).
