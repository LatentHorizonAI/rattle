# M1 — the execution hierarchy (grid, CTA, warp, lane)

Module M1 of the cc-gpu-machine-model suite (2026-12-27, agent `cc-opus55-gpu-mm-m1`), revised after an
independent review (agent `cc-opus55-gpu-mm-f1`; see *Independent verification (2026-12-27)* and *Changes after
review* at the end). Theory `GpuGrid.antt` (AnTT); oracle crate `gpu_mm_grid` (Rattle: its source is proved, its
compiled library is tested); receipts in `receipts/` and, for the review changes, `receipts/v2/`.

## What this is, and what it is not

* **A specification-level machine model** of the PTX / CUDA execution hierarchy as NVIDIA documents it for
  compute capability 7.5 (Turing sm_75) — the PTX ISA special registers `%tid`, `%ntid`, `%ctaid`, `%nctaid`
  (and `%laneid`, through a modelling assumption named under *Limits*), and the CUDA C++ Programming Guide
  sections *Thread Hierarchy*, *SIMT Architecture* and *Technical Specifications per Compute Capability* (7.5):
  warps of 32 threads formed from consecutive linear thread ids, and the compute-capability-7.5 launch limits.
  The evidence for the model is that documentation; nothing in this folder ran on a GPU (third point below).
  Everything is over the native natural numbers, and every theorem is general over **all** extents (no fixed
  sizes) except `sm75_launch_exceeds_u64`, which is shown by one concrete launch. The proofs use no axioms,
  postulates or holes; what they still rely on is listed under *Trusted base*.
* **Not NVIDIA's hardware design.** NVIDIA's RTL is proprietary. Nothing here describes gates, pipelines,
  timing, warp scheduling, divergence, memory, or how the hardware assigns `%warpid` slots. The model states
  what the programming model promises about identities and indices, and proves consequences of it.
* **Not checked against silicon here.** Nothing in this folder ran on a GPU, and no theorem depends on a GPU run.
  Comparing the model with real hardware is the suite's separate silicon step (`../silicon/`). Its run
  `20261227T022848Z_cuda_a36477304b98_9f6d86` on one NVIDIA GeForce GTX 1650 (compute capability 7.5, 14 SMs,
  CUDA driver API 13020) passed test T7: on 13 launch configurations (133,149 thread records) every slot was
  filled exactly once, by the thread whose (ctaid, tid) linearises to it, `%laneid` equalled the linear thread id
  mod 32, and this module's oracles `gpu_mm_grid_thread_linear`, `_lane` and `_warp` (the `runs/final` library,
  sha256 `628de1d8…b32a`) agreed with all 133,149 records
  (`../silicon/results/20261227T022848Z_cuda_a36477304b98_9f6d86.check_report.json`, sha256 `aed00b44…474b`).
  That is sampled evidence from one device and one driver, not proof; no GTX 1660 SUPER was run.
