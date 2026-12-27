# M1 — the execution hierarchy (grid, CTA, warp, lane)

Module M1 of the cc-gpu-machine-model suite (2026-12-27, agent `cc-opus55-gpu-mm-m1`).
Theory `GpuGrid.antt` (AnTT), proved oracle crate `gpu_mm_grid` (Rattle), receipts in `receipts/`.

## What this is, and what it is not

* **A specification-level machine model** of the PTX / CUDA execution hierarchy as NVIDIA documents it — the
  PTX ISA special registers `%tid`, `%ntid`, `%ctaid`, `%nctaid`, `%laneid`, and the CUDA C++ Programming
  Guide sections *Thread Hierarchy*, *SIMT Architecture* and *Technical Specifications per Compute Capability*
  (7.5) — and as Turing sm_75 (GTX 1650 / GTX 1660 SUPER) implements it: warps of 32 threads formed from
  consecutive linear thread ids, and the sm_75 launch limits. Everything is over the native natural numbers,
  for **every** extent (no fixed sizes), proved in AnTT without axioms, postulates or holes.
* **Not NVIDIA's hardware design.** NVIDIA's RTL is proprietary. Nothing here describes gates, pipelines,
  timing, warp scheduling, divergence, memory, or how the hardware assigns `%warpid` slots. The model states
  what the programming model promises about identities and indices, and proves consequences of it.
* **Not yet checked against silicon.** Comparing the model with a real GTX 1650 / 1660 SUPER is the suite's
  separate silicon step; nothing in this folder ran on a GPU.
* **A proved oracle.** `runs/final/gpu_mm_grid_proved.so` exports 16 C-ABI functions whose Rattle contracts
  give each result *exactly* in terms of the theory's functions, so the oracle code is proved against the model.

## Files

| File | What it is |
|---|---|
| `GpuGrid.antt` | the theory: 100 declarations (definitions and theorems), standalone (imports only `Prim.Native.Nat`, `std.*`, `native.*`) |
| `crate.json`, `SpecLib.antt` (`pub mod GpuGrid`), `Lib.antt` (answers to the 12 goals the default tactic leaves), `gpu_mm_grid.rt` | the crate `gpu_mm_grid`; `GpuGrid.antt` is its spec module |
| `runs/final/` | the final full build (bodies, object, imports, theorem, typing, verdict `-O3 --no-fallback`): `build_receipt.json`, `gpu_mm_grid_proved.so`, stage logs |
| `receipts/dual_kernel.txt` | fresh-cache standalone check of the theory, then `antt-core --kernel both` |
| `mutants.py`, `receipts/mutants.json`, `mutants/m01` … `mutants/m20` | 20 deliberately wrong variants, all rejected |
| `test_native.py`, `receipts/native_test.json` | the compiled oracle against an independent Python reference |
| `sensitivity/wrong_oracle.c`, `receipts/native_test_sensitivity.json` | the same test run against a deliberately wrong C library, to show it catches bugs |
| `extras/sentinels/` (`src/Sentinels.antt`; `src/GpuGrid.antt`, a byte copy of the theory; `src/Lib.antt`), `receipts/sentinels_dual_kernel.txt` | sentinel distinctness of the oracle's results, proved over the unchanged theory (a separate AnTT project, so the crate's files and the mutant receipts stay exactly as built) |
| `runs/r01`–`r06`, `runs/final-v1`, `mutants-v1/`, `receipts/*-v1.*`, `work/` | history: development runs, and a first complete pass made before the `stride_trips` export and the tile-cover / sm_75-bound / ceiling-division theorems were added (kept because nothing may be deleted; superseded by the files above) |

## The model (definitions in `GpuGrid.antt`)

