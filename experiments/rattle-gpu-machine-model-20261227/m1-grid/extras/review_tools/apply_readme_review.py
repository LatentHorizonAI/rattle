#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Apply the review changes of 2026-12-27 to m1-grid/README.md (one-off; kept as a record of exactly what changed).

usage: python3 -I apply_readme_review.py [--dry]
README_v1.md (a byte copy of the README before these changes) must exist. Every edit replaces a passage that must
occur exactly once. The numbers about the review additions are read from the receipts in receipts/v2/ at run time,
and the sha256 lists are computed at run time. --dry only checks that every passage occurs exactly once.
"""
import hashlib, json, os, re, sys

M = "/mnt/geth-vol1/cc-gpu-machine-model-20261227/m1-grid"
DRY = "--dry" in sys.argv


def sha(p):
    return hashlib.sha256(open(os.path.join(M, p), "rb").read()).hexdigest()


def numbers():
    if DRY:
        return dict(MUT_TABLE="?", TM_DECLS="?", TM_MAIN_NATIVE="?", TM_ITEMS="?", TM_MODULES="?", TM_NATIVE="?",
                    MUT_TOTAL="?", MUT_REJ="?", CTL="?")
    chk = open(os.path.join(M, "receipts/v2/tilemap_check.txt"), encoding="utf-8").read()
    dk = open(os.path.join(M, "receipts/v2/tilemap_dual_kernel.txt"), encoding="utf-8").read()
    mj = json.load(open(os.path.join(M, "receipts/v2/extras_mutants.json"), encoding="utf-8"))
    lib = re.search(r"library `gpumodel`: 3 module\(s\), (\d+) declaration\(s\) admitted, 0 not, .*?answered in the checks of (\d+) kernel item", chk)
    tmc = re.search(r"src/TileMap\.antt: 2 declaration\(s\) admitted, 0 rejected, 0 with holes", chk)
    assert lib and tmc and "RC=0" in chk and "warning" not in chk, "tilemap check receipt is not a clean pass"
    mods = re.findall(r": (\d+) modules checked", dk)
    items = re.search(r"checked: (\d+) items", dk)
    nat = re.search(r"items that took an answer from native code: (\d+)", dk)
    assert len(mods) == 2 and mods[0] == mods[1] and items and nat and "\npassed\n" in dk and "ANTT_CORE_DUAL_RC=0" in dk
    assert mj["control"]["verdict"] == "ACCEPTED" and mj["total"] == mj["rejected"] == 6 and mj["accepted"] == 0
    rows = ["| Id | Theorem | Edit | Counterexample (hypotheses hold, conclusion fails) | First error |", "|---|---|---|---|---|"]
    for r in mj["mutants"]:
        assert r["verdict"] == "REJECTED" and r["error_kind"] in ("TypeMismatch", "TacticRefused"), r["id"]
        ce = ", ".join(f"{k} = {v}" for k, v in r["counterexample"]["values"].items())
        rows.append(f"| {r['id']} | `{r['theorem']}` | {r['description']} | {ce} | {r['error_kind']} at `{r['first_error_line'].split(': ')[0]}` |")
    return dict(MUT_TABLE="\n".join(rows), TM_DECLS=lib.group(1), TM_MAIN_NATIVE=lib.group(2), TM_ITEMS=f"{int(items.group(1)):,}",
                TM_MODULES=mods[0], TM_NATIVE=f"{int(nat.group(1)):,}", MUT_TOTAL=str(mj["total"]),
                MUT_REJ=str(mj["rejected"]), CTL=mj["control"]["verdict"])


EDITS = []


def R(old, new):
    EDITS.append((old, new))


R("""Module M1 of the cc-gpu-machine-model suite (2026-12-27, agent `cc-opus55-gpu-mm-m1`).
Theory `GpuGrid.antt` (AnTT), proved oracle crate `gpu_mm_grid` (Rattle), receipts in `receipts/`.
""", """Module M1 of the cc-gpu-machine-model suite (2026-12-27, agent `cc-opus55-gpu-mm-m1`), revised after an
independent review (agent `cc-opus55-gpu-mm-f1`; see *Independent verification (2026-12-27)* and *Changes after
review* at the end). Theory `GpuGrid.antt` (AnTT); oracle crate `gpu_mm_grid` (Rattle: its source is proved, its
compiled library is tested); receipts in `receipts/` and, for the review changes, `receipts/v2/`.
""")

R("""* **A specification-level machine model** of the PTX / CUDA execution hierarchy as NVIDIA documents it — the
  PTX ISA special registers `%tid`, `%ntid`, `%ctaid`, `%nctaid`, `%laneid`, and the CUDA C++ Programming
  Guide sections *Thread Hierarchy*, *SIMT Architecture* and *Technical Specifications per Compute Capability*
  (7.5) — and as Turing sm_75 (GTX 1650 / GTX 1660 SUPER) implements it: warps of 32 threads formed from
  consecutive linear thread ids, and the sm_75 launch limits. Everything is over the native natural numbers,
  for **every** extent (no fixed sizes), proved in AnTT without axioms, postulates or holes.
""", """* **A specification-level machine model** of the PTX / CUDA execution hierarchy as NVIDIA documents it for
  compute capability 7.5 (Turing sm_75) — the PTX ISA special registers `%tid`, `%ntid`, `%ctaid`, `%nctaid`
  (and `%laneid`, through a modelling assumption named under *Limits*), and the CUDA C++ Programming Guide
  sections *Thread Hierarchy*, *SIMT Architecture* and *Technical Specifications per Compute Capability* (7.5):
  warps of 32 threads formed from consecutive linear thread ids, and the compute-capability-7.5 launch limits.
  The evidence for the model is that documentation; nothing in this folder ran on a GPU (third point below).
  Everything is over the native natural numbers, and every theorem is general over **all** extents (no fixed
  sizes) except `sm75_launch_exceeds_u64`, which is shown by one concrete launch. The proofs use no axioms,
  postulates or holes; what they still rely on is listed under *Trusted base*.
""")

R("""* **Not yet checked against silicon.** Comparing the model with a real GTX 1650 / 1660 SUPER is the suite's
  separate silicon step; nothing in this folder ran on a GPU.