* **An oracle whose source is proved and whose compiled library is tested.** `gpu_mm_grid.rt` has 16 C-ABI
  exports whose Rattle contracts give each result *exactly* in terms of the theory's functions, and Rattle proves
  the source bodies against those contracts. The compiled library `runs/final/gpu_mm_grid_proved.so` (the name is
  the build tool's) is **tested** against an independent Python reference (16,837,931 cases, 0 mismatches),
  **not proved**: Rattle's own verdict says "No theorem covers the executable." (`runs/final/verdict.stderr:280`).

## Files

| File | What it is |
|---|---|
| `GpuGrid.antt` | the theory: 100 declarations (definitions and theorems), standalone (imports only `Prim.Native.Nat`, `std.*`, `native.*`) |
| `crate.json`, `SpecLib.antt` (`pub mod GpuGrid`), `Lib.antt` (answers to the 12 goals the default tactic leaves), `gpu_mm_grid.rt` | the crate `gpu_mm_grid`; `GpuGrid.antt` is its spec module |
| `runs/final/` | the final full build (all seven stages: bodies, object, imports, shared-image, theorem, typing, verdict `-O3 --no-fallback`): `build_receipt.json`, `gpu_mm_grid_proved.so`, stage logs |
| `receipts/dual_kernel.txt` | fresh-cache standalone check of the theory, then `antt-core --kernel both` |
| `mutants.py`, `receipts/mutants.json`, `mutants/m01` … `mutants/m20` | 20 deliberately wrong variants, all rejected: 12 theory mutants (m01–m10, m19, m20) and 8 oracle mutants (m11–m18). Each `mutants/mNN/` folder holds the mutated crate files and `check_output.txt`; each mutant's edit, command, exit code and first error line are in `receipts/mutants.json` |
| `test_native.py`, `receipts/native_test.json` | the compiled oracle against an independent Python reference |
| `sensitivity/wrong_oracle.c`, `receipts/native_test_sensitivity.json` | the same test run against a deliberately wrong C library, to show it catches bugs |
| `extras/sentinels/` (`src/Sentinels.antt`; `src/GpuGrid.antt`, a byte copy of the theory; `src/Lib.antt`), `receipts/sentinels_dual_kernel.txt` | sentinel distinctness of the oracle's results, proved over the unchanged theory (a separate AnTT project, so the crate's files and the mutant receipts stay exactly as built) |
| `extras/tilemap/` (`src/TileMap.antt`; `src/GpuGrid.antt`, a byte copy of the theory; `src/Lib.antt`), `receipts/v2/tilemap_check.txt`, `receipts/v2/tilemap_dual_kernel.txt` | added after review: `tile_map_into` and `tile_map_decode_encode`, proved over the unchanged theory (a separate AnTT project in the pattern of `extras/sentinels`) |
| `extras/tilemap-mutants/` (`run_mutants.py`, version 2, and `run_mutants_v1.py`; `run_02.log` with `control-r2/`, `m01-r2`–`m06-r2`, `cache-shared-r2/`; run 1's `run_01.log`, `control/`, `m01`–`m06`, `cache-shared/`), `receipts/v2/extras_mutants.json`, `receipts/v2/extras_mutants_run1.json` | added after review: 6 wrong variants of the two new theorems (3 each), all rejected by a proof failure in run 2, and an unmutated control, accepted. Run 1 is kept but does not count: it also rejected all six, but m01 and m04 only through a Scope error (`≤` was not imported) |
| `receipts/v2/` | receipts added after review; the files directly in `receipts/` are unchanged |
| `verify/` | the independent verifier's evidence (see *Independent verification (2026-12-27)*); `receipts/v2/review_verdict_m1-grid.json` is a byte copy of its structured verdict for this module |
| `runs/r01`–`r06`, `runs/final-v1`, `mutants-v1/`, `receipts/*-v1.*`, `work/` | history: development runs, and a first complete pass made before the `stride_trips` export and the tile-cover / sm_75-bound / ceiling-division theorems were added (kept because nothing may be deleted; superseded by the files above) |
| `README_v1.md`, `extras/review_tools/apply_readme_review.py` | this README as it was before the review changes, and the script that applied them |
| `extras/tilemap/cache-dev/`, `extras/tilemap/dev_check_01.txt`, `extras/tilemap/dual_kernel_01.txt`, `extras/.stmts_tmp.txt` | working files of the review changes: the brand-new cache that the receipted check created and used, the raw outputs copied into `receipts/v2/`, and a scratch listing of the theory's statements (kept because nothing may be deleted) |

## The model (definitions in `GpuGrid.antt`)

| Name | Definition | Meaning |
|---|---|---|
| `linear3 x y z dx dy` | `x + dx * (y + dy * z)` | Programming Guide: thread (x, y, z) of a (Dx, Dy, Dz) block has ID x + y·Dx + z·Dx·Dy |
| `volume3 dx dy dz` | `dx * dy * dz` | number of points of the extent |
| `coord_x i dx`, `coord_y i dx dy`, `coord_z i dx dy` | `i % dx`, `(i / dx) % dy`, `i / (dx * dy)` | decode |
| `thread_linear`, `cta_threads`, `thread_x/y/z` | `linear3` etc. at the block extent (`%ntid`) | t = tx + ntx·(ty + nty·tz), T = ntx·nty·ntz |
| `cta_linear`, `grid_ctas`, `cta_x/y/z` | the same at the grid extent (`%nctaid`) | c = cx + ncx·(cy + ncy·cz), G = ncx·ncy·ncz |
| `global_id c t nt`, `global_cta g nt`, `global_tid g nt` | `c * nt + t`, `g / nt`, `g % nt` | global linear id g = c·T + t and its decode |
| `warp_of t`, `lane_of t`, `warps_per_cta nt` | `t / 32`, `t % 32`, `(nt + 31) / 32` | warps of consecutive linear ids, warp size 32 (that `lane_of t` is `%laneid` is a modelling assumption; see *Limits*) |
| `same_warp t1 t2` | some w with 32w ≤ t1, t2 < 32w + 32 | two threads share an aligned 32-block |
| `bit l x` | `(x / 2 ^ l) % 2` | bit l of x |
| `active_lanes nt w` | `min 32 (nt - 32 * w)` | threads that exist in warp w |
| `lane_mask nt w` | `2 ^ active_lanes nt w - 1` | mask of the threads that exist in warp w (not `__activemask()` and not `%lanemask_*`; see *Limits*) |
| `popcount_upto n x`, `popcount32 x` | sum of `bit l x` for l < n; n = 32 | number of set bits |
| `active_upto nt n` | sum of `active_lanes nt w` for w < n | |
| `stride_owner k p`, `stride_iter k p`, `stride_index g j p`, `stride_trips n p g` | `k % p`, `k / p`, `g + j * p`, `(n - g + p - 1) / p` | grid-stride loop `for (k = g; k < n; k += P)` |
| `tile_coord nb cb x` | `nb * cb + x` | 2D tiles: row = nty·cy + ty, col = ntx·cx + tx |
| `sm75_block_ok`, `sm75_grid_ok` | Bool tests of the compute-capability-7.5 limits | ≤ 1024 threads per block, block ≤ 1024 × 1024 × 64, grid ≤ (2³¹ − 1) × 65535 × 65535, all ≥ 1 |

## Theorems (all `pub` in `GpuGrid.antt`; every one is general over all extents except `sm75_launch_exceeds_u64`, a statement about one concrete launch)

Required items 1–7 of the module brief are marked **[R1]** … **[R7]**. Each plain-English entry keeps the
hypotheses of its AnTT statement (bounds such as l < 32, t < T or P ≥ 1 are written out).

| AnTT name | In plain words |
|---|---|
| `thread_linear_lt` **[R1]** | in-range coordinates (tx < ntx, ty < nty, tz < ntz) give t < T |
| `thread_decode_encode` **[R2]** | for in-range coordinates, t < T and decoding t gives back (tx, ty, tz) |
| `thread_encode_decode` **[R2]** | for t < T, the decoded coordinates are in range and re-encode to t (the two together: a bijection between the coordinate box and [0, T)) |
| `thread_linear_injective` | coordinates with tx1, tx2 < ntx and ty1, ty2 < nty and the same linear id are equal (tz needs no bound) |
| `cta_linear_lt`, `cta_decode_encode`, `cta_encode_decode` **[R3]** | the same three facts for CTA ids in the grid (bijection between the CTA box and [0, G)) |
| `global_id_lt`, `global_decode_encode`, `global_encode_decode` **[R3]** | c < G, t < T give g = c·T + t < G·T and decode back; every g < G·T decodes to c < G, t < T that encode to g (a bijection with [0, G·T)) |
| `global_split_join`, `global_id_injective` | for t < T: g / T = c and g % T = t; for t1, t2 < T: equal global ids name the same (c, t) |
| `launch_decode_encode`, `launch_encode_decode` | the whole launch: the six-coordinate box (CTA × thread) and [0, G·T) are in bijection through `global_id (cta_linear …) (thread_linear …) T` |
| `warp_lane_split` **[R4]** | t = 32·warp(t) + lane(t) and lane(t) < 32 |
| `warp_lt_warps_per_cta` **[R4]** | t < T implies warp(t) < warps_per_cta T |
| `same_warp_iff` **[R4]** | two threads share an aligned block of 32 consecutive ids iff t1 / 32 = t2 / 32 |
| `warp_lane_compose`, `warps_per_cta_ceiling` | for l < 32, thread 32w + l has warp w and lane l; T ≤ 32·W < T + 32 for W = warps_per_cta T (W is the ceiling) |
| `lane_mask_bit` **[R5]** | for l < 32: bit l of `lane_mask T w` is 1 iff 32w + l < T |
| `lane_mask_bit_clear`, `lane_mask_high_bits`, `bit_ones`, `bit_lt_two` | for l < 32 and T ≤ 32w + l the bit is 0; for l ≥ 32 bit l of the mask is 0; bit l of 2^m − 1 is 1 iff l < m; every bit is 0 or 1 |
| `lane_mask_lt` **[R5]** | `lane_mask T w < 2^32` |
| `lane_mask_full` **[R5]** | a full warp (32w + 32 ≤ T) has mask 4294967295 |
| `last_warp_popcount` **[R5]** | for T ≥ 1 the last warp's mask has T − 32·(warps_per_cta T − 1) set bits |
| `lane_mask_popcount`, `popcount_ones` | every warp's mask has `active_lanes T w` set bits; popcount of 2^m − 1 over n bits is min n m |
| `lane_mask_beyond`, `lane_mask_partial`, `lane_mask_last` | for w ≥ warps_per_cta T the mask is 0; for w = T / 32 it is 2^(T mod 32) − 1; for T ≥ 1 the last warp, w = warps_per_cta T − 1, has mask 2^(T − 32w) − 1 |
| `warps_partition_cta`, `active_upto_eq` | the first n warps hold min(32n, T) threads, so the active lanes of warps 0 … warps_per_cta T − 1 add up to exactly T |
| `thread_in_own_mask`, `mask_bit_names_thread` | for t < T, bit lane(t) of the mask of warp(t) is set; for l < 32, if bit l of warp w's mask is set then thread 32w + l exists (32w + l < T) and has warp w and lane l |
| `grid_stride_cover` **[R6]** | for P ≥ 1 and k < n: some (g < P, j) has k = g + j·P, and any two such pairs are equal (existence and uniqueness) |
| `stride_unique`, `stride_canonical` | for g1, g2 < P, equal indices g1 + j1·P = g2 + j2·P give equal pairs; for g < P, (g + j·P) mod P = g and (g + j·P) div P = j, so the pair is (k mod P, k div P) |
| `stride_trips_spec` | for P ≥ 1: j < `stride_trips n P g` iff g + j·P < n (the trip count of thread g's loop, for every g, g ≥ n included) |
| `stride_trips_none`, `ceil_div_exact`, `ceil_div_inexact`, `ceil_div_inexact_lt` | the trip count as the oracle computes it, for P ≥ 1: 0 if g ≥ n; otherwise ⌈(n − g) / P⌉, because (r + P − 1) / P is r / P when P divides r and r / P + 1 when it does not, and then r / P < r |
| `tile_map_injective` **[R7]**, `tile_coord_injective` | (row, col) = (nty·cy + ty, ntx·cx + tx) is injective over in-range (tx, ty) |
| `tile_map_cover` | every (row, col) with row < ncy·nty and col < ncx·ntx decodes to in-range coordinates (row / nty < ncy, row % nty < nty, col / ntx < ncx, col % ntx < ntx) that encode back to it. With `tile_map_into` and `tile_map_decode_encode` (proved after review; next table) the tile map is a bijection between the box and the matrix |
| `sm75_block_warps` | a valid sm_75 block has 1 ≤ T ≤ 1024 and at most 32 warps |
| `sm75_launch_threads_le` | a valid sm_75 launch has G·T ≤ (2³¹ − 1)·65535·65535·1024 |
| `sm75_launch_exceeds_u64` | a valid sm_75 launch (grid 2³¹−1 × 65535 × 65535, block 1024) has more than 2⁶⁴ − 1 threads, so global linear ids need more than 64 bits (why the u64 oracle must guard its range) |
| `linear3_*`, `volume3_pos_x/y`, `prod_pos_right` | the generic three-extent versions the thread and CTA theorems are instances of |
| `u32_mul_le`, `mul_fits_iff`, `in_volume_iff`, `fits_after_iff`, `linear3_steps`, `div_div_volume`, `pow2_below_32` | arithmetic facts that `Lib.antt` uses to answer the oracle's overflow and guard goals |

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
holds the two lemmas. From a brand-new cache: 102 declarations admitted, 0 rejected, 0 with holes, no warning
(`receipts/v2/tilemap_check.txt`); then `antt-core --kernel both`: 3,556 items in 26 modules, `passed`,
`ANTT_CORE_DUAL_RC=0` (`receipts/v2/tilemap_dual_kernel.txt`). Six wrong variants (three per theorem: off-by-one
bounds, wrong extents, a dropped hypothesis, swapped components) are all rejected by a proof failure, and an
unmutated control run with the same command and cache is accepted (`receipts/v2/extras_mutants.json`, run 2; the
table below is generated from it). Run 1 (`receipts/v2/extras_mutants_run1.json`) is kept but does not count: two
of its six rejections came from a missing import of `≤`, not from the false statement.

| Id | Theorem | Edit | Counterexample (hypotheses hold, conclusion fails) | First error |
|---|---|---|---|---|
| m01 | `tile_map_into` | off-by-one in a bound: cy ≤ ncy instead of cy < ncy | ntx = 1, nty = 1, ncx = 1, ncy = 1, cx = 0, cy = 1, tx = 0, ty = 0 | TypeMismatch at `src/TileMap.antt:20:72` |
| m02 | `tile_map_into` | wrong extent: the row bound uses ncy * ntx instead of ncy * nty | ntx = 1, nty = 2, ncx = 1, ncy = 1, cx = 0, cy = 0, tx = 0, ty = 1 | TacticRefused at `src/TileMap.antt:22:4` |
| m03 | `tile_map_into` | dropped hypothesis: no tx < ntx (the proof must now derive it) | ntx = 1, nty = 1, ncx = 1, ncy = 1, cx = 0, cy = 0, tx = 1, ty = 0 | TacticRefused at `src/TileMap.antt:19:78` |
| m04 | `tile_map_decode_encode` | off-by-one in a bound: ty ≤ nty instead of ty < nty | ntx = 1, nty = 1, cx = 0, cy = 0, tx = 0, ty = 1 | TypeMismatch at `src/TileMap.antt:29:39` |
| m05 | `tile_map_decode_encode` | wrong extent: the row is divided by ntx instead of nty | ntx = 1, nty = 2, cx = 0, cy = 0, tx = 0, ty = 1 | TypeMismatch at `src/TileMap.antt:33:5` |
| m06 | `tile_map_decode_encode` | swapped components: row / nty ≡ ty and row % nty ≡ cy | ntx = 1, nty = 2, cx = 0, cy = 0, tx = 0, ty = 1 | TypeMismatch at `src/TileMap.antt:33:5` |

The comment at `GpuGrid.antt:572-573` ("with injectivity, the tile map is a bijection") is now backed by these
lemmas; the comment itself is frozen with the theory.

## The oracle (`gpu_mm_grid.rt`: proved; `runs/final/gpu_mm_grid_proved.so`: tested)

Every export is `#[total]` (no panic, terminates), and its `ensures exact { result ≡ … }` gives the result as
the theory function, or as a `cond` of the documented validity test and the sentinel (`0xFFFFFFFFFFFFFFFF` for
u64 results, `0xFFFFFFFF` for u32 results). Rattle proves every source body against its clause, including the
absence of overflow, underflow and division by zero. These proofs are about the Rattle source (its MIR); the
compiled library is covered by the native test, not by a proof (see *Proved versus tested*).

| Export | Arguments → result | Result on valid input | Valid range (otherwise the sentinel) |
|---|---|---|---|
| `gpu_mm_grid_thread_linear` | tx, ty, tz, ntx, nty, ntz: u32 → u64 | `thread_linear tx ty tz ntx nty` | tx < ntx, ty < nty, tz < ntz and ntx·nty·ntz ≤ 2⁶⁴ − 1 |
| `gpu_mm_grid_cta_linear` | cx, cy, cz, ncx, ncy, ncz: u32 → u64 | `cta_linear cx cy cz ncx ncy` | the same over the grid |
| `gpu_mm_grid_thread_x` / `_y` / `_z` | t: u64, ntx, nty, ntz: u32 → u32 | `thread_x t ntx`, `thread_y t ntx nty`, `thread_z t ntx nty` | t < ntx·nty·ntz |
| `gpu_mm_grid_global_id` | c, t, nt: u64 → u64 | `global_id c t nt` | t < nt and c·nt + t ≤ 2⁶⁴ − 2 |
| `gpu_mm_grid_warp` | t: u64 → u64 | `warp_of t` | total |
| `gpu_mm_grid_lane` | t: u64 → u32 | `lane_of t` | total |
| `gpu_mm_grid_warps_per_cta` | nt: u64 → u64 | `warps_per_cta nt` | total (computed without overflow) |
| `gpu_mm_grid_active_lanes` | nt, w: u64 → u32 | `active_lanes nt w` | total |
| `gpu_mm_grid_lane_mask` | nt, w: u64 → u32 | `lane_mask nt w` | total |
| `gpu_mm_grid_stride_owner` / `_iter` | k, p: u64 → u64 | `stride_owner k p`, `stride_iter k p` | p ≥ 1 and k ≤ 2⁶⁴ − 2 |
| `gpu_mm_grid_stride_trips` | n, p, g: u64 → u64 | `stride_trips n p g` | p ≥ 1 and n ≤ 2⁶⁴ − 2 |
| `gpu_mm_grid_sm75_block_ok` / `_grid_ok` | three u32 → u32 | 1 if `sm75_block_ok` / `sm75_grid_ok`, else 0 | total |

**A valid result never equals its sentinel.** `extras/sentinels/src/Sentinels.antt` imports the theory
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

## Receipts

| Receipt | Says |
|---|---|
| `runs/final/build_receipt.json` | status `passed`, all seven stages exit 0, `forbidden_token_scan: []` (no axiom, postulate, hole, unproved marker), `unproved_option_used: false`; it records the sha256 of the source, specs and proofs it built, which equal the files in this folder. The verdict's `gpu_mm_grid_proved.so.axioms` names no axiom: its first line ("this verdict is conditional … if these axioms hold") is the driver's fixed header, followed only by the 16 exports and their contracts |
| `receipts/dual_kernel.txt` | `antt_check.sh --fresh --dual`: 100 declarations admitted with no hole under a brand-new cache (all 23 dependency modules elaborated again), then `antt-core --kernel both`: 3,550 kernel items (24 modules) checked by both of its kernels (`new` and `proved`); ends `passed` / `ANTT_CORE_DUAL_RC=0`. Native ℕ code answered for 1,125 of the items (see *Trusted base*) |
| `receipts/sentinels_dual_kernel.txt` | `extras/sentinels` (theory + `Sentinels.antt`) from a brand-new cache: 107 declarations admitted with no hole, then `antt-core --kernel both`: 3,571 items (26 modules) checked by both kernels; ends `passed` / `ANTT_CORE_DUAL_RC=0`. Native ℕ code answered for 1,139 of the items |
| `receipts/mutants.json` | 20 mutants (12 theory: m01–m10, m19, m20; 8 oracle: m11–m18), 20 REJECTED, 0 accepted; for each: the edit, the command, the exit code and the first error line |
| `receipts/native_test.json` | 16,837,931 cases over the 16 exports, 0 mismatches, against the final library's sha256 |
| `receipts/native_test_sensitivity.json` | the same test against `sensitivity/wrong_oracle.c` (6 deliberate bugs, 10 correct exports): every broken export shows mismatches (328,493 in all), every correct one shows none |
| `receipts/v2/tilemap_check.txt` | added after review: `extras/tilemap` checked from a brand-new cache: 102 declarations admitted (the theory's 100 and the 2 new ones), 0 rejected, 0 with holes, no warning |
| `receipts/v2/tilemap_dual_kernel.txt` | then `antt-core --kernel both` over that cache: 3,556 items (26 modules) checked by both kernels; ends `passed` / `ANTT_CORE_DUAL_RC=0`. Native ℕ code answered for 1,129 of the items |
| `receipts/v2/extras_mutants.json` | run 2: 6 mutants of the two new theorems (3 per theorem), 6 REJECTED by a proof failure (a `TypeMismatch` or `TacticRefused` in the mutated module), 0 accepted; the unmutated control ACCEPTED; for each: the edit, a counterexample evaluated in Python, the command, the exit code, the error kind and the first error line |
| `receipts/v2/extras_mutants_run1.json` | run 1, superseded: the same six were rejected, but m01 and m04 only by a Scope error, because their edit used `≤` without importing it |
| `receipts/v2/theory_copy_sha256.txt` | sha256 of the frozen theory and of every copy of it that the review work checked: all equal |
| `receipts/v2/review_verdict_m1-grid.json` | a byte copy of the independent verifier's structured verdict for this module |

### Mutants (`mutants.py`; each one a single edit in its own copy `mutants/mNN/`)

There are 12 theory mutants (m01–m10, m19, m20) and 8 oracle mutants (m11–m18). Each folder `mutants/mNN/` holds
the mutated crate files and `check_output.txt`; the edit, the command, the exit code and the first error line of
every mutant are recorded in `receipts/mutants.json`.

Theory mutants are checked by `tools/antt_check.sh` (one shared AnTT project, `mutants/antt-shared`, keeps the
folder small: a shared cache can only make a check pass more easily, never fail, so a rejection stands).
Oracle mutants are checked by `tools/build_crate.py … --upto theorem`. Every mutant states something false (a
counterexample is given), so no proof could exist.

| Id | Kind | Edit | Counterexample | First error |
|---|---|---|---|---|
| m01 | theory | `coord_y` divides by dy | dx = 2, dy = 3, (0, 1, 0) | TypeMismatch in `linear3_decode_encode` |
| m02 | theory | extents swapped in `linear3` | dx = 2, dy = 3, (0, 1, 0) decodes to x = 1 | omega refuses `linear3_lt` |
| m03 | theory | `active_lanes` one lane too many | T = 0: bit 0 set | omega refuses `lane_mask_bit` |
| m04 | theory | `y ≤ dy` for `y < dy` in decode_encode | y = dy = 1 | omega refuses `linear3_decode_encode` |
| m05 | theory | `grid_stride_cover` without 0 < P | P = 0 | omega refuses `grid_stride_cover` |
| m06 | theory | `lane_mask_bit` without l < 32 | T = 100, w = 0, l = 40 | omega refuses `lane_mask_bit` |
| m07 | theory | `warps_per_cta` rounds down | T = 1, t = 0 | omega refuses `warp_lt_warps_per_cta` |
| m08 | theory | warp size 16 | t = 16 | omega refuses `warp_lane_split` |
| m09 | theory | mask claimed < 2³¹ | full warp | omega refuses `lane_mask_lt` |
| m10 | theory | stride index g + j·P + 1 | k = 0 | omega refuses `grid_stride_cover` |
| m11 | oracle | thread_linear body swaps ntx, nty | ntx = 2, nty = 3, (0, 1, 0) | omega refuses the overflow goal (the swapped product can overflow) |
| m12 | oracle | lane_mask treats warp T / 32 as full | T = 33, w = 1 | unproved goal in `gpu_mm_grid_lane_mask` |
| m13 | oracle | global_id without the t < nt check | t = nt; nt = 0 divides by zero | unproved goal in `gpu_mm_grid_global_id` |
| m14 | oracle | warps_per_cta rounds down | T = 1 | unproved goal in `gpu_mm_grid_warps_per_cta` |
| m15 | oracle | stride_iter returns k % p | k = 5, p = 2 | unproved goal in `gpu_mm_grid_stride_iter` |
| m16 | oracle | thread_x without the t < T check | dims (1, 1, 1), t = 1 | unproved goal in `gpu_mm_grid_thread_x` |
| m17 | oracle | contract promises `lane_mask nt (w + 1)` | T = 32, w = 0 | the answer no longer has the goal's type |
| m18 | oracle | stride_trips drops the + 1 of the ceiling | n = 1, p = 2, g = 0 | unproved goal in `gpu_mm_grid_stride_trips` |
| m19 | theory | trip count (n − g + p) / p | n = g = 0, p = 1 | TypeMismatch in `stride_trips_spec` |
| m20 | theory | `ceil_div_inexact` claims the floor | r = 1, p = 2 | TypeMismatch in `ceil_div_inexact` |

### Native test (`python3 -I test_native.py`)

The reference in `test_native.py` is written from the CUDA Programming Guide and PTX definitions, not from the
Rattle code: thread ids as positions in the x-fastest enumeration of the block (and, separately, by the formula
x + y·Dx + z·Dx·Dy, the two cross-checked), coordinates solved from the top (z first), warps by chunking the list
of thread ids into 32s, masks built bit by bit from "thread 32w + l exists", grid-stride loops simulated thread
by thread, global ids as positions in the CTA-major enumeration of (CTA, thread) pairs (CUDA defines no order in
which CTAs are launched or run; the comment at `test_native.py:238` says "launch order" in this sense, and the
script is left unchanged), the sm_75 limits from the 7.5 table. Part 1 is
exhaustive: every dimension 0–6 on each axis with every coordinate 0–7 (175,616 coordinate cases per linearisation
export; every t < T + 4 for the decoders), every CTA size 0–2100 with every warp up to 3 past the end, every
(P ≤ 40, n < 200, g < P + 3) grid-stride case, all small launches up to 24 × 24. Part 2 is 10⁶ random cases per
export group (10⁵ for the two sm_75 tests), half from edge values near the u32 and u64 limits (products near
2⁶⁴, c·T + t near 2⁶⁴ − 2, k = 2⁶⁴ − 1, w near T / 32) and half uniform; seed 20261227.

| Export | Exhaustive | Random | Mismatches |
|---|---|---|---|
| thread_linear | 175,616 | 1,000,000 | 0 |
| cta_linear | 175,616 | 1,000,000 | 0 |
| thread_x / thread_y / thread_z | 10,633 each | 1,000,000 each | 0 |
| global_id | 114,375 | 1,000,000 | 0 |
| warp / lane | 74,221 each | 1,000,000 each | 0 |
| warps_per_cta | 2,101 | 1,000,000 | 0 |
| active_lanes / lane_mask | 76,263 each | 1,000,000 each | 0 |
| stride_owner / stride_iter | 815,900 each | 1,000,000 each | 0 |
| stride_trips | 188,600 | 1,000,000 | 0 |
| sm75_block_ok / sm75_grid_ok | 15,625 / 1,331 | 100,000 each | 0 |
| **total** | | | **16,837,931 cases, 0 mismatches** |

The test compares the compiled library with the reference: it is evidence about the `.so`, not a proof.
**Coverage note (from the independent review).** The random part's near-limit extents give T = 2⁶⁴ or
T ≤ 2⁶⁴ − 2³³ + 1, so the test never targets the boundary T = 2⁶⁴ − 1 of `gpu_mm_grid_thread_linear` /
`_cta_linear` exactly. That boundary is covered by the contract proof and by the verifier's hand-computed spot
check (`verify/spot_check.txt`, extents 3570783445 × 1722007169 × 3 = 2⁶⁴ − 1), not by this test.

## Proved versus tested

* **Proved (AnTT), given the trusted base below:** every theorem in `GpuGrid.antt`, standalone from a fresh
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
  1,139 of 3,571 (main check 883); `receipts/v2/tilemap_dual_kernel.txt`: 1,129 of 3,556 (main check
  871). These results hold only if that native code is correct.
* **Rattle:** the pinned compiler `rattle-cdylib` (sha256 `e3139e4e…67ae`, `compiler_sha256` in
  `runs/final/build_receipt.json`) with its front end (source to MIR, reading contracts), its program logic and
  its core-library contracts (`core.contracts` and the other `core_inputs` hashes in the same receipt), which
  Rattle's `rattle/docs/THREAT_MODEL.md` (same repository) lists as trusted.
* **For the `.so` only:** the Rattle backend, the link and libc (and all other code in the image), as the verdict
  says. The native test covers them; no proof does.
* **The specification:** NVIDIA's documentation (the PTX ISA and the CUDA C++ Programming Guide for compute
  capability 7.5), as read when the model was written, and the modelling assumptions named under *Limits*
  (warps are consecutive linear ids; `%laneid` is the linear thread id mod 32).

## Limits

* The model is the programming model's arithmetic of identities: no timing, issue order, scheduling,
  independent thread scheduling, divergence and reconvergence, memory, synchronisation or clusters.
* `warp_of t = t / 32` is the *logical* warp of the Programming Guide's partition rule (consecutive linear thread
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
* Extents are unbounded naturals; the sm_75 limits are a separate predicate; the oracle works on u32/u64 with the
  documented guards. The CUDA statement that warps are consecutive linear ids is taken as the specification.
* `sm75_launch_exceeds_u64` is about the documented launch limits; whether a driver accepts such a launch was not
  tried.
* The theory's header comment (`GpuGrid.antt:6-7`) says the model is the hierarchy "as Turing sm_75 (GTX 1650 /
  GTX 1660 SUPER) implements it". Only NVIDIA's documentation for compute capability 7.5 supports that wording;
  the comment is frozen with the theory, and the wording at the top of this README supersedes it.

## Prior art and overlaps

* The earlier fixed-program PTX CTA experiment (`origin/experiments/gpu-execution-proof`, `specs/Lib.antt`,
  `proofs/GpuRefinement.antt`) proved a 1D grid bijection (`grid_linear ctaid ntid tid = ctaid·ntid + tid`,
  `grid_index_injective`, `grid_index_covering`). M1 generalises it to 3D blocks and 3D grids, the composite
  launch, warps, lane masks, grid-stride loops and tiles, and adds a proved oracle.
* The OpenRattle Lean PTX model (`ptx-model/PTXModel/Grid.lean`) has `Dim3`, a 1D launch configuration and a
  wrapping 32-bit linear index; M1 uses unbounded naturals with explicit u64 range guards instead.
* Dot's `warp-collective-agreement` (ref `ee9c4f6…`) is generic over member predicates and says it is not a proof
  of binary mask decoding; `lane_mask_bit` is such a decoding for the launch mask (bit l ↔ thread 32w + l exists)
  and could supply that predicate for a launch-time full warp. Dot's `simt-generation-trace` (ref `c4167f2…`) is
  about barrier generations; M1 only shares the notion of warp membership.

## Reproduce (on geth)

```
W=/mnt/geth-vol1/cc-gpu-machine-model-20261227; M=$W/m1-grid
$W/tools/antt_check.sh --fresh --dual $M/antt $M/GpuGrid.antt        # theory, both kernels
python3 $W/tools/build_crate.py $M $M/runs/NEW                        # full build (NEW must not exist)
python3 -I $M/test_native.py [LIBRARY] --out OUT.json                 # native test
python3 -I $M/mutants.py --suffix -again   # mutants into new folders; rewrites receipts/mutants.json (needs ~50 MB)
# (receipts/mutants.json is a certified receipt: copy it aside before re-running mutants.py)
P=$M/extras/tilemap; C=$P/cache-fresh-$(date +%s%N)                   # review lemmas: a brand-new cache ...
(cd $P && ANTT_CACHE_DIR=$C $W/tools/gate.sh antt /mnt/geth-vol1/dot-rattle-core-prep.ZVlEyG/source/rattle/build/cargo/release/antt check -j 1 src)
$W/tools/gate.sh antt /mnt/geth-vol1/gram-upgrade.4WrPYF/corebuild/release/antt-core --kernel both --allow-native-ext nat --hashes $C   # ... then both kernels
$W/tools/gate.sh antt python3 -I $M/extras/tilemap-mutants/run_mutants.py --inside-gate --suffix -again   # 6 mutants + control in new folders; writes receipts/v2/extras_mutants-again.json
```

## sha256 of the deliverables

```
1dbcc2004098640c3ce40fe99c8bdef57a41c9f83ce6e0399f55cf9c9729f659  GpuGrid.antt
b604ca64d387ceaf23e06f95c9f08b73f1371c440cf15f3c74a1b9e7c6b6402a  crate.json
0998bf57d04e19741dd31cb7445809c5df61bdc689f9ee59377f0f9bcd1f4b1d  SpecLib.antt
d8270a939ebda57ed26efbd402383dfa6f05d09ff38f72745149570a16931ed2  Lib.antt
57a29273bb341421f7ee5093267fba2bbd7795c7ab2df6a6829818f1b511ef27  gpu_mm_grid.rt
628de1d89a7dab8cd5a632dd3c4ad9ba0367f59109893807d1f56d7c6648b32a  runs/final/gpu_mm_grid_proved.so
2f7bde82ad61be8b570b4b876b6f5930e09a48544d1f5140fc081362e832cd09  runs/final/build_receipt.json
802e1c145801f3b9042409e0c958729f560be3101e2e251fe577343d3d48e8ce  receipts/dual_kernel.txt
0556534dc8211cc518728c7e846a330f03122daaedf119136409f50854660b55  receipts/mutants.json
9dff1066f4ac1913437a846e6ad78e3ac9fe4d6b764d2e7400e67fcdc6b9f116  receipts/native_test.json
4f1bbb6bb251bde5159d112d2692494a4c0fa434c413985c483aea4e9bb0ef78  receipts/native_test_sensitivity.json
055359a7b727afd538a0b250c87e1354560a953f5485fecf5ecb1ff5ca918372  receipts/sentinels_dual_kernel.txt
5544b5ebce09ea2aa02ee02ce659d9fb7590f39cb852bba4d10698715388ccca  extras/sentinels/src/Sentinels.antt
1dbcc2004098640c3ce40fe99c8bdef57a41c9f83ce6e0399f55cf9c9729f659  extras/sentinels/src/GpuGrid.antt
1a362cde097681e9c61bf3ffafe90e89ac9894612f19eebcf192558ad9f78023  mutants.py
3356fa5f6d43caa175514e0133c285ff85748360015fe37e3ee0c703baa2bae2  test_native.py
331cdefc636140615ae879dadd234b9272163091af0786013ab778e9431ca6d7  sensitivity/wrong_oracle.c
```

The review changed none of the 17 files above. Added after review (README.md itself cannot list its own hash):

```
c0aadd4aaec3c21c77609c33f3de3a4d3df6dff33c6682da46afc09f72aa8b57  extras/tilemap/antt-project.json
d46a02f3eaf60177dc4e6cf67c20d5c309d532ef8e05c629ff9e5e6b333f8cef  extras/tilemap/src/Lib.antt
1dbcc2004098640c3ce40fe99c8bdef57a41c9f83ce6e0399f55cf9c9729f659  extras/tilemap/src/GpuGrid.antt
433abfbce3a69a18d02ea7ac64993bc892a700e8213247fb801f09877753048f  extras/tilemap/src/TileMap.antt
6b3482e45352ee8248f0fef38a072f80164efd16d17eb419a1cae7196acecf3d  extras/tilemap-mutants/run_mutants.py
4e4028c7bc57cbc356464235f24f26f8cefd59232b308db63cf56aefa3a2aabd  receipts/v2/tilemap_check.txt
cfd2b32151dfff906f06aba60a1333c15e2949368569646fef94a5c22a39bc8f  receipts/v2/tilemap_dual_kernel.txt
371042617eaa434f655b40c73ea32770d9aeae65c020d338364832fe1795f024  receipts/v2/extras_mutants.json
67bce78864e9f58904fd503514717190b0c6a8300a013589052c0798e43bd9c8  receipts/v2/extras_mutants_run1.json
f56b7eb7faae0553122bad05d14e2e42e17441c9a2aa018427775acbea3d3ab3  extras/tilemap-mutants/run_mutants_v1.py
1822b8ca026019f4e28c6d7430ac6df32dbe14088eac59be0bf00272348962bb  extras/tilemap-mutants/run_01.log
5747e5f454e1dabf17bffea4ad75b889a853d8fcdd990ba56ffd67725e45bb2a  extras/tilemap-mutants/run_02.log
dc7725fbecbf381fb016d6d7462e4474510b50b8f6b905f77ded0b340485c4b6  receipts/v2/theory_copy_sha256.txt
35aa71190fa26b0c6cf8e4ad33738bce5ffe1c7ef314ca24741491b211b63f29  receipts/v2/review_verdict_m1-grid.json
5cbdcaee2448cae130f3d011193f1bce1ec525eb119ad1e106e58fb17f42be72  README_v1.md
ff595a5fbf9f33a4cd1cbc1d8741ab83130447bbe069d0fa452bec0d13a3e0b5  extras/review_tools/apply_readme_review.py
```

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
628de1d89a7dab8cd5a632dd3c4ad9ba0367f59109893807d1f56d7c6648b32a  verify/rebuild/gpu_mm_grid_proved.so
26ad85314f7e532821a632d0860aa5f3d03cf748671858c7e7765e8ead49339c  verify/rebuild/build_receipt.json
ba672a46ce4634b005fc74b54b797c75eb0840d979d5c3d92899909798511556  verify/rebuild.log
b144ffbdaa21c4a919566c5e14eaa648efdbf022ea4994502fad655a0fc1d22a  verify/dual_kernel.txt
de165beb38f09ef1b6290cdcfc940e5990961e25f223b72eceb1735527b119f4  verify/sentinels_dual_kernel.txt
ce234136e45a73cad497212f2916605755e61da43f66a226e9fcec68f7bc651e  verify/native_test.json
35fd315b6bce8035790a676620aa743bcc0e00c4a21bbbfa7ab4b8c6810fd632  verify/native_test_seed777.json
47aa9230dc80b6d87e0ce1555f948ad881ef002b22abc7cdea7857c55ae90a23  verify/spot_check.txt
387d52f2df906af4c2c4ce5fe07268efd1cf2ef40da0d0413a53f2ff77817c6e  verify/my_mutants.json
```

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
| 4 | The README calls the tile map a bijection, but no theorem states that in-range coordinates land inside the matrix (note) | Lemma added: `tile_map_into`, plus `tile_map_decode_encode`, in `extras/tilemap/src/TileMap.antt` over a byte copy of the theory; fresh-cache check 102 declarations, 0 holes; both kernels pass, 3,556 items (`receipts/v2/tilemap_check.txt`, `receipts/v2/tilemap_dual_kernel.txt`); 6 of 6 mutants rejected by a proof failure and the control accepted (`receipts/v2/extras_mutants.json`, run 2; run 1 is kept as `extras_mutants_run1.json` and does not count, because two of its rejections were Scope errors from a missing import of `≤`). The `tile_map_cover` row now names the three statements that make the bijection |
| 5 | `README_v1.md` line 11 and `GpuGrid.antt:6-7` say the model is the hierarchy "as Turing sm_75 … implements it" (note) | README fixed: "as NVIDIA documents it for compute capability 7.5 (Turing sm_75)". The suggested "agreement with GTX 1650 / 1660 SUPER silicon is not yet checked" would no longer be accurate: the suite's silicon run of 02:28 UTC passed T7 on one GTX 1650, comparing this module's oracles with 133,149 thread records. So the README says that nothing in this folder ran on a GPU, cites that run with its limits (one device, one driver, sampled), and says that no GTX 1660 SUPER was run. The theory comment is frozen and superseded (*Limits*) |
| 6 | The trusted base leaves out AnTT's native ℕ extension (note) | README fixed: new *Trusted base* section. It says that both kernels accept answers from native ℕ code and gives the counts from each dual-kernel receipt (1,125 of 3,550; 1,139 of 3,571; 1,129 of 3,556). It also names the pinned Rattle compiler, its core-library contracts and, for the `.so`, the backend, the link and libc |
| 7 | `README_v1.md` line 174 says the reference computes global ids "as positions in the launch order", but CUDA defines no CTA launch order (note) | README fixed: "positions in the CTA-major enumeration of (CTA, thread) pairs". The same loose phrase in the comment at `test_native.py:238` is documented here and left as it is: no script change was asked for, and the script's sha256 is listed above |
| 8 | Coverage (from the verifier's native re-test): the native test never targets T = 2⁶⁴ − 1 exactly | Documented limit, under *Native test*: that boundary is covered by the contract proof and by the verifier's spot check, not by the test. The script was not changed |
| 9 | Every plain-English claim must keep the hypotheses of its AnTT statement (requirement for this revision) | README fixed: the rows for `thread_linear_injective`, `global_id_injective`, `warp_lane_compose`, `lane_mask_bit_clear`, `lane_mask_beyond` / `_last`, `active_upto_eq`, `thread_in_own_mask` / `mask_bit_names_thread`, `stride_unique` / `stride_canonical`, `stride_trips_spec`, `stride_trips_none` / `ceil_div_*` and `tile_map_cover`, and the sentinel lemmas, now carry their hypotheses (for example P ≥ 1, t1, t2 < T, l < 32), and the headline "general over all extents" names its one exception |
| 10 | The compiled library's status (requirement for this revision) | README fixed: the top section, *The oracle* and *Proved versus tested* say that the `.so` is tested against an independent reference, not proved, and quote the verdict's own statement that no theorem covers the executable. The *Files* row for `runs/final/` now lists all seven build stages |