| Name | Definition | Meaning |
|---|---|---|
| `linear3 x y z dx dy` | `x + dx * (y + dy * z)` | Programming Guide: thread (x, y, z) of a (Dx, Dy, Dz) block has ID x + y·Dx + z·Dx·Dy |
| `volume3 dx dy dz` | `dx * dy * dz` | number of points of the extent |
| `coord_x i dx`, `coord_y i dx dy`, `coord_z i dx dy` | `i % dx`, `(i / dx) % dy`, `i / (dx * dy)` | decode |
| `thread_linear`, `cta_threads`, `thread_x/y/z` | `linear3` etc. at the block extent (`%ntid`) | t = tx + ntx·(ty + nty·tz), T = ntx·nty·ntz |
| `cta_linear`, `grid_ctas`, `cta_x/y/z` | the same at the grid extent (`%nctaid`) | c = cx + ncx·(cy + ncy·cz), G = ncx·ncy·ncz |
| `global_id c t nt`, `global_cta g nt`, `global_tid g nt` | `c * nt + t`, `g / nt`, `g % nt` | global linear id g = c·T + t and its decode |
| `warp_of t`, `lane_of t`, `warps_per_cta nt` | `t / 32`, `t % 32`, `(nt + 31) / 32` | warps of consecutive linear ids, warp size 32 |
| `same_warp t1 t2` | some w with 32w ≤ t1, t2 < 32w + 32 | two threads share an aligned 32-block |
| `bit l x` | `(x / 2 ^ l) % 2` | bit l of x |
| `active_lanes nt w` | `min 32 (nt - 32 * w)` | threads that exist in warp w |
| `lane_mask nt w` | `2 ^ active_lanes nt w - 1` | launch lane mask of warp w |
| `popcount_upto n x`, `popcount32 x` | sum of `bit l x` for l < n; n = 32 | number of set bits |
| `active_upto nt n` | sum of `active_lanes nt w` for w < n | |
| `stride_owner k p`, `stride_iter k p`, `stride_index g j p`, `stride_trips n p g` | `k % p`, `k / p`, `g + j * p`, `(n - g + p - 1) / p` | grid-stride loop `for (k = g; k < n; k += P)` |
| `tile_coord nb cb x` | `nb * cb + x` | 2D tiles: row = nty·cy + ty, col = ntx·cx + tx |
| `sm75_block_ok`, `sm75_grid_ok` | Bool tests of the compute-capability-7.5 limits | ≤ 1024 threads per block, block ≤ 1024 × 1024 × 64, grid ≤ (2³¹ − 1) × 65535 × 65535, all ≥ 1 |

## Theorems (all `pub` in `GpuGrid.antt`; every one is general over all extents)

Required items 1–7 of the module brief are marked **[R1]** … **[R7]**.

