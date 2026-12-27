# New README sections (inserted before "## Files and receipts (sha256)").
INDEP = """## Independent verification (2026-12-27)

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
"""

CHANGES = """## Changes after review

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
| 11 | task: name the trusted base | *Proved versus tested* gives the native ℕ extension's counts from the dual-kernel receipts ({{TRUST_COUNTS}}) and names the Rattle compiler, its core-library contracts and the backend, link and libc; the Limits *Trust* bullet matches |
| 12 | task: the `.so` is tested, not proved | *Proved versus tested* quotes the verdict, "No theorem covers the executable.", and says that the library is covered by the native test only |
| 13 | task: every plain-English claim keeps the hypotheses of its AnTT statement | rewritten where a hypothesis was missing or implicit: `simt_refines_threads_sched`, `lane_independent`, `split_warp_independent` and `split_warp_order_irrelevant`, `groups_run_like_warp`, the uniform-branch theorems, `loop_exits_when_no_lane_continues`, `taken_not_taken_cover`, `reconverge_taken_not_taken`, the hardware forms, `any_active_nonzero`, the bridge and supporting lemmas, `cost_idle`, the uniform-branch costs (`issue active` may be 0) and the demo theorems |
| 14 | process | a scratch file of this fix, written by mistake into the builder's `scratch/` folder (`f3_mutants_view.txt`, a view of `receipts/mutants.json`), was moved to `extras/_work/`; nothing was deleted. The other scratch checks of this fix are in `extras/_work/`; `extras/_work/t1/` shows, on stand-ins, how the adapted crate-mutant proofs are refused and that the same per-bit proof shape proves the correct `taken` body. Review mutant m05 turned out weak (refused by a `CannotInfer` before the false step), so m17 repeats it properly; `extras/review-mutants/run_mutants_v1.py` is the runner as it was before m17 and the `run OUT.json mNN` option were added. The first run of `run_crate_mutants.py` stopped with an `IndexError` when it reached m15a, whose build a second chain had started in parallel and not yet finished (`extras/crate-mutants-adapted/run_all.log`); m17a was then built on its own, the runner now waits for such builds (`run_crate_mutants_v1.py` is the version before that fix), and `receipts/v2/crate_mutants_adapted.json` was written by a second run that reused the four `run1/` builds |
"""