""", """* **Not checked against silicon here.** Nothing in this folder ran on a GPU, and no theorem depends on a GPU run.
  Comparing the model with real hardware is the suite's separate silicon step (`../silicon/`). Its run
  `20261227T022848Z_cuda_a36477304b98_9f6d86` on one NVIDIA GeForce GTX 1650 (compute capability 7.5, 14 SMs,
  CUDA driver API 13020) passed test T7: on 13 launch configurations (133,149 thread records) every slot was
  filled exactly once, by the thread whose (ctaid, tid) linearises to it, `%laneid` equalled the linear thread id
  mod 32, and this module's oracles `gpu_mm_grid_thread_linear`, `_lane` and `_warp` (the `runs/final` library,
  sha256 `628de1d8…b32a`) agreed with all 133,149 records
  (`../silicon/results/20261227T022848Z_cuda_a36477304b98_9f6d86.check_report.json`, sha256 `aed00b44…474b`).
  That is sampled evidence from one device and one driver, not proof; no GTX 1660 SUPER was run.
""")

R("""* **A proved oracle.** `runs/final/gpu_mm_grid_proved.so` exports 16 C-ABI functions whose Rattle contracts
  give each result *exactly* in terms of the theory's functions, so the oracle code is proved against the model.
""", """* **An oracle whose source is proved and whose compiled library is tested.** `gpu_mm_grid.rt` has 16 C-ABI
  exports whose Rattle contracts give each result *exactly* in terms of the theory's functions, and Rattle proves
  the source bodies against those contracts. The compiled library `runs/final/gpu_mm_grid_proved.so` (the name is
  the build tool's) is **tested** against an independent Python reference (16,837,931 cases, 0 mismatches),
  **not proved**: Rattle's own verdict says "No theorem covers the executable." (`runs/final/verdict.stderr:280`).
""")

R("""| `runs/final/` | the final full build (bodies, object, imports, theorem, typing, verdict `-O3 --no-fallback`): `build_receipt.json`, `gpu_mm_grid_proved.so`, stage logs |
""", """| `runs/final/` | the final full build (all seven stages: bodies, object, imports, shared-image, theorem, typing, verdict `-O3 --no-fallback`): `build_receipt.json`, `gpu_mm_grid_proved.so`, stage logs |
""")

R("""| `mutants.py`, `receipts/mutants.json`, `mutants/m01` … `mutants/m20` | 20 deliberately wrong variants, all rejected |
""", """| `mutants.py`, `receipts/mutants.json`, `mutants/m01` … `mutants/m20` | 20 deliberately wrong variants, all rejected: 12 theory mutants (m01–m10, m19, m20) and 8 oracle mutants (m11–m18). Each `mutants/mNN/` folder holds the mutated crate files and `check_output.txt`; each mutant's edit, command, exit code and first error line are in `receipts/mutants.json` |
""")

R("""| `runs/r01`–`r06`, `runs/final-v1`, `mutants-v1/`, `receipts/*-v1.*`, `work/` | history: development runs, and a first complete pass made before the `stride_trips` export and the tile-cover / sm_75-bound / ceiling-division theorems were added (kept because nothing may be deleted; superseded by the files above) |
""", """| `extras/tilemap/` (`src/TileMap.antt`; `src/GpuGrid.antt`, a byte copy of the theory; `src/Lib.antt`), `receipts/v2/tilemap_check.txt`, `receipts/v2/tilemap_dual_kernel.txt` | added after review: `tile_map_into` and `tile_map_decode_encode`, proved over the unchanged theory (a separate AnTT project in the pattern of `extras/sentinels`) |
| `extras/tilemap-mutants/` (`run_mutants.py`, version 2, and `run_mutants_v1.py`; `run_02.log` with `control-r2/`, `m01-r2`–`m06-r2`, `cache-shared-r2/`; run 1's `run_01.log`, `control/`, `m01`–`m06`, `cache-shared/`), `receipts/v2/extras_mutants.json`, `receipts/v2/extras_mutants_run1.json` | added after review: 6 wrong variants of the two new theorems (3 each), all rejected by a proof failure in run 2, and an unmutated control, accepted. Run 1 is kept but does not count: it also rejected all six, but m01 and m04 only through a Scope error (`≤` was not imported) |
| `receipts/v2/` | receipts added after review; the files directly in `receipts/` are unchanged |
| `verify/` | the independent verifier's evidence (see *Independent verification (2026-12-27)*); `receipts/v2/review_verdict_m1-grid.json` is a byte copy of its structured verdict for this module |
| `runs/r01`–`r06`, `runs/final-v1`, `mutants-v1/`, `receipts/*-v1.*`, `work/` | history: development runs, and a first complete pass made before the `stride_trips` export and the tile-cover / sm_75-bound / ceiling-division theorems were added (kept because nothing may be deleted; superseded by the files above) |
| `README_v1.md`, `extras/review_tools/apply_readme_review.py` | this README as it was before the review changes, and the script that applied them |
| `extras/tilemap/cache-dev/`, `extras/tilemap/dev_check_01.txt`, `extras/tilemap/dual_kernel_01.txt`, `extras/.stmts_tmp.txt` | working files of the review changes: the brand-new cache that the receipted check created and used, the raw outputs copied into `receipts/v2/`, and a scratch listing of the theory's statements (kept because nothing may be deleted) |
""")

R("""| `warp_of t`, `lane_of t`, `warps_per_cta nt` | `t / 32`, `t % 32`, `(nt + 31) / 32` | warps of consecutive linear ids, warp size 32 |
""", """| `warp_of t`, `lane_of t`, `warps_per_cta nt` | `t / 32`, `t % 32`, `(nt + 31) / 32` | warps of consecutive linear ids, warp size 32 (that `lane_of t` is `%laneid` is a modelling assumption; see *Limits*) |
""")

R("""| `lane_mask nt w` | `2 ^ active_lanes nt w - 1` | launch lane mask of warp w |
""", """| `lane_mask nt w` | `2 ^ active_lanes nt w - 1` | mask of the threads that exist in warp w (not `__activemask()` and not `%lanemask_*`; see *Limits*) |
""")

R("""## Theorems (all `pub` in `GpuGrid.antt`; every one is general over all extents)

Required items 1–7 of the module brief are marked **[R1]** … **[R7]**.
""", """## Theorems (all `pub` in `GpuGrid.antt`; every one is general over all extents except `sm75_launch_exceeds_u64`, a statement about one concrete launch)

Required items 1–7 of the module brief are marked **[R1]** … **[R7]**. Each plain-English entry keeps the
hypotheses of its AnTT statement (bounds such as l < 32, t < T or P ≥ 1 are written out).
""")

R("""| `thread_linear_injective` | in-range coordinates with the same linear id are equal |
""", """| `thread_linear_injective` | coordinates with tx1, tx2 < ntx and ty1, ty2 < nty and the same linear id are equal (tz needs no bound) |
""")

R("""| `global_split_join`, `global_id_injective` | g / T = c and g % T = t when t < T; equal global ids name the same (c, t) |
""", """| `global_split_join`, `global_id_injective` | for t < T: g / T = c and g % T = t; for t1, t2 < T: equal global ids name the same (c, t) |
""")

R("""| `warp_lane_compose`, `warps_per_cta_ceiling` | (w, l) with l < 32 is thread 32w + l; T ≤ 32·W < T + 32 (W is the ceiling) |
""", """| `warp_lane_compose`, `warps_per_cta_ceiling` | for l < 32, thread 32w + l has warp w and lane l; T ≤ 32·W < T + 32 for W = warps_per_cta T (W is the ceiling) |
""")

R("""| `lane_mask_bit_clear`, `lane_mask_high_bits`, `bit_ones`, `bit_lt_two` | the bit is 0 otherwise; bits ≥ 32 are 0; bit l of 2^m − 1 is 1 iff l < m |
""", """| `lane_mask_bit_clear`, `lane_mask_high_bits`, `bit_ones`, `bit_lt_two` | for l < 32 and T ≤ 32w + l the bit is 0; for l ≥ 32 bit l of the mask is 0; bit l of 2^m − 1 is 1 iff l < m; every bit is 0 or 1 |
""")

R("""| `lane_mask_beyond`, `lane_mask_partial`, `lane_mask_last` | warps past the CTA have mask 0; warp T / 32 has mask 2^(T mod 32) − 1 |
""", """| `lane_mask_beyond`, `lane_mask_partial`, `lane_mask_last` | for w ≥ warps_per_cta T the mask is 0; for w = T / 32 it is 2^(T mod 32) − 1; for T ≥ 1 the last warp, w = warps_per_cta T − 1, has mask 2^(T − 32w) − 1 |
""")

R("""| `warps_partition_cta`, `active_upto_eq` | the warps' active lanes add up to exactly T |
""", """| `warps_partition_cta`, `active_upto_eq` | the first n warps hold min(32n, T) threads, so the active lanes of warps 0 … warps_per_cta T − 1 add up to exactly T |
""")

R("""| `thread_in_own_mask`, `mask_bit_names_thread` | every thread's own lane bit is set in its warp's mask, and every set bit names an existing thread with that warp and lane |
""", """| `thread_in_own_mask`, `mask_bit_names_thread` | for t < T, bit lane(t) of the mask of warp(t) is set; for l < 32, if bit l of warp w's mask is set then thread 32w + l exists (32w + l < T) and has warp w and lane l |
""")

R("""| `stride_unique`, `stride_canonical` | the pair is (k mod P, k div P) |
""", """| `stride_unique`, `stride_canonical` | for g1, g2 < P, equal indices g1 + j1·P = g2 + j2·P give equal pairs; for g < P, (g + j·P) mod P = g and (g + j·P) div P = j, so the pair is (k mod P, k div P) |
""")

R("""| `stride_trips_spec` | j < `stride_trips n P g` iff g + j·P < n (the trip count of thread g's loop) |
""", """| `stride_trips_spec` | for P ≥ 1: j < `stride_trips n P g` iff g + j·P < n (the trip count of thread g's loop, for every g, g ≥ n included) |
""")

R("""| `stride_trips_none`, `ceil_div_exact`, `ceil_div_inexact`, `ceil_div_inexact_lt` | the trip count as the oracle computes it: 0 if g ≥ n, else ⌈(n − g) / P⌉ |
""", """| `stride_trips_none`, `ceil_div_exact`, `ceil_div_inexact`, `ceil_div_inexact_lt` | the trip count as the oracle computes it, for P ≥ 1: 0 if g ≥ n; otherwise ⌈(n − g) / P⌉, because (r + P − 1) / P is r / P when P divides r and r / P + 1 when it does not, and then r / P < r |
""")

R("""| `tile_map_cover` | every (row, col) below (ncy·nty, ncx·ntx) is reached (with injectivity: a bijection) |
""", """| `tile_map_cover` | every (row, col) with row < ncy·nty and col < ncx·ntx decodes to in-range coordinates (row / nty < ncy, row % nty < nty, col / ntx < ncx, col % ntx < ntx) that encode back to it. With `tile_map_into` and `tile_map_decode_encode` (proved after review; next table) the tile map is a bijection between the box and the matrix |
""")

R("""| `u32_mul_le`, `mul_fits_iff`, `in_volume_iff`, `fits_after_iff`, `linear3_steps`, `div_div_volume`, `pow2_below_32` | arithmetic facts that `Lib.antt` uses to answer the oracle's overflow and guard goals |
""", """| `u32_mul_le`, `mul_fits_iff`, `in_volume_iff`, `fits_after_iff`, `linear3_steps`, `div_div_volume`, `pow2_below_32` | arithmetic facts that `Lib.antt` uses to answer the oracle's overflow and guard goals |

### Added after review (`extras/tilemap/src/TileMap.antt`, over the unchanged theory)

| AnTT name | In plain words |
|---|---|
| `tile_map_into` | for cx < ncx, cy < ncy, tx < ntx and ty < nty: row = nty·cy + ty < ncy·nty and col = ntx·cx + tx < ncx·ntx (in-range tile coordinates land inside the matrix) |
| `tile_map_decode_encode` | for tx < ntx and ty < nty: row / nty = cy, row % nty = ty, col / ntx = cx and col % ntx = tx (decoding the (row, col) of in-range coordinates gives them back; cx and cy need no bound) |

With `tile_map_cover` these make the tile map (cy, ty, cx, tx) ↦ (row, col) and the decode
(row, col) ↦ (row / nty, row % nty, col / ntx, col % ntx) two-sided inverses between the box
cy < ncy, ty < nty, cx < ncx, tx < ntx and the matrix row < ncy·nty, col < ncx·ntx, which is what "bijection"
means here (that last step is the definition, read off the three statements, not a further theorem). The project
`extras/tilemap` follows `extras/sentinels`: its `src/GpuGrid.antt` is a byte copy of the frozen theory (sha256
`1dbcc200…f659`; `receipts/v2/theory_copy_sha256.txt`), imported as `gpumodel.GpuGrid`, and `src/TileMap.antt`
holds the two lemmas. From a brand-new cache: {TM_DECLS} declarations admitted, 0 rejected, 0 with holes, no warning
(`receipts/v2/tilemap_check.txt`); then `antt-core --kernel both`: {TM_ITEMS} items in {TM_MODULES} modules, `passed`,
`ANTT_CORE_DUAL_RC=0` (`receipts/v2/tilemap_dual_kernel.txt`). Six wrong variants (three per theorem: off-by-one
bounds, wrong extents, a dropped hypothesis, swapped components) are all rejected by a proof failure, and an
unmutated control run with the same command and cache is accepted (`receipts/v2/extras_mutants.json`, run 2; the
table below is generated from it). Run 1 (`receipts/v2/extras_mutants_run1.json`) is kept but does not count: two
of its six rejections came from a missing import of `≤`, not from the false statement.

{MUT_TABLE}

The comment at `GpuGrid.antt:572-573` ("with injectivity, the tile map is a bijection") is now backed by these
lemmas; the comment itself is frozen with the theory.
""")

R("""## The proved oracle (`gpu_mm_grid.rt`, `runs/final/gpu_mm_grid_proved.so`)
""", """## The oracle (`gpu_mm_grid.rt`: proved; `runs/final/gpu_mm_grid_proved.so`: tested)
""")

R("""u64 results, `0xFFFFFFFF` for u32 results). The build proves every body against its clause, including the
absence of overflow, underflow and division by zero.
""", """u64 results, `0xFFFFFFFF` for u32 results). Rattle proves every source body against its clause, including the
absence of overflow, underflow and division by zero. These proofs are about the Rattle source (its MIR); the
compiled library is covered by the native test, not by a proof (see *Proved versus tested*).
""")

R("""**A valid result never equals its sentinel (proved).** `extras/sentinels/src/Sentinels.antt` imports the theory
unchanged (its `src/GpuGrid.antt` is a byte copy of `GpuGrid.antt`) and proves, under the validity test of each
contract, that the theory value is below the sentinel: `thread_linear_below_sentinel` and
`cta_linear_below_sentinel` (t < T ≤ 2⁶⁴ − 1), `thread_coords_below_sentinel` (x, y, z below ntx, nty, ntz ≤ 2³² − 1),
`global_id_below_sentinel`, `stride_below_sentinel`, `stride_trips_le` (a thread runs at most n trips) and
`stride_trips_below_sentinel`. It is checked from a fresh cache and by both kernels
(`receipts/sentinels_dual_kernel.txt`). With each exact contract this gives result ≠ sentinel on valid input;
`lane_mask` and `active_lanes` are total and fit in u32 (`lane_mask_lt`; `active_lanes` is `min 32 …` by definition).
""", """**A valid result never equals its sentinel.** `extras/sentinels/src/Sentinels.antt` imports the theory
unchanged (its `src/GpuGrid.antt` is a byte copy of `GpuGrid.antt`) and proves, under the validity test of each
contract, that the theory value is below the sentinel: `thread_linear_below_sentinel` and
`cta_linear_below_sentinel` (in-range coordinates and T ≤ 2⁶⁴ − 1 give t < T ≤ 2⁶⁴ − 1),
`thread_coords_below_sentinel` (t < T and ntx, nty, ntz ≤ 2³² − 1 give x < ntx, y < nty, z < ntz),
`global_id_below_sentinel` (g ≤ 2⁶⁴ − 2), `stride_below_sentinel` (p ≥ 1 and k < 2⁶⁴ − 1), `stride_trips_le`
(for p ≥ 1 a thread runs at most n trips) and `stride_trips_below_sentinel` (p ≥ 1 and n < 2⁶⁴ − 1). It is checked
from a fresh cache and by both kernels (`receipts/sentinels_dual_kernel.txt`). Combining these lemmas with each
exact contract gives result ≠ sentinel on valid input; that last step is an argument made here, outside the proof
system (the contract is a Rattle fact, the lemma an AnTT fact). `lane_mask` and `active_lanes` are total and fit
in u32 (`lane_mask_lt`; `active_lanes` is `min 32 …` by definition).
""")

R("""| `receipts/dual_kernel.txt` | `antt_check.sh --fresh --dual`: 100 declarations admitted with no hole under a brand-new cache (all 23 dependency modules elaborated again), then `antt-core --kernel both`: 3,550 kernel items (24 modules) checked by the main kernel and by the proved kernel; ends `passed` / `ANTT_CORE_DUAL_RC=0` |
""", """| `receipts/dual_kernel.txt` | `antt_check.sh --fresh --dual`: 100 declarations admitted with no hole under a brand-new cache (all 23 dependency modules elaborated again), then `antt-core --kernel both`: 3,550 kernel items (24 modules) checked by both of its kernels (`new` and `proved`); ends `passed` / `ANTT_CORE_DUAL_RC=0`. Native ℕ code answered for 1,125 of the items (see *Trusted base*) |
""")

R("""| `receipts/sentinels_dual_kernel.txt` | `extras/sentinels` (theory + `Sentinels.antt`) from a brand-new cache: 107 declarations admitted with no hole, then `antt-core --kernel both`: 3,571 items (26 modules) checked by both kernels; ends `passed` / `ANTT_CORE_DUAL_RC=0` |
""", """| `receipts/sentinels_dual_kernel.txt` | `extras/sentinels` (theory + `Sentinels.antt`) from a brand-new cache: 107 declarations admitted with no hole, then `antt-core --kernel both`: 3,571 items (26 modules) checked by both kernels; ends `passed` / `ANTT_CORE_DUAL_RC=0`. Native ℕ code answered for 1,139 of the items |
""")

R("""| `receipts/mutants.json` | 20 mutants, 20 REJECTED, 0 accepted; for each: the edit, the command, the exit code and the first error line |
""", """| `receipts/mutants.json` | 20 mutants (12 theory: m01–m10, m19, m20; 8 oracle: m11–m18), 20 REJECTED, 0 accepted; for each: the edit, the command, the exit code and the first error line |
""")

R("""| `receipts/native_test_sensitivity.json` | the same test against `sensitivity/wrong_oracle.c` (6 deliberate bugs, 10 correct exports): every broken export shows mismatches (328,493 in all), every correct one shows none |
""", """| `receipts/native_test_sensitivity.json` | the same test against `sensitivity/wrong_oracle.c` (6 deliberate bugs, 10 correct exports): every broken export shows mismatches (328,493 in all), every correct one shows none |
| `receipts/v2/tilemap_check.txt` | added after review: `extras/tilemap` checked from a brand-new cache: {TM_DECLS} declarations admitted (the theory's 100 and the 2 new ones), 0 rejected, 0 with holes, no warning |
| `receipts/v2/tilemap_dual_kernel.txt` | then `antt-core --kernel both` over that cache: {TM_ITEMS} items ({TM_MODULES} modules) checked by both kernels; ends `passed` / `ANTT_CORE_DUAL_RC=0`. Native ℕ code answered for {TM_NATIVE} of the items |
| `receipts/v2/extras_mutants.json` | run 2: {MUT_TOTAL} mutants of the two new theorems (3 per theorem), {MUT_REJ} REJECTED by a proof failure (a `TypeMismatch` or `TacticRefused` in the mutated module), 0 accepted; the unmutated control {CTL}; for each: the edit, a counterexample evaluated in Python, the command, the exit code, the error kind and the first error line |
| `receipts/v2/extras_mutants_run1.json` | run 1, superseded: the same six were rejected, but m01 and m04 only by a Scope error, because their edit used `≤` without importing it |
| `receipts/v2/theory_copy_sha256.txt` | sha256 of the frozen theory and of every copy of it that the review work checked: all equal |
| `receipts/v2/review_verdict_m1-grid.json` | a byte copy of the independent verifier's structured verdict for this module |
""")

R("""### Mutants (`mutants.py`; each one a single edit in its own copy `mutants/mNN/`)

Theory mutants are checked by""", """### Mutants (`mutants.py`; each one a single edit in its own copy `mutants/mNN/`)

There are 12 theory mutants (m01–m10, m19, m20) and 8 oracle mutants (m11–m18). Each folder `mutants/mNN/` holds
the mutated crate files and `check_output.txt`; the edit, the command, the exit code and the first error line of
every mutant are recorded in `receipts/mutants.json`.

Theory mutants are checked by""")

R("""by thread, global ids as positions in the launch order, the sm_75 limits from the 7.5 table. Part 1 is
""", """by thread, global ids as positions in the CTA-major enumeration of (CTA, thread) pairs (CUDA defines no order in
which CTAs are launched or run; the comment at `test_native.py:238` says "launch order" in this sense, and the
script is left unchanged), the sm_75 limits from the 7.5 table. Part 1 is
""")

R("""| **total** | | | **16,837,931 cases, 0 mismatches** |
""", """| **total** | | | **16,837,931 cases, 0 mismatches** |

The test compares the compiled library with the reference: it is evidence about the `.so`, not a proof.
**Coverage note (from the independent review).** The random part's near-limit extents give T = 2⁶⁴ or
T ≤ 2⁶⁴ − 2³³ + 1, so the test never targets the boundary T = 2⁶⁴ − 1 of `gpu_mm_grid_thread_linear` /
`_cta_linear` exactly. That boundary is covered by the contract proof and by the verifier's hand-computed spot
check (`verify/spot_check.txt`, extents 3570783445 × 1722007169 × 3 = 2⁶⁴ − 1), not by this test.
""")

R("""* **Proved (AnTT, both kernels):** every theorem in `GpuGrid.antt`, standalone from a fresh cache, by the main
  kernel and by `antt-core`'s proved kernel (`receipts/dual_kernel.txt`); and the seven sentinel-distinctness
  theorems of `extras/sentinels` (`receipts/sentinels_dual_kernel.txt`).
* **Proved (Rattle):** each export's body meets its `ensures` clause, is total, and has no overflow, underflow
  or division by zero; 12 goals are answered by hand in `Lib.antt` with lemmas of the theory, the rest by the
  default tactic; the AnTT kernel checks all of it (`runs/final/build_receipt.json`). The verdict is about the
  Rattle source and its MIR: as the verdict itself says, no theorem covers the executable, which also trusts
  the backend, the link and libc.
* **Tested, not proved:** that the compiled `.so` computes what the contracts say (16.8 M cases, 0 mismatches),
  and that the test can see bugs at all (`receipts/native_test_sensitivity.json`).
* **Neither:** agreement with real hardware (the suite's silicon step); the correctness of the Rattle compiler,
  the AnTT checkers and the CUDA documentation themselves.
""", """* **Proved (AnTT), given the trusted base below:** every theorem in `GpuGrid.antt`, standalone from a fresh
  cache, by `antt check` and then by both kernels of `antt-core` (`receipts/dual_kernel.txt`); the seven
  sentinel-distinctness theorems of `extras/sentinels` (`receipts/sentinels_dual_kernel.txt`); and, after review,
  the two tile-map theorems of `extras/tilemap` (`receipts/v2/tilemap_check.txt`,
  `receipts/v2/tilemap_dual_kernel.txt`).
* **Proved (Rattle), about the source:** each export's source body meets its `ensures` clause, is total, and has
  no overflow, underflow or division by zero; 12 goals are answered by hand in `Lib.antt` with lemmas of the
  theory, the rest by the default tactic; the AnTT kernel checks all of it (`runs/final/build_receipt.json`). The
  verdict is about the Rattle source and its MIR; its `.axioms` file lists no axiom.
* **Tested, not proved: the compiled library.** That `runs/final/gpu_mm_grid_proved.so` computes what the
  contracts say is **tested** against an independent Python reference (16,837,931 cases, 0 mismatches,
  `receipts/native_test.json`; re-run by the verifier, `verify/native_test.json`), and the test is shown to catch
  bugs (`receipts/native_test_sensitivity.json`). It is **not proved**: Rattle's verdict says "No theorem covers
  the executable. It also trusts the backend, the link, libc and all other code in the image."
  (`runs/final/verdict.stderr:280`), and its object stage says "this code is specialized, so no theorem covers
  it" (`runs/final/build_receipt.json`).
* **Sampled on silicon, not proved:** thread linearisation, `%laneid` = linear thread id mod 32, and the oracles
  `thread_linear` / `lane` / `warp`, on one GTX 1650 by the suite's silicon step (test T7; see the third point at
  the top).
* **Neither:** agreement with any other device or driver, the GTX 1660 SUPER included; whether `__activemask()`
  equals `lane_mask` at kernel entry (see *Limits*); and the correctness of the trusted base below.

### Trusted base

The proofs above rely on the following without proving them.

* **AnTT's checkers:** `antt check` (elaborator, kernel and cache) and the independent checker `antt-core` with
  both of its kernels (reported as `new` and `proved` in the receipts).
* **AnTT's native ℕ extension.** Every check here runs with native code for the natural numbers turned on
  (`"native-extensions": ["nat"]` in each `antt-project.json`; `--allow-native-ext nat` for `antt-core`), and
  **both kernels accept answers that this native (Rust) code computes** for ℕ operations. AnTT's documentation
  (`antt/docs/native-extensions.md` in the Rattle repository on geth, `/var/tmp/rattle-cdylib-verdict-20261225/repo`)
  says that enabled extensions are trusted; per that page the main kernel is trusted to keep the extension's
  duties, and the proved kernel checks the laws of each native operation where it is bound. The receipts count
  the items:
  `receipts/dual_kernel.txt`: "items that took an answer from native code: 1125" of 3,550 items (the main check
  reports that native code "answered in the checks of 869 kernel item(s)"); `receipts/sentinels_dual_kernel.txt`:
  1,139 of 3,571 (main check 883); `receipts/v2/tilemap_dual_kernel.txt`: {TM_NATIVE} of {TM_ITEMS} (main check
  {TM_MAIN_NATIVE}). These results hold only if that native code is correct.
* **Rattle:** the pinned compiler `rattle-cdylib` (sha256 `e3139e4e…67ae`, `compiler_sha256` in
  `runs/final/build_receipt.json`) with its front end (source to MIR, reading contracts), its program logic and
  its core-library contracts (`core.contracts` and the other `core_inputs` hashes in the same receipt), which
  Rattle's `rattle/docs/THREAT_MODEL.md` (same repository) lists as trusted.
* **For the `.so` only:** the Rattle backend, the link and libc (and all other code in the image), as the verdict
  says. The native test covers them; no proof does.
* **The specification:** NVIDIA's documentation (the PTX ISA and the CUDA C++ Programming Guide for compute
  capability 7.5), as read when the model was written, and the modelling assumptions named under *Limits*
  (warps are consecutive linear ids; `%laneid` is the linear thread id mod 32).
""")

R("""* `warp_of t = t / 32` is the *logical* warp of the Programming Guide's partition rule (consecutive linear thread
  ids, the first warp holding thread 0). PTX's `%warpid` is a different, volatile identifier of the hardware warp
  slot and is not modelled; `%laneid` corresponds to `lane_of` of the linear thread id.
* `lane_mask` is the launch-time mask (the lanes whose threads exist). Masks after divergence, early exit or
  `__activemask()` inside branches belong to the warp and SIMT modules.
""", """* `warp_of t = t / 32` is the *logical* warp of the Programming Guide's partition rule (consecutive linear thread
  ids, the first warp holding thread 0). PTX's `%warpid` is a different, volatile identifier of the hardware warp
  slot and is not modelled.