| AnTT name | In plain words |
|---|---|
| `thread_linear_lt` **[R1]** | in-range coordinates (tx < ntx, ty < nty, tz < ntz) give t < T |
| `thread_decode_encode` **[R2]** | for in-range coordinates, t < T and decoding t gives back (tx, ty, tz) |
| `thread_encode_decode` **[R2]** | for t < T, the decoded coordinates are in range and re-encode to t (the two together: a bijection between the coordinate box and [0, T)) |
| `thread_linear_injective` | in-range coordinates with the same linear id are equal |
| `cta_linear_lt`, `cta_decode_encode`, `cta_encode_decode` **[R3]** | the same three facts for CTA ids in the grid (bijection between the CTA box and [0, G)) |
| `global_id_lt`, `global_decode_encode`, `global_encode_decode` **[R3]** | c < G, t < T give g = c·T + t < G·T and decode back; every g < G·T decodes to c < G, t < T that encode to g (a bijection with [0, G·T)) |
| `global_split_join`, `global_id_injective` | g / T = c and g % T = t when t < T; equal global ids name the same (c, t) |
| `launch_decode_encode`, `launch_encode_decode` | the whole launch: the six-coordinate box (CTA × thread) and [0, G·T) are in bijection through `global_id (cta_linear …) (thread_linear …) T` |
| `warp_lane_split` **[R4]** | t = 32·warp(t) + lane(t) and lane(t) < 32 |
| `warp_lt_warps_per_cta` **[R4]** | t < T implies warp(t) < warps_per_cta T |
| `same_warp_iff` **[R4]** | two threads share an aligned block of 32 consecutive ids iff t1 / 32 = t2 / 32 |
| `warp_lane_compose`, `warps_per_cta_ceiling` | (w, l) with l < 32 is thread 32w + l; T ≤ 32·W < T + 32 (W is the ceiling) |
| `lane_mask_bit` **[R5]** | for l < 32: bit l of `lane_mask T w` is 1 iff 32w + l < T |
| `lane_mask_bit_clear`, `lane_mask_high_bits`, `bit_ones`, `bit_lt_two` | the bit is 0 otherwise; bits ≥ 32 are 0; bit l of 2^m − 1 is 1 iff l < m |
| `lane_mask_lt` **[R5]** | `lane_mask T w < 2^32` |
| `lane_mask_full` **[R5]** | a full warp (32w + 32 ≤ T) has mask 4294967295 |
| `last_warp_popcount` **[R5]** | for T ≥ 1 the last warp's mask has T − 32·(warps_per_cta T − 1) set bits |
| `lane_mask_popcount`, `popcount_ones` | every warp's mask has `active_lanes T w` set bits; popcount of 2^m − 1 over n bits is min n m |
| `lane_mask_beyond`, `lane_mask_partial`, `lane_mask_last` | warps past the CTA have mask 0; warp T / 32 has mask 2^(T mod 32) − 1 |
| `warps_partition_cta`, `active_upto_eq` | the warps' active lanes add up to exactly T |
| `thread_in_own_mask`, `mask_bit_names_thread` | every thread's own lane bit is set in its warp's mask, and every set bit names an existing thread with that warp and lane |
| `grid_stride_cover` **[R6]** | for P ≥ 1 and k < n: some (g < P, j) has k = g + j·P, and any two such pairs are equal (existence and uniqueness) |
| `stride_unique`, `stride_canonical` | the pair is (k mod P, k div P) |
| `stride_trips_spec` | j < `stride_trips n P g` iff g + j·P < n (the trip count of thread g's loop) |
| `stride_trips_none`, `ceil_div_exact`, `ceil_div_inexact`, `ceil_div_inexact_lt` | the trip count as the oracle computes it: 0 if g ≥ n, else ⌈(n − g) / P⌉ |
| `tile_map_injective` **[R7]**, `tile_coord_injective` | (row, col) = (nty·cy + ty, ntx·cx + tx) is injective over in-range (tx, ty) |
| `tile_map_cover` | every (row, col) below (ncy·nty, ncx·ntx) is reached (with injectivity: a bijection) |
| `sm75_block_warps` | a valid sm_75 block has 1 ≤ T ≤ 1024 and at most 32 warps |
| `sm75_launch_threads_le` | a valid sm_75 launch has G·T ≤ (2³¹ − 1)·65535·65535·1024 |
| `sm75_launch_exceeds_u64` | a valid sm_75 launch (grid 2³¹−1 × 65535 × 65535, block 1024) has more than 2⁶⁴ − 1 threads, so global linear ids need more than 64 bits (why the u64 oracle must guard its range) |
| `linear3_*`, `volume3_pos_x/y`, `prod_pos_right` | the generic three-extent versions the thread and CTA theorems are instances of |
| `u32_mul_le`, `mul_fits_iff`, `in_volume_iff`, `fits_after_iff`, `linear3_steps`, `div_div_volume`, `pow2_below_32` | arithmetic facts that `Lib.antt` uses to answer the oracle's overflow and guard goals |

## The proved oracle (`gpu_mm_grid.rt`, `runs/final/gpu_mm_grid_proved.so`)

Every export is `#[total]` (no panic, terminates), and its `ensures exact { result ≡ … }` gives the result as
the theory function, or as a `cond` of the documented validity test and the sentinel (`0xFFFFFFFFFFFFFFFF` for
u64 results, `0xFFFFFFFF` for u32 results). The build proves every body against its clause, including the
absence of overflow, underflow and division by zero.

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

**A valid result never equals its sentinel (proved).** `extras/sentinels/src/Sentinels.antt` imports the theory
unchanged (its `src/GpuGrid.antt` is a byte copy of `GpuGrid.antt`) and proves, under the validity test of each
contract, that the theory value is below the sentinel: `thread_linear_below_sentinel` and
`cta_linear_below_sentinel` (t < T ≤ 2⁶⁴ − 1), `thread_coords_below_sentinel` (x, y, z below ntx, nty, ntz ≤ 2³² − 1),
`global_id_below_sentinel`, `stride_below_sentinel`, `stride_trips_le` (a thread runs at most n trips) and
`stride_trips_below_sentinel`. It is checked from a fresh cache and by both kernels
(`receipts/sentinels_dual_kernel.txt`). With each exact contract this gives result ≠ sentinel on valid input;
`lane_mask` and `active_lanes` are total and fit in u32 (`lane_mask_lt`; `active_lanes` is `min 32 …` by definition).

## Receipts

| Receipt | Says |
|---|---|
| `runs/final/build_receipt.json` | status `passed`, all seven stages exit 0, `forbidden_token_scan: []` (no axiom, postulate, hole, unproved marker), `unproved_option_used: false`; it records the sha256 of the source, specs and proofs it built, which equal the files in this folder. The verdict's `gpu_mm_grid_proved.so.axioms` names no axiom: its first line ("this verdict is conditional … if these axioms hold") is the driver's fixed header, followed only by the 16 exports and their contracts |
| `receipts/dual_kernel.txt` | `antt_check.sh --fresh --dual`: 100 declarations admitted with no hole under a brand-new cache (all 23 dependency modules elaborated again), then `antt-core --kernel both`: 3,550 kernel items (24 modules) checked by the main kernel and by the proved kernel; ends `passed` / `ANTT_CORE_DUAL_RC=0` |
| `receipts/sentinels_dual_kernel.txt` | `extras/sentinels` (theory + `Sentinels.antt`) from a brand-new cache: 107 declarations admitted with no hole, then `antt-core --kernel both`: 3,571 items (26 modules) checked by both kernels; ends `passed` / `ANTT_CORE_DUAL_RC=0` |
| `receipts/mutants.json` | 20 mutants, 20 REJECTED, 0 accepted; for each: the edit, the command, the exit code and the first error line |
| `receipts/native_test.json` | 16,837,931 cases over the 16 exports, 0 mismatches, against the final library's sha256 |
| `receipts/native_test_sensitivity.json` | the same test against `sensitivity/wrong_oracle.c` (6 deliberate bugs, 10 correct exports): every broken export shows mismatches (328,493 in all), every correct one shows none |

### Mutants (`mutants.py`; each one a single edit in its own copy `mutants/mNN/`)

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
by thread, global ids as positions in the launch order, the sm_75 limits from the 7.5 table. Part 1 is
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

## Proved versus tested

* **Proved (AnTT, both kernels):** every theorem in `GpuGrid.antt`, standalone from a fresh cache, by the main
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

## Limits

* The model is the programming model's arithmetic of identities: no timing, issue order, scheduling,
  independent thread scheduling, divergence and reconvergence, memory, synchronisation or clusters.
* `warp_of t = t / 32` is the *logical* warp of the Programming Guide's partition rule (consecutive linear thread
  ids, the first warp holding thread 0). PTX's `%warpid` is a different, volatile identifier of the hardware warp
  slot and is not modelled; `%laneid` corresponds to `lane_of` of the linear thread id.
* `lane_mask` is the launch-time mask (the lanes whose threads exist). Masks after divergence, early exit or
  `__activemask()` inside branches belong to the warp and SIMT modules.
* Extents are unbounded naturals; the sm_75 limits are a separate predicate; the oracle works on u32/u64 with the
  documented guards. The CUDA statement that warps are consecutive linear ids is taken as the specification.
* `sm75_launch_exceeds_u64` is about the documented launch limits; whether a driver accepts such a launch was not
  tried.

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
