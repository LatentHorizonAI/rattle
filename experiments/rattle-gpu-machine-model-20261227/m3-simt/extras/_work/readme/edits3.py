# Static README edits, part 3.
from edits1 import E

E("""What is proved about scheduling: every choice of which side of each
  divergent branch runs first (state-dependent choices included) gives the same per-lane results,
  and so does running the warp as two disjoint lane groups one after the other in either order, or
  as any finite sequence of pairwise disjoint groups (one lane at a time included).""",
"""What is proved about scheduling: every choice of which side of each
  divergent branch runs first (state-dependent choices included: the scheduler sees the condition,
  the active set and the warp state at that branch, but no history or program position) gives the
  same per-lane results, and so does running the warp as two disjoint lane groups one after the
  other in either order, or as any finite sequence of pairwise disjoint groups (one lane at a time is
  an instance, though no corollary builds those singleton groups).""")

E("""* **Cost.** The issue-count model counts warp-instruction issues, not cycles: no latency, dual
  issue, scoreboard or reconvergence overhead.""",
"""* **Cost.** The issue-count model counts warp-instruction issues, not cycles: no latency, dual
  issue, scoreboard or reconvergence overhead. It also treats lanes 32 and above as free: `issue`
  counts only lanes 0..31 (`any_below 32`), while `wexec` acts on every lane in ℕ, so a statement
  whose active set holds only lanes 32 and above changes those lanes' registers but costs 0
  (`cost_idle`'s hypothesis, `any_below 32 active ≡ false`, is exactly this case). The cost theorems
  say nothing about such lanes.""")

E("""* **Trust.** The two AnTT checkers, the pinned Rattle compiler build and the core-library contracts
  it uses, and for the `.so` the native backend, linker and libc (the verdict itself says no theorem
  covers the executable; the native test covers it empirically). The verdict's `.axioms` file
  carries the driver's standard sentence about `main` and lists no axiom. Nothing here ran on a GPU.""",
"""* **Trust.** The two AnTT kernels, including the answers both accept from the native ℕ extension
  (`native-extensions: nat`; the counts are under *Proved versus tested*); the pinned Rattle
  compiler build and the core-library contracts it uses; and for the `.so` the native backend, the
  linker and libc. The verdict itself says "No theorem covers the executable.", so the `.so` is
  tested, not proved: the native test covers it empirically only. The verdict's `.axioms` file
  carries the driver's standard sentence about `main` and lists no axiom. Nothing here ran on a GPU.""")

E("""python3 -I $M/test_native.py $M/runs/final/gpu_mm_simt_proved.so $M/receipts/native_test.json
```""",
"""python3 -I $M/test_native.py $M/runs/final/gpu_mm_simt_proved.so $M/receipts/native_test.json
# added after review (each check goes through tools/gate.sh)
$M/extras/review/make_receipts.sh          # receipts/v2/review_theory_sha256.txt, review_check.txt, review_dual_kernel.txt
python3 -I $M/extras/review-mutants/run_mutants.py prepare
$W/tools/gate.sh antt python3 -I $M/extras/review-mutants/run_mutants.py run $M/receipts/v2/extras_mutants.json
python3 -I $M/extras/crate-mutants-adapted/run_crate_mutants.py prepare
python3 -I $M/extras/crate-mutants-adapted/run_crate_mutants.py run $M/receipts/v2/crate_mutants_adapted.json
```""")

E("""Mask exports: all 10,404 pairs of 102 edge masks (0, all ones, single
lanes, all-but-one, prefixes, alternating, ...) plus 1,000,000 random pairs from four distributions; two
references (per-lane sets, and plain PTX `and`/`not`/`or`/`setp.ne` operators; they disagree with each other
0 times), and the mask algebra checked on the native results
(0 violations). Demo export: every lane 0..31 with 3,212 inputs, and 512 edge or random
lanes (≥ 32 included) with 400 inputs, against an AST interpreter and a C-like rendering of the program text
(0 disagreements between the two).""",
"""Mask exports: all 10,404 pairs of 102 edge masks (0, all ones, single lanes, all-but-one, prefixes,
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
export for active lanes and with the unchanged register for inactive lanes (0 mismatches).""")