* **Modelling assumption: `%laneid` is `lane_of t` = t mod 32** for the linear thread id t. It is the usual
  working assumption, but no NVIDIA text states it: the Programming Guide fixes which threads form a warp
  (consecutive ids, the first warp holding thread 0), and the PTX ISA says only that `%laneid` is the lane within
  the warp, from 0 to `WARP_SZ` − 1. Nothing in this folder tests it. It is listed for the silicon step, whose test
  T7 checked it on one GTX 1650 for 13 launch configurations (sampled evidence; see the top).
* `lane_mask T w` is the mask of the threads that **exist** in warp w (bit l is set iff thread 32w + l exists). It
  is not a model of `__activemask()`: the Programming Guide defines that as the mask of the currently active
  threads and does not promise that it equals every existing thread, even at kernel entry, under independent
  thread scheduling (sm_70 and later). Nor is it one of PTX's `%lanemask_eq` / `_le` / `_lt` / `_ge` / `_gt`
  registers, which are per-thread masks relative to the thread's own `%laneid`. The comment at `GpuGrid.antt:355`
  ("the mask that __activemask() / %lanemask-style code sees at launch") is wrong on this point; it stays because
  the theory's bytes are frozen with their receipts, and this README supersedes it. Reading `lane_mask` as the
  active mask at launch would be an assumption for the silicon step. Masks after divergence or early exit belong
  to the warp and SIMT modules.