E("""| m08 | theory | dropped hypothesis a < 2^32 of the cover theorem (the bound is then attempted by omega) | `taken_not_taken_cover` | REJECTED (exit 1) |""",
"""| m08 | theory | dropped hypothesis a < 2^32 of the cover theorem; its use in the proof is replaced by a naive `omega`, which prints the counterexample a = 4294967296 (the weakened statement is also proved false: `cover_needs_bound`, extras) | `taken_not_taken_cover` | REJECTED (exit 1) |""")
E("""| m09 | theory | dropped uniformity hypothesis of uniform_branch_then (attempted by refl) | `uniform_branch_then` | REJECTED (exit 1) |""",
"""| m09 | theory | dropped uniformity hypothesis of uniform_branch_then; the hypothesis is replaced by a naive `refl`, so the refusal (a `refl` type mismatch) shows only that this naive proof fails (the weakened statement is proved false separately: `uniform_branch_then_needs_uniformity`, extras) | `uniform_branch_then` | REJECTED (exit 1) |""")
E("""| m11 | crate | gpu_mm_simt_not_taken body computes the taken lanes | `gpu_mm_simt_not_taken` | REJECTED (exit 1) |""",
"""| m11 | crate | gpu_mm_simt_not_taken body computes the taken lanes; refused at the hand-written proof term in `Lib.antt` (adapted variant: m11a) | `gpu_mm_simt_not_taken` | REJECTED (exit 1) |""")
E("""| m12 | crate | gpu_mm_simt_any_active inverted (idle reported active, active reported idle) | `gpu_mm_simt_any_active` | REJECTED (exit 1) |""",
"""| m12 | crate | gpu_mm_simt_any_active inverted (idle reported active, active reported idle); refused at the hand-written proof term in `Lib.antt` (adapted variant: m12a) | `gpu_mm_simt_any_active` | REJECTED (exit 1) |""")
E("""| m15 | crate | gpu_mm_simt_reconverge body intersects instead of joining | `gpu_mm_simt_reconverge` | REJECTED (exit 1) |""",
"""| m15 | crate | gpu_mm_simt_reconverge body intersects instead of joining; refused at the hand-written proof term in `Lib.antt` (adapted variant: m15a) | `gpu_mm_simt_reconverge` | REJECTED (exit 1) |""")
E("""| m17 | crate | demo export repeats loop step 6 as its last step (an extra iteration when lane & 7 = 7) | `gpu_mm_simt_demo` | REJECTED (exit 1) |""",
"""| m17 | crate | demo export repeats loop step 6 as its last step (an extra iteration when lane & 7 = 7); refused at the hand-written proof term in `Lib.antt` (adapted variant: m17a) | `gpu_mm_simt_demo` | REJECTED (exit 1) |""")
E("""| m18 | theory | dropped disjointness of the two lane groups (a lane in both would run the statement twice; attempted by refl) | `split_warp_independent` | REJECTED (exit 1) |""",
"""| m18 | theory | dropped disjointness of the two lane groups (a lane in both would run the statement twice); the hypothesis is replaced by a naive `refl`, so the refusal shows only that this naive proof fails (the weakened statement is proved false separately: `split_warp_needs_disjointness`, extras) | `split_warp_independent` | REJECTED (exit 1) |""")

E("""Theory mutants are checked with `tools/antt_check.sh` on a copy under `mutants/mNN/`; crate mutants with the
theorem stage (`tools/build_crate.py --upto theorem`). The receipt records each edit, command, exit code, first
error line, the refused declarations, and for crate mutants the counterexample input.""",
"""Theory mutants are checked with `tools/antt_check.sh` on a copy under `mutants/mNN/`; crate mutants with the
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

{{CRATE_MUTANT_SECTION}}

{{REVIEW_MUTANT_SECTION}}""")

E("""on data. `demo_warp_lane` says each active lane still ends with `gpu_mm_simt_demo(lane, x)`.""",
"""on data. `demo_warp_lane` says that each active lane l, started from `demo_init (X k)` in every lane k,
still ends with `demo_exec l (X l)` in r1; the export's contract equates that with
`gpu_mm_simt_demo(l, X l)` for 32-bit arguments (two facts).""")

E("""## The oracle (`simt.rt`, crate `gpu_mm_simt`)
""", """**The review project** *(extras)*. `extras/review/src/SimtReview.antt` holds 7 `pub` theorems
(`uniform_else_then_side_noop`, `issue_busy`, `branch_cost_splits`, `divergent_branch_cost_both_sides`,
`uniform_branch_then_needs_uniformity`, `split_warp_needs_disjointness`, `cover_needs_bound`) and 6
private helper lemmas (`cond_one_true`, `any_below_of_lane`, `and_true_r`, `and_not_true_r`,
`and_false_l_of_r`, `not_taken_after_then`). It imports the theory as the sibling module
`gpumodel.GpuSimt` (the byte copy) and can use only what the theory makes visible: `abbrev pub`
definitions compute there, while plain `pub` ones (`cost`, `any_below`, `taken_word`, `run_groups`,
...) are opaque and known only through the theory's exported lemmas. Every `pub` theorem has at least
two deliberately wrong variants that the checker refuses (see *Mutants*).

## The oracle (`simt.rt`, crate `gpu_mm_simt`)
""")

E("""  `sch : Expr → (ℕ → Bool) → (ℕ → ℕ → ℕ) → Bool` chooses at every divergent branch which side runs
  first; it may depend on the branch, the active set and the whole warp state.""",
"""  `sch : Expr → (ℕ → Bool) → (ℕ → ℕ → ℕ) → Bool` chooses at every `If` which side runs first; it may
  depend on the branch condition, the active set and the whole warp state at that branch.""")