""")

R("""* `sm75_launch_exceeds_u64` is about the documented launch limits; whether a driver accepts such a launch was not
  tried.
""", """* `sm75_launch_exceeds_u64` is about the documented launch limits; whether a driver accepts such a launch was not
  tried.
* The theory's header comment (`GpuGrid.antt:6-7`) says the model is the hierarchy "as Turing sm_75 (GTX 1650 /
  GTX 1660 SUPER) implements it". Only NVIDIA's documentation for compute capability 7.5 supports that wording;
  the comment is frozen with the theory, and the wording at the top of this README supersedes it.
""")

R("""python3 -I $M/mutants.py --suffix -again   # mutants into new folders; rewrites receipts/mutants.json (needs ~50 MB)
```
""", """python3 -I $M/mutants.py --suffix -again   # mutants into new folders; rewrites receipts/mutants.json (needs ~50 MB)
# (receipts/mutants.json is a certified receipt: copy it aside before re-running mutants.py)
P=$M/extras/tilemap; C=$P/cache-fresh-$(date +%s%N)                   # review lemmas: a brand-new cache ...
(cd $P && ANTT_CACHE_DIR=$C $W/tools/gate.sh antt /mnt/geth-vol1/dot-rattle-core-prep.ZVlEyG/source/rattle/build/cargo/release/antt check -j 1 src)
$W/tools/gate.sh antt /mnt/geth-vol1/gram-upgrade.4WrPYF/corebuild/release/antt-core --kernel both --allow-native-ext nat --hashes $C   # ... then both kernels
$W/tools/gate.sh antt python3 -I $M/extras/tilemap-mutants/run_mutants.py --inside-gate --suffix -again   # 6 mutants + control in new folders; writes receipts/v2/extras_mutants-again.json
```
""")

NEW_FILES = ["extras/tilemap/antt-project.json", "extras/tilemap/src/Lib.antt", "extras/tilemap/src/GpuGrid.antt",
             "extras/tilemap/src/TileMap.antt", "extras/tilemap-mutants/run_mutants.py",
             "receipts/v2/tilemap_check.txt", "receipts/v2/tilemap_dual_kernel.txt", "receipts/v2/extras_mutants.json",
             "receipts/v2/extras_mutants_run1.json", "extras/tilemap-mutants/run_mutants_v1.py",
             "extras/tilemap-mutants/run_01.log", "extras/tilemap-mutants/run_02.log",
             "receipts/v2/theory_copy_sha256.txt", "receipts/v2/review_verdict_m1-grid.json", "README_v1.md",
             "extras/review_tools/apply_readme_review.py"]
VERIFY_FILES = ["verify/rebuild/gpu_mm_grid_proved.so", "verify/rebuild/build_receipt.json", "verify/rebuild.log",
                "verify/dual_kernel.txt", "verify/sentinels_dual_kernel.txt", "verify/native_test.json",
                "verify/native_test_seed777.json", "verify/spot_check.txt", "verify/my_mutants.json"]


def sha_block(paths):
    return "".join(f"{sha(p)}  {p}\n" for p in paths) if not DRY else "".join(f"?  {p}\n" for p in paths)


def tail_sections(n):
    return f"""
## Independent verification (2026-12-27)

An independent verifier re-checked this module after it was built and found nothing blocking (overall verdict:
confirmed with notes; `receipts/v2/review_verdict_m1-grid.json`). Its evidence is in `verify/`:

| Check | Result | Files |
|---|---|---|
| Rebuild | `build_crate.py` re-ran all seven stages (bodies, object, imports, shared-image, theorem, typing, verdict `-O3 --no-fallback`): passed, empty forbidden-token scan, `unproved_option_used: false`, the same source, spec and proof hashes. The library is **byte-identical** to `runs/final` (sha256 `628de1d8…b32a`), and so is its `.axioms` file, which lists no axiom | `verify/rebuild/`, `verify/rebuild.log` |
| Dual kernel | `antt_check.sh --fresh --dual` reproduced `receipts/dual_kernel.txt` line for line: 100 declarations admitted, 0 holes, 23 dependency modules elaborated again, then `antt-core --kernel both`: 24 modules, 3,550 items, passed, `ANTT_CORE_DUAL_RC=0` (native code answered for 1,125 items). `extras/sentinels` from a fresh cache: 107 declarations, 0 holes, 26 modules, 3,571 items, passed | `verify/dual_kernel.txt`, `verify/antt/`, `verify/sentinels_dual_kernel.txt`, `verify/sentinels/` |
| Extra mutants | 5 new wrong oracle bodies (an overflowing `warps_per_cta`, an off-by-one at the `thread_linear` validity boundary, a wrong sm_75 z limit, a missing division-by-zero guard, a wrong `stride_trips` sentinel branch): **5 of 5 rejected** at the theorem stage (exit 1, not the gate's 75) | `verify/my_mutants.json`, `verify/my_mutants.py`, `verify/my_mutants.log`, `verify/mutants/v01`–`v05` |
| Native re-test | `python3 -I test_native.py` against the rebuilt library: **16,837,931 cases, 0 mismatches**, per-export counts identical to `receipts/native_test.json`; a second run with seed 777 and 300,000 random cases per group: 6,897,931 cases, 0 mismatches; 70 values worked out by hand from the CUDA definitions all matched, including the boundary T = 2⁶⁴ − 1 | `verify/native_test.json`, `verify/native_test.log`, `verify/native_test_seed777.json`, `verify/spot_check.txt`, `verify/spot_check.py` |
| Statement audit | 20 audit entries (the theorem groups, the sentinel lemmas and the oracle contracts of all 16 exports): **20 of 20 confirmed**; every cited line number is correct, nothing is vacuous, and no definition bakes in its answer; every `ensures` clause pins its result exactly | `receipts/v2/review_verdict_m1-grid.json` (`theorem_audit`) |
| Receipts and README | every README number matched a receipt, all 17 listed sha256 values verified, and the four prior-art citations are accurate | `verify/dot_wca_README.md` (its copy of one cited README) |
| Findings | 7: 1 should-fix (about the builder's structured report, not a file here) and 6 notes (README and theory-comment wording, the trusted base, and one missing lemma); 6 suggested README fixes | all addressed below |

sha256 of the verifier's main files:

```
{sha_block(VERIFY_FILES)}```

## Changes after review

Nothing that the receipts in `receipts/` certify was changed: `GpuGrid.antt`, `gpu_mm_grid.rt`, `SpecLib.antt`,
`Lib.antt`, `crate.json`, `runs/`, `mutants/` and the files directly in `receipts/` are byte-for-byte as built (the
17 hashes under *sha256 of the deliverables* still hold), and no test or harness script was changed. New proofs are
in new folders that import the unchanged theory; new receipts are in `receipts/v2/`. The README as it was before
these changes is `README_v1.md`; `extras/review_tools/apply_readme_review.py` applied the changes.

| # | Finding (severity) | What was done |
|---|---|---|
| 1 | The builder's structured report gave the mutant split as "10 theory, 10 oracle"; it is 12 theory and 8 oracle. The report also said that each `mutants/mNN/` folder records the edit, command, exit code and first error line (should fix) | README fixed: the split (theory m01–m10, m19, m20; oracle m11–m18) is stated in *Files*, *Receipts* and *Mutants*, which also say that the folders hold the mutated files and `check_output.txt` while each mutant's edit, command, exit code and first error line are in `receipts/mutants.json`. The structured report is not a file in this folder and could not be edited from here; this README and `receipts/mutants.json` supersede it |
| 2 | The theory comment at `GpuGrid.antt:355` and `README_v1.md` lines 217-218 tie `lane_mask` to `__activemask()` and `%lanemask` (note) | README fixed: `lane_mask` is described only as the mask of the threads that exist (model table, *Limits*); *Limits* says why it is neither `__activemask()` nor `%lanemask_*`, and that reading it as the active mask at launch would be an assumption for the silicon step. The comment is frozen and superseded |
| 3 | `README_v1.md` line 216 states `%laneid` = `lane_of` of the linear id as a fact (note) | README fixed: it is a named modelling assumption in *Limits* (and in the model table and the trusted base), listed for the silicon step, whose test T7 has checked it on one GTX 1650 (sampled, not proof) |
| 4 | The README calls the tile map a bijection, but no theorem states that in-range coordinates land inside the matrix (note) | Lemma added: `tile_map_into`, plus `tile_map_decode_encode`, in `extras/tilemap/src/TileMap.antt` over a byte copy of the theory; fresh-cache check {n['TM_DECLS']} declarations, 0 holes; both kernels pass, {n['TM_ITEMS']} items (`receipts/v2/tilemap_check.txt`, `receipts/v2/tilemap_dual_kernel.txt`); {n['MUT_REJ']} of {n['MUT_TOTAL']} mutants rejected by a proof failure and the control accepted (`receipts/v2/extras_mutants.json`, run 2; run 1 is kept as `extras_mutants_run1.json` and does not count, because two of its rejections were Scope errors from a missing import of `≤`). The `tile_map_cover` row now names the three statements that make the bijection |
| 5 | `README_v1.md` line 11 and `GpuGrid.antt:6-7` say the model is the hierarchy "as Turing sm_75 … implements it" (note) | README fixed: "as NVIDIA documents it for compute capability 7.5 (Turing sm_75)". The suggested "agreement with GTX 1650 / 1660 SUPER silicon is not yet checked" would no longer be accurate: the suite's silicon run of 02:28 UTC passed T7 on one GTX 1650, comparing this module's oracles with 133,149 thread records. So the README says that nothing in this folder ran on a GPU, cites that run with its limits (one device, one driver, sampled), and says that no GTX 1660 SUPER was run. The theory comment is frozen and superseded (*Limits*) |
| 6 | The trusted base leaves out AnTT's native ℕ extension (note) | README fixed: new *Trusted base* section. It says that both kernels accept answers from native ℕ code and gives the counts from each dual-kernel receipt (1,125 of 3,550; 1,139 of 3,571; {n['TM_NATIVE']} of {n['TM_ITEMS']}). It also names the pinned Rattle compiler, its core-library contracts and, for the `.so`, the backend, the link and libc |
| 7 | `README_v1.md` line 174 says the reference computes global ids "as positions in the launch order", but CUDA defines no CTA launch order (note) | README fixed: "positions in the CTA-major enumeration of (CTA, thread) pairs". The same loose phrase in the comment at `test_native.py:238` is documented here and left as it is: no script change was asked for, and the script's sha256 is listed above |
| 8 | Coverage (from the verifier's native re-test): the native test never targets T = 2⁶⁴ − 1 exactly | Documented limit, under *Native test*: that boundary is covered by the contract proof and by the verifier's spot check, not by the test. The script was not changed |
| 9 | Every plain-English claim must keep the hypotheses of its AnTT statement (requirement for this revision) | README fixed: the rows for `thread_linear_injective`, `global_id_injective`, `warp_lane_compose`, `lane_mask_bit_clear`, `lane_mask_beyond` / `_last`, `active_upto_eq`, `thread_in_own_mask` / `mask_bit_names_thread`, `stride_unique` / `stride_canonical`, `stride_trips_spec`, `stride_trips_none` / `ceil_div_*` and `tile_map_cover`, and the sentinel lemmas, now carry their hypotheses (for example P ≥ 1, t1, t2 < T, l < 32), and the headline "general over all extents" names its one exception |
| 10 | The compiled library's status (requirement for this revision) | README fixed: the top section, *The oracle* and *Proved versus tested* say that the `.so` is tested against an independent reference, not proved, and quote the verdict's own statement that no theorem covers the executable. The *Files* row for `runs/final/` now lists all seven build stages |
"""


def main():
    if not os.path.exists(os.path.join(M, "README_v1.md")):
        raise SystemExit("README_v1.md missing: copy the README first")
    text = open(os.path.join(M, "README.md"), encoding="utf-8").read()
    if text != open(os.path.join(M, "README_v1.md"), encoding="utf-8").read():
        raise SystemExit("README.md differs from README_v1.md: these edits apply to the v1 text only")
    bad = [(i, text.count(o)) for i, (o, _) in enumerate(EDITS) if text.count(o) != 1]
    if bad:
        raise SystemExit(f"passages that do not occur exactly once (index, count): {bad}")
    print(f"{len(EDITS)} passages each occur exactly once")
    if DRY:
        return 0
    n = numbers()
    for o, new in EDITS:
        text = text.replace(o, new.format(**n) if "{" in new and "}" in new else new, 1)
    end = "331cdefc636140615ae879dadd234b9272163091af0786013ab778e9431ca6d7  sensitivity/wrong_oracle.c\n```\n"
    assert text.count(end) == 1 and text.endswith(end)
    text += ("\nThe review changed none of the 17 files above. Added after review (README.md itself cannot list its own "
             "hash):\n\n```\n" + sha_block(NEW_FILES) + "```\n")
    text += tail_sections(n)
    open(os.path.join(M, "README.md"), "w", encoding="utf-8").write(text)
    print("README.md written,", len(text.encode("utf-8")), "bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
