# M2: warp collectives (shfl.sync, vote, ballot, match) and warp reductions and scans

Module M2 of the cc-gpu-machine-model suite (crate `gpu_mm_warp`, theory `GpuWarp.antt`), written in
Rattle + AnTT on geth, 2026-12-27. Revised the same day after an independent review. The theory, the crate and
every receipt of the first build are unchanged, byte for byte. New lemmas are in `extras/corollaries/` and new
receipts in `receipts/v2/`. See "Independent verification (2026-12-27)" and "Changes after review" at the end.

**What this is.** A specification-level machine model of the warp-collective part of the PTX/SIMT programming
model as implemented on Turing sm_75 (GTX 1650 / GTX 1660 SUPER): the exact `shfl.sync` source-lane rule of
`shared/SHFL_SPEC.md` (transcribed from the PTX ISA text), CUDA's width encoding, `vote`/`ballot`/`popc`/`match`,
and the warp reductions and scans that CUDA programs build from them. Theorems about the model are proved in AnTT.
A C-ABI oracle written in Rattle is proved against the model at the source level. Deliberately wrong variants are
rejected. The compiled oracle library is tested against independent references, not proved. **It is not NVIDIA's
hardware design** (the RTL is proprietary) and nothing here is a statement about silicon; checking the model
against a real GPU is a separate step of the suite (the `silicon` module).

## Model (GpuWarp.antt)

Conventions (shared/CONVENTIONS.md): native ℕ everywhere; lanes are 0..31; a 32-bit word is ℕ taken
`% 4294967296`; bit `l` of `x` is `(x / 2^l) % 2` (`test_bit x l` of `native.Bits`); mode codes up = 0, down = 1,
bfly = 2, idx = 3.

* `shfl_src mode lane b c : ℕ × Bool` = `(shfl_j mode lane b c, shfl_pval mode lane b c)`, exactly SHFL_SPEC:
  `bval = b % 32`, `cval = c % 32`, `segmask = c / 256 % 32`, `maxLane = (lane & segmask) | (cval & ~segmask)`,
  `minLane = lane & segmask` (`max_lane`, `min_lane`; the 5-bit complement is `not5 x = x xor 31`; `&`, `|`, `xor`
  are the native `bit_and`, `bit_or`, `bit_xor` on ℕ); raw source `raw_j` (up `lane - bval`, down `lane + bval`,
  bfly `lane xor bval`, idx `minLane | (bval & ~segmask)`), predicate `raw_p` (up: `bval + maxLane ≤ lane`, the
  natural-number form of the signed `j >= maxLane`; others `j ≤ maxLane`); if `pval` is false then `j = lane`.
* `shfl mode v lane b c = v (shfl_j mode lane b c)`: the value `d = a[j]` for lane values `v : ℕ → ℕ`. It returns
  `v j` whatever the active set and membermask are; the model gives no result an "undefined" status. PTX's
  definedness condition is a separate predicate, `shfl_defined active membermask mode lane b c` (the executing lane
  is in membermask, and source lane `j` is active and in membermask), and only `shfl_full_warp_defined` uses it.
  The reduction and scan programs below take no active or membermask input: they are full-warp programs by
  construction, and `shfl_full_warp_defined` shows that with active = membermask = 0xFFFFFFFF the shuffle of every
  lane < 32 is defined.
* `cuda_c mode w = (32 - w) * 256 + (mode = up ? 0 : 31)`: the `c` CUDA passes for width `w`
  (`__shfl_up_sync`: `(32 - w) << 8`; down/xor/idx: `((32 - w) << 8) | 0x1f`). Widths are written `w = 2 ^ k`, `k ≤ 5`.
* Programs over a symbolic lane-value function `v : ℕ → ℕ`, every step a 32-bit register update (`% 2^32`):
  `xor_allreduce` (`x += __shfl_xor_sync(FULL, x, b)`, b = 16, 8, 4, 2, 1), `down_reduce`
  (`x += __shfl_down_sync(FULL, x, b)`, b = 16 .. 1; an out-of-range lane reads its own x, as the exact rule says),
  `down_gated_reduce` (the same with `if (pval) x += y`), `ks_scan` (Kogge-Stone: `y = __shfl_up_sync(FULL, x, b);
  if (pval) x += y`, b = 1, 2, 4, 8, 16), and the width-w versions `seg_xor_allreduce`, `seg_down_reduce`, `seg_scan`
  (offsets `halves k` = w/2 .. 1 and `doubles k` = 1 .. w/2, with `cuda_c _ (2 ^ k)`), all built from one generic
  step `step g s x l = (x l + (g l ? x (s l) : 0)) % 2^32`.
* `ballot active pred` = the word whose bit `l < 32` is `active_l && pred_l` (`mask_upto`, defined per lane);
  `vote_any`, `vote_all`, `vote_uni` per lane over the active lanes; `popc x = Σ_{k<32} (x / 2^k) % 2`;
  `match_any v active l` = mask of active lanes `k` with `v k = v l`; `match_all v active l` = `active % 2^32` if
  every active lane holds `v l`, else 0.

How finite facts are proved: by computation. A Bool checker over the finite range (e.g. all `k < 6`, `lane < 32`,
`b < 32`) is closed by `refl` (AnTT evaluates it, with the native ℕ extension computing the arithmetic and the bit
operations: see "Trusted base" below), and `of_all_below` / `of_all_below3` turn it into the ∀-statement. Facts
about all `v : ℕ → ℕ` are proved symbolically: a generic soundness lemma (`step_sound`, `run_sound`) shows each step
maps "lane l holds Σ_k C l k · v k (mod 2^32)" to the same with the stepped coefficient table, and the final table
is then computed.

## Theorems (all `pub` in GpuWarp.antt, no holes, no axioms)

Every row keeps the hypotheses of its AnTT statement. Notation: `w = 2 ^ k`; "CUDA's c" is `c = cuda_c mode w` for
the row's mode; `j` and `pval` are `shfl_j` and `shfl_pval` of the row's mode, lane, b and c. All numbers are
naturals (so `lane - b` stops at 0).

| # | AnTT name | Statement in plain words, with the hypotheses of the AnTT statement |
|---|---|---|
| 1 | `shfl_src_lane_lt` | For every mode, b and c, and lane < 32: `j < 32` (a real lane), and `pval = false` implies `j = lane`. |
| 1 | `shfl_j_bmod`, `shfl_pval_bmod` | For every mode, lane, b and c: `j` and `pval` with b equal those with `b % 32` (only `b % 32` is read). |
| 2 | `shfl_segment` | For k ≤ 5, mode < 4, lane < 32 and every b, with b < w when mode = 2 (bfly), and CUDA's c: `j / w = lane / w`, the source stays in the lane's segment. Per mode: `shfl_segment_up`, `shfl_segment_down`, `shfl_segment_idx` (k ≤ 5, lane < 32, every b) and `shfl_segment_bfly` (k ≤ 5, lane < 32, b < w). |
| 2 | `shfl_bfly_no_later_segment` | For k ≤ 5, lane < 32, CUDA's c (`cuda_c 2 w`) and every b (also b ≥ w): `j / w ≤ lane / w`, the source is never in a later segment. It can be in an earlier one: `shfl_bfly_wide_examples` (extras) shows lane 5 reading lane 3 at width 4 with b = 6. |
| 3 | `shfl_idx_full` | Full width (`c = cuda_c 3 32 = 31`), lane < 32 and every b: `j = b % 32` and pval true (a broadcast). |
| 3 | `shfl_bfly_full` | Full width (`c = cuda_c 2 32 = 31`), lane < 32 and **b < 32**: `j = lane xor b` and pval true. For every b: `shfl_bfly_full_mod` (extras), with `b % 32` in place of b. |
| 3 | `shfl_down_full` | Full width (`c = cuda_c 1 32 = 31`), lane < 32 and **b < 32**: if `lane + b ≤ 31` then `j = lane + b` and pval true; if `31 < lane + b` then `j = lane` and pval false. For every b: `shfl_down_full_mod` (extras). |
| 3 | `shfl_up_full` | Full width (`c = cuda_c 0 32 = 0`), lane < 32 and **b < 32**: if `b ≤ lane` then `j = lane - b` and pval true; if `lane < b` then `j = lane` and pval false. For every b: `shfl_up_full_mod` (extras). |
| 3 | `shfl_up_closed` | For k ≤ 5, CUDA's c (`cuda_c 0 w`), lane < 32 and **b < 32**: if `b ≤ lane % w` then `j = lane - b` and pval true; if `lane % w < b` then `j = lane` and pval false. For every b: `shfl_up_closed_mod` (extras). |
| 3 | `shfl_down_closed` | For k ≤ 5, CUDA's c (`cuda_c 1 w`), lane < 32 and **b < 32**: if `lane % w + b < w` then `j = lane + b` and pval true; if `w ≤ lane % w + b` then `j = lane` and pval false. For every b: `shfl_down_closed_mod` (extras). |
| 3 | `shfl_bfly_closed` | For k ≤ 5, CUDA's c (`cuda_c 2 w`), lane < 32 and **b < w**: `j = lane xor b` and pval true. For `b % 32 < w`: `shfl_bfly_closed_mod` (extras). |
| 3 | `shfl_idx_closed` | For k ≤ 5, CUDA's c (`cuda_c 3 w`), lane < 32 and **b < 32**: `j = (lane / w) * w + b % w` and pval true. Proved here for b < 32 only; `shfl_idx_closed_mod` (extras) gives the same for every b. |
| 3 | `shfl_bfly_involution`, `shfl_bfly_injective` | For k ≤ 5, CUDA's c (`cuda_c 2 w`) and **b < w**: for lane < 32, `j(j(lane)) = lane` (an involution); for l1, l2 < 32, `j(l1) = j(l2)` implies `l1 = l2`. With `shfl_bfly_onto` (extras: every lane m < 32 is `j` of some lane < 32) and the range fact of `shfl_src_lane_lt`, the source map is a permutation of the 32 lanes. |
| 3 | `cuda_c_full` | `cuda_c 0 32 = 0` and `cuda_c m 32 = 31` for m = 1, 2, 3. |
| 3 | `shfl_pack_decode` | For every mode, b, c and lane < 32: `shfl_pack % 32 = j` and `shfl_pack / 32 = (pval ? 1 : 0)`, where `shfl_pack = j + (pval ? 32 : 0)` is the oracle's packed result. |
| 3 | `shfl_full_warp_defined` | For every mode, b, c and lane < 32: `shfl_defined 0xFFFFFFFF 0xFFFFFFFF mode lane b c = true` (with every lane active and in membermask, the shuffle is defined). |
| 4 | `xor_allreduce_sum` | For every `v : ℕ → ℕ` (symbolic) and lane l < 32: five stages b = 16, 8, 4, 2, 1 of `x_l := (x_l + shfl 2 x l b (cuda_c 2 32)) % 2^32` (the model's shfl.bfly) leave `(Σ_{k<32} v k) % 2^32`. The brief's literal program `x_l := (x_l + x_(l xor b)) % 2^32` is `lit_xor_allreduce` (extras); `lit_xor_allreduce_eq` shows that it equals `xor_allreduce` on every lane l < 32, and `lit_xor_allreduce_sum` states Theorem 4 for it directly. |
| 5 | `down_reduce_lane0` | For every `v`: five down stages b = 16 .. 1, `x_l := (x_l + shfl 1 x l b (cuda_c 1 32)) % 2^32`, leave lane 0 holding `(Σ_{k<32} v k) % 2^32`. |
| 5 | `down_reduce_lanes`, `down_coef_shape` | For every `v` and lane l < 32: lane l ends with `(Σ_{k<32} down_coef l k · v k) % 2^32` for an explicit computed weight table `down_coef`; for l < 32 its weights are 0 for every k < l and add up to 32 over k < 32. A lane whose source `lane + b` is out of range reads its own value and adds it to itself: `down_step_out_of_range` (extras). |
| 5 | `down_gated_suffix`, `down_gated_lane0` | With `if (pval) x += y` instead: for every `v` and lane l < 32, `down_gated_reduce v l ≡ Σ_{l ≤ q < 32} v q (mod 2^32)` (the AnTT statement takes `% 2^32` on both sides); for lane 0 the same with the whole warp's sum. |
| 6 | `ks_scan_prefix` | For every `v` and lane l < 32: Kogge-Stone with shfl.up (`c = cuda_c 0 32 = 0`, stages 1, 2, 4, 8, 16, adding only where pval is true) leaves `(Σ_{k ≤ l} v k) % 2^32` in lane l. |
| 7 | `ballot_bit`, `ballot_and`, `ballot_word` | For all naturals a, p and every l: bit l of `ballot a p` is `l < 32 ∧ bit l of a ∧ bit l of p`; `ballot a p = (a & p) % 2^32`; and `ballot a p = a & p` when `a < 2^32`. |
| 7 | `vote_any_ballot`, `vote_all_ballot`, `vote_uni_ballot` | For all a, p: any iff `ballot a p ≠ 0`; all iff `ballot a p = a % 2^32` (the active lanes); uni iff `ballot a p = 0` or `ballot a p = a % 2^32`. With no active lane, all holds (vacuously, as in PTX). |
| 7 | `popc_ballot`, `popc_le`, `popc_count` | For all a, p: `popc (ballot a p)` = the number of lanes l < 32 with bit l of a and bit l of p set; for every x, `popc x ≤ 32`; for all x, n: `popc_upto x n` = the number of i < n with bit i of x set (so `popc` counts the low 32 bits). |
| 8 | `match_any_bit`, `match_any_self`, `match_any_symm`, `match_any_trans` | For all v, a, l, k: bit k of `match_any v a l` is `k < 32 ∧ bit k of a ∧ v k = v l`. For l < 32 with l active: l is in its own match set. For l, k < 32, both active: k ∈ match(l) iff l ∈ match(k). For all l, k, m: k ∈ match(l) and m ∈ match(k) imply m ∈ match(l) (no further hypotheses). |
| 8 | `match_all_any`, `match_all_agree`, `match_all_differ` | For all v, a, l: `match_all v a l = a % 2^32` if `match_any v a l = a % 2^32`, else 0; it is `a % 2^32` when every active lane k < 32 has `v k = v l`, and 0 when some active lane k < 32 has `v k ≠ v l`. |
| 9 | `seg_xor_allreduce_sum` | For k ≤ 5, every `v` and lane l < 32, with CUDA's c: the width-w butterfly leaves lane l holding the sum of its own segment, `≡ Σ_{q<32, q / w = l / w} v q (mod 2^32)` (both sides taken `% 2^32`; for k = 0 the program is empty and the lane keeps `v l`). |
| 9 | `seg_down_reduce_leader` | For k ≤ 5, every `v` and lane l < 32 with `l % w = 0` (a segment leader), with CUDA's c: the width-w down reduction leaves the leader holding its segment's sum (mod 2^32, both sides). |
| 9 | `seg_scan_prefix` | For k ≤ 5, every `v` and lane l < 32, with CUDA's c: the width-w Kogge-Stone leaves lane l holding `Σ_{q ≤ l, q / w = l / w} v q (mod 2^32, both sides)`, the inclusive prefix within its segment. |

Supporting lemmas (also proved): `max_lane_lt`, `raw_j_lt`, the reflection lemmas `of_all_below2/3`, the linear
combination calculus `lin_add`, `lin_ext`, `lin_ind`, `lin_unit`, `lin_one`, `step_sound`, `run_sound`,
`fsum_prefix`, `fsum_ext`, `fsum_all`, the mask calculus `test_bit_mask`, `mask_zero_iff`, `mask_eq_iff`, `mask_self`,
and the oracle-side lemmas `pack_true`, `pack_false`, `pack_parts`, `raw_j_word`, `raw_p_word`, `vote_any_word`,
`vote_all_word`, `vote_uni_word`, `cuda_c_word`, `or32`, `popc_upto_step`.

## Corollaries added after review (extras/corollaries, GpuWarp.antt unchanged)

`extras/corollaries/` is an AnTT project (library `gpumodel`, `native-extensions: ["nat"]`). Its `src/GpuWarp.antt`
is a byte copy of `GpuWarp.antt` (sha256 `cc96caff2ee02cd7ebe17f4cc0e2deb5bf835834045a3e19c77642afe5886581` for
both; `receipts/v2/extras_theory_sha256.txt`), imported unchanged as `gpumodel.GpuWarp`, and `src/Corollaries.antt`
proves the statements below from it. Checked through the suite's gate in a brand-new cache
(`GpuWarp.antt` 191 and `Corollaries.antt` 16 declarations admitted, 0 rejected, 0 with holes, 207 in the library, `receipts/v2/extras_check.txt`) and by antt-core
(both kernels (new, proved) checked 52 modules and 6,290 items, 1,396 of them answered by the native ℕ extension, and passed, `receipts/v2/extras_dual_kernel.txt`). 30 deliberately wrong variants, at least two per
theorem, are all rejected (`receipts/v2/extras_mutants.json`, below).

| AnTT name (Corollaries.antt) | Statement in plain words, with the hypotheses of the AnTT statement |
|---|---|
| `mod32_pow` | For k ≤ 5 and every b: `b % 32 % 2^k = b % 2^k`. |
| `shfl_up_full_mod` | Full width (`cuda_c 0 32`), lane < 32, **every b**: if `b % 32 ≤ lane` then `j = lane - b % 32` and pval true; if `lane < b % 32` then `j = lane` and pval false. |
| `shfl_down_full_mod` | Full width (`cuda_c 1 32`), lane < 32, every b: if `lane + b % 32 ≤ 31` then `j = lane + b % 32` and pval true; if `31 < lane + b % 32` then `j = lane` and pval false. |
| `shfl_bfly_full_mod` | Full width (`cuda_c 2 32`), lane < 32, every b: `j = lane xor (b % 32)` and pval true. |
| `shfl_up_closed_mod` | k ≤ 5, CUDA's c (`cuda_c 0 w`), lane < 32, every b: if `b % 32 ≤ lane % w` then `j = lane - b % 32` and pval true; if `lane % w < b % 32` then `j = lane` and pval false. |
| `shfl_down_closed_mod` | k ≤ 5, CUDA's c (`cuda_c 1 w`), lane < 32, every b: if `lane % w + b % 32 < w` then `j = lane + b % 32` and pval true; if `w ≤ lane % w + b % 32` then `j = lane` and pval false. |
| `shfl_bfly_closed_mod` | k ≤ 5, CUDA's c (`cuda_c 2 w`), lane < 32, every b with `b % 32 < w`: `j = lane xor (b % 32)` and pval true. |
| `shfl_idx_closed_mod` | k ≤ 5, CUDA's c (`cuda_c 3 w`), lane < 32, every b: `j = (lane / w) * w + b % w` and pval true. |
| `lit_xor_step`, `lit_xor_allreduce` (definitions) | The brief's literal butterfly stage `x_l := (x_l + x_(l xor b)) % 2^32` and its five stages b = 16, 8, 4, 2, 1. |
| `xor_step_agree` | For b < 32 and x, y that agree on every lane < 32: the model's stage `xor_step b x` and the literal stage `lit_xor_step b y` agree on every lane l < 32 (by `shfl_bfly_full`, the model's source is `l xor b`, a lane). |
| `lit_xor_allreduce_eq` | For every `v` and lane l < 32: `lit_xor_allreduce v l = xor_allreduce v l`. |
| `lit_xor_allreduce_sum` | For every `v` and lane l < 32: `lit_xor_allreduce v l = (Σ_{k<32} v k) % 2^32` (Theorem 4 for the literal program: every lane holds the warp sum). |
| `shfl_bfly_onto` | For k ≤ 5, CUDA's c (`cuda_c 2 w`), b < w and every lane m < 32: some lane l < 32 has `j(l) = m` (namely `l = j(m)`). |
| `down_step_out_of_range` | Full width, for every x, b < 32 and lane l < 32 with `31 < l + b`: the down stage gives `(x_l + x_l) % 2^32` (the lane reads its own value). |
| `shfl_bfly_wide_examples` | Width 4 (`cuda_c 2 4`), b = 6 (≥ w): lane 5 (segment 1) gets `j = 3` (segment 0) with pval true; lane 1 gets `j = 1` with pval false, since its partner 7 is in a later segment. |

## The oracle (gpu_mm_warp.rt): what it exports

Each export is `#[total]`, `extern "C"`, scalar `u32` in and out, and its `ensures` gives the result in terms of
the theory, so the source body is proved against the model (contract answers in `Lib.antt`, the popc loop invariant
in `Invariants.antt`). The contracts have no `requires` clause: they hold for all u32 inputs.

| Export | Proved contract |
|---|---|
| `gpu_mm_warp_shfl_src(mode, lane, b, c)` | `result ≡ shfl_pack (mode % 4) (lane % 32) b c`, i.e. `j \| (pval << 5)` (`shfl_pack = j + (pval ? 32 : 0)`, `shfl_pack_decode`). b and c masked as in SHFL_SPEC; mode is taken % 4 and lane % 32. |
| `gpu_mm_warp_ballot(active, pred)` | `result ≡ ballot active pred` (the per-lane definition) |
| `gpu_mm_warp_popc(x)` | `result ≡ popc x` (a 32-step loop with invariant `count = popc_upto x i`) |
| `gpu_mm_warp_any(active, pred)` | `result ≡ cond (vote_any active pred) 1 0` |
| `gpu_mm_warp_all(active, pred)` | `result ≡ cond (vote_all active pred) 1 0` |
| `gpu_mm_warp_uni(active, pred)` | `result ≡ cond (vote_uni active pred) 1 0` |
| `gpu_mm_warp_cuda_c(mode, width)` | `result ≡ cuda_c (mode % 4) width` (for width > 32 the shift is clamped to 0, natural subtraction) |

## Receipts

| Receipt | What it shows | sha256 |
|---|---|---|
| `runs/final/build_receipt.json` | Full build, every stage rc 0 (bodies, object, imports, shared-image, theorem, typing, `verdict -O3 --no-fallback`), status passed, `forbidden_token_scan: []`, no `--unproved`; library `runs/final/gpu_mm_warp_proved.so` | `e0cfa9191d0d79d5c4f118a9aeb4411d0e4b2de1d19428319eb4d97beb88138e` |
| `runs/final/gpu_mm_warp_proved.so` | The oracle library whose source bodies are proved (the executable itself is tested, not proved) | `a9d5f0c14006b30e1283da7557620a4cb0524abbb7b3c53d23de842d6b26dbbb` |
| `receipts/dual_kernel.txt` | `antt_check.sh --fresh --dual`: GpuWarp.antt checked standalone in a brand-new cache (191 declarations admitted, 0 rejected, 0 holes), then antt-core with both kernels (new, proved): 50 modules, 6,242 items, 1,364 of them answered by the native ℕ extension, `ANTT_CORE_DUAL_RC=0` | `a8ba6489920a053f7c05ca1f4be0d8039d09a6c3c3c5607f4d2f1485f5c73267` |
| `receipts/mutants.json` | 13 wrong variants, 13 REJECTED (each with its edit, command, exit code, first error line), plus 1 positive control ACCEPTED | `665d6baf4addff2d92caa9881a0aa551524a90193bbe96035156b48871ec6c06` |
| `receipts/native_test.json` | 41,080,632 cases, 0 mismatches, made by the original test script (then named `test_native.py`, now kept as `test_native_v1.py`): shfl_src exhaustive over 4 × 32 × 32 × 8192 = 33,554,432 cases + 2,000,000 random high-bit cases + 20,000 ctypes spot checks; votes/ballot 1,126,400 pairs each; popc 1,000,080 words; cuda_c 520 cases | `e3ea4a659606a949202b99c2774468dbad493d348c7710de162713e665bd136e` |
| `receipts/v2/extras_check.txt` | `antt check -j 1 src` of `extras/corollaries` through the gate in a brand-new cache: `GpuWarp.antt` 191 and `Corollaries.antt` 16 declarations admitted, 0 rejected, 0 with holes, 207 in the library, `ANTT_CHECK_RC=0` | `86a5b51e30e5fd78674ee1543ae37ca769cf500e251e807d547ea3f7b5df54b6` |
| `receipts/v2/extras_dual_kernel.txt` | The same check output, then `antt-core --kernel both --allow-native-ext nat --hashes` over that cache through the gate: both kernels (new, proved) checked 52 modules and 6,290 items, 1,396 of them answered by the native ℕ extension, and passed, `ANTT_CORE_DUAL_RC=0` | `5da9b9e20f836084cf4d788b92278ff9830e489de5d02f0e3b4a8b7f4c7288dc` |
| `receipts/v2/extras_theory_sha256.txt` | sha256 of `GpuWarp.antt` and of its copy `extras/corollaries/src/GpuWarp.antt`: equal, and `cmp` finds them byte-identical | `853e994044577629896940aa47a9c75d5604e726a773975e6ed15c314c646612` |
| `receipts/v2/extras_mutants.json` | 30 wrong variants of the new theorems and definitions, 30 REJECTED, each with its edit, a counterexample, the command, the exit code and its first error, which lies in the targeted declaration | `461717f3e2df462d79ad11bdef0f2ed066fb4ea76d909dcefa49c700fe9dea4d` |
| `receipts/v2/extras_mutant_counterexamples.json` | Each mutant's counterexample evaluated with a Python transcription of the GpuWarp definitions (the mutated claim is false there; the corrected claims hold at the same points) | `7e91c522927805a7fd653ef0360038339c9f5105b2bfa53e61a0db56bc8b0c38` |
| `receipts/v2/native_test.json` | Re-run with `test_native.py` v2 (harness in `receipts/v2/native/`): 41,080,632 cases, 0 mismatches, identical to `receipts/native_test.json` in every data field; the 520 cuda_c cases split as 256 with CUDA widths 1..32 and 264 of the documented convention | `bef1faed8c10572a629c864b725c15c32fa5a58dba8d7c82403b9f5fda7002d9` |
| `receipts/v2/native_test.log` | Its console output and exit status (`EXIT=0`) | `e62290076f332736bb52f0da3cd707b67214b93080da85703dca7d835694cb55` |

Inputs: `GpuWarp.antt` `cc96caff2ee02cd7ebe17f4cc0e2deb5bf835834045a3e19c77642afe5886581`, `gpu_mm_warp.rt` `67f1576542979bb3998ebe500f913835bab49136f7dd9e1a5be4cb42e5c64128`, `Lib.antt` `1e29a7517a52fd11b0880e7920452bebe2002cb50b537bcd773887448b20a1ca`,
`Invariants.antt` `fa4c1b53913ae37f11a75b4f0c04c8bbe5d3c7984fca6ba3e98d748c08ea8629`, `SpecLib.antt` `06a8944542239e40603a3befe708b37176ccc18665eea740bdf8e943274bb9b3`, `crate.json` `173fc4c8847e5f884b8d8926d2a2f931b5fc6b4551178faa29e6a8311f491489`,
`mutants.py` `93cb1cf51d9f9e6bc42cc9f895c00f2d820ac076eb137ada7f0a07ad7cd7b7d4`, `test_native_v1.py` (the original test script, which made `receipts/native_test.json`) `b7b9d281cfba544054e42546318f6698e5cd418f096449c522e95bf45ad01446`.
After review: `test_native.py` v2 `c6c3778b340aff52e6e225b736ae6b7f80121c3864eea2d49f6aa2cbdd4fcc15`, `extras/corollaries/src/Corollaries.antt` `34a751383f01e65d871372c261533875736564022516bb5c8cea3c60a58b4ff3`, `extras/corollaries/src/Lib.antt` `87b57adc70db68750991ba8893889d1acd846d3d7af7746f91ed7b9ca9aa1b29`, `extras/corollaries/antt-project.json` `c0aadd4aaec3c21c77609c33f3de3a4d3df6dff33c6682da46afc09f72aa8b57`.

### Mutants (receipts/mutants.json)

| id | where | wrong variant | checked by | exit | first error (abridged) |
|---|---|---|---|---|---|
| m01 | mutants/m01/GpuWarp.antt | pval boundary off by one: down/bfly/idx use j < maxLane instead of j <= maxLane (definition and the T1 proof step that reads it) | antt_check.sh | 1 (REJECTED) | src/Lib.antt:215:14: TypeMismatch: in `cf_down_ok`: as printed, the two types differ only where one has `true` (expected), right after `… 6 (λ k. all_ |
| m02 | mutants/m02/GpuWarp.antt | segmask decoded from c >> 7 instead of c >> 8 (everywhere, consistently) | antt_check.sh | 1 (REJECTED) | src/Lib.antt:130:13: TypeMismatch: in `seg_up_ok`: expected type `false ≡ true`, but this has type `false ≡ false` |
| m03 | mutants/m03/GpuWarp.antt | butterfly all-reduce with the last stage wrong (offsets 16, 8, 4, 2, 2: bit 0 never combined), consistently in program, table and proof | antt_check.sh | 1 (REJECTED) | src/Lib.antt:479:15: TypeMismatch: in `xor_coef_ok`: as printed, the two types differ only where one has `true` (expected), right after `all_below 32  |
| m04 | mutants/m04/GpuWarp.antt | Kogge-Stone scan without the pval gate (always adds the shfl.up value) | antt_check.sh | 1 (REJECTED) | src/Lib.antt:586:14: TypeMismatch: in `ks_coef_ok`: expected type `false ≡ true`, but this has type `false ≡ false` |
| m05 | mutants/m05/GpuWarp.antt | dropped hypothesis: bfly segment containment claimed for every b < 32 (not only b < w) | antt_check.sh | 1 (REJECTED) | src/Lib.antt:143:15: TypeMismatch: in `seg_bfly_ok`: expected type `false ≡ true`, but this has type `false ≡ false` |
| m06 | mutants/m06/GpuWarp.antt | wrong vote.all: true when no active lane has its predicate | antt_check.sh | 1 (REJECTED) | src/Lib.antt:790:3: TypeMismatch: in `vote_all_ballot`: as printed, the two types first differ where one has `vote_all a p` (expected), at the start,  |
| m07 | mutants/m07/GpuWarp.antt | wrong idx source: bval & segmask instead of bval & ~segmask | antt_check.sh | 1 (REJECTED) | src/Lib.antt:232:13: TypeMismatch: in `cf_idx_ok`: as printed, the two types differ only where one has `true` (expected), right after `all_below 6 (λ  |
| m08 | mutants/m08/GpuWarp.antt | off-by-one lane bound: ballot over 31 lanes | antt_check.sh | 1 (REJECTED) | src/Lib.antt:688:20: TypeMismatch: in `ballot_bit`: as printed, the two types first differ where one has `ballot` (expected), right after `test_bit (` |
| m09 | mutants/m09/GpuWarp.antt | CUDA width encoding with << 7 instead of << 8 | antt_check.sh | 1 (REJECTED) | src/Lib.antt:130:13: TypeMismatch: in `seg_up_ok`: expected type `false ≡ true`, but this has type `false ≡ false` |
| m10 | mutants/m10/gpu_mm_warp.rt | wrong export body: packs pval at bit 4 (j \| 16) | build_crate.py --upto theorem | 1 (REJECTED) | error: as printed, the two types first differ where one has `bit_or known.raw_j_fn-j.result 16` (expected), at the start, and the other has `cond true |
| m11 | mutants/m11/gpu_mm_warp.rt | wrong export body: segmask from c >> 9 | build_crate.py --upto theorem | 1 (REJECTED) | error: expected type `known.seg.result ≡ known.args.c / 256 % 32`, but this has type `Equal {𝓁} ℕ known.seg.result (known.args.c / 512 % 32)` |
| m12 | mutants/m12/gpu_mm_warp.rt | wrong export body: vote.all compares the ballot with pred instead of active (proof script follows the renamed branch) | build_crate.py --upto theorem | 1 (REJECTED) | error: as printed, the two types differ only where one has `known.args.active` (expected), right after `bit_and known.args.active known.args.pred ≡`,  |
| m13 | mutants/m13/gpu_mm_warp.rt | off-by-one loop bound: popc counts only 31 bits | build_crate.py --upto theorem | 1 (REJECTED) | error: `omega`: the goal does not follow from what it read. All of that holds, and the goal fails, at `known.loop-i.i` = 31, `known.loop-i.count` = 0, |
| c01 | mutants/c01/GpuWarp.antt | control (correct): butterfly offsets 16, 8, 4, 3, 1 still all-reduce, since {16, 8, 4, 3, 1} is a basis of GF(2)^5 | antt_check.sh | 0 (ACCEPTED (expected, control)) |  |

The positive control c01 is a changed but still correct program: butterfly offsets 16, 8, 4, 3, 1 (all-reduce
still holds because these offsets span GF(2)^5). An earlier draft of the mutant list used exactly this change as
"m03" and the checker accepted it; the theorem is semantic, not syntactic, so the draft was wrong, not the checker.
It is kept as a control, and m03 now drops bit 0 (offsets 16, 8, 4, 2, 2).

### Mutants of the corollaries (receipts/v2/extras_mutants.json)

`extras/tools/make_extras_mutants.py` writes each wrong variant to its own project `extras/corollaries-mutants/mNN/`
(byte copies of the theory, `Lib.antt` and the project file, plus `Corollaries.antt` with the edit; it will not
overwrite an existing `mNN`). `extras/tools/run_extras_mutants.sh` checks them one after another inside the same gate
slot as the receipts (`run_extras_all_in_one_slot.sh`), all in one cache folder that is empty at the start of the run: a fresh cache costs about 9 MB on this disk,
so one per mutant would not fit. Sharing is sound for rejections, since cache entries are keyed by content and no
mutated declaration was ever admitted; the corollaries' receipt cache was not used. m01 checked everything; from
m02 on, antt reports that it loads the unchanged theory copy (191 admitted, 0 rejected in every run) and the
unchanged corollaries from that cache on trust, while the mutated declaration is elaborated afresh and refused (its
first error is in the table). `extras/tools/collect_extras_mutants.py`
writes the receipt. Every variant is a false statement or a wrong definition: the receipt gives a counterexample for
each, evaluated by `extras/tools/check_mutant_counterexamples.py` (a Python transcription of the GpuWarp definitions,
`receipts/v2/extras_mutant_counterexamples.json`). A variant counts as REJECTED only if the checker refuses it (exit 1)
and its first error lies in the declaration it targets (for a definition, the first theorem that uses it).

| id | target | kind | wrong variant | why it is false | exit | first error (abridged) |
|---|---|---|---|---|---|---|
| m01 | `mod32_pow` | statement | k ≤ 6 instead of k ≤ 5 | b = 32, k = 6: 32 % 32 % 64 = 0 but 32 % 64 = 32 | 1 (REJECTED) | src/Corollaries.antt:28:83: TacticRefused: in `mod32_pow`: `omega`: the goal does not follow from what it read. All of that holds, and the goal fails, … |
| m02 | `mod32_pow` | statement | b % 16 instead of b % 32 (proof adapted: every branch's omega fact uses b % 16) | b = 16, k = 5: 16 % 16 % 32 = 0 but 16 % 32 = 16 | 1 (REJECTED) | src/Corollaries.antt:39:58: TacticRefused: in `mod32_pow`: `omega`: the goal does not follow from what it read. All of that holds, and the goal fails, … |
| m03 | `shfl_up_full_mod` | statement | the plain wording without b % 32 (the pre-review README row): b in place of b % 32 | lane 0, b = 32: lane < b, yet bval = 0 so pval is true (j = 0) | 1 (REJECTED) | src/Corollaries.antt:49:21: TypeMismatch: expected type `b % 32 ≤ lane`, but this has type `b ≤ lane` — `omega` may prove what is wanted; `omega h` al … |
| m04 | `shfl_up_full_mod` | statement | off by one: b % 32 ≤ lane + 1 in the first case | lane 0, b = 1: 1 ≤ 1, yet pval is false (j = 0) | 1 (REJECTED) | src/Corollaries.antt:49:21: TypeMismatch: in `shfl_up_full_mod`: expected type `b % 32 ≤ lane`, but this has type `b % 32 ≤ lane + 1` |
| m05 | `shfl_down_full_mod` | statement | the plain wording without b % 32 (the pre-review README row): b in place of b % 32 | lane 0, b = 32: 31 < lane + b, yet bval = 0 so pval is true (j = 0) | 1 (REJECTED) | src/Corollaries.antt:60:21: TypeMismatch: in `shfl_down_full_mod`: expected type `lane + b % 32 ≤ 31`, but this has type `lane + b ≤ 31` |
| m06 | `shfl_down_full_mod` | statement | off by one: lane + b % 32 ≤ 32 in the first case | lane 1, b = 31: 32 ≤ 32, yet source 32 is out of range: pval false, j = 1 | 1 (REJECTED) | src/Corollaries.antt:60:21: TypeMismatch: in `shfl_down_full_mod`: expected type `lane + b % 32 ≤ 31`, but this has type `lane + b % 32 ≤ 32` |
| m07 | `shfl_bfly_full_mod` | statement | j = lane xor b (no % 32) | lane 0, b = 32: j = 0 xor 0 = 0, not 0 xor 32 = 32 | 1 (REJECTED) | src/Corollaries.antt:68:4: TypeMismatch: in `shfl_bfly_full_mod`: expected type `shfl_j 2 lane b (cuda_c 2 32) ≡ bit_xor lane b`, but this has type `s … |
| m08 | `shfl_bfly_full_mod` | statement | pval false instead of true | lane 0, b = 0: pval is true | 1 (REJECTED) | src/Corollaries.antt:68:46: TypeMismatch: in `shfl_bfly_full_mod`: expected type `shfl_pval 2 lane b (cuda_c 2 32) ≡ false`, but this has type `shfl_p … |
| m09 | `shfl_up_closed_mod` | statement | the plain segmented wording without b % 32: b in place of b % 32 | k = 5, lane 0, b = 32: lane % 32 < b, yet pval is true (j = 0) | 1 (REJECTED) | src/Corollaries.antt:78:21: TypeMismatch: in `shfl_up_closed_mod`: expected type `b % 32 ≤ lane % 2 ^ k`, but this has type `b ≤ lane % 2 ^ k` |
| m10 | `shfl_up_closed_mod` | statement | segment ignored: b % 32 ≤ lane instead of b % 32 ≤ lane % w in the first case | k = 0 (w = 1), lane 1, b = 1: 1 ≤ 1, yet the source leaves the 1-lane segment: pval false, j = 1 | 1 (REJECTED) | src/Corollaries.antt:78:21: TypeMismatch: in `shfl_up_closed_mod`: expected type `b % 32 ≤ lane % 2 ^ k`, but this has type `b % 32 ≤ lane` |
| m11 | `shfl_down_closed_mod` | statement | j = lane + b (no % 32) in the first case | k = 5, lane 0, b = 33: j = 1, not 33 | 1 (REJECTED) | src/Corollaries.antt:89:27: TypeMismatch: in `shfl_down_closed_mod`: expected type `shfl_j 1 lane b (cuda_c 1 (2 ^ k)) ≡ lane + b`, but this has type  … |
| m12 | `shfl_down_closed_mod` | statement | off by one: lane % w + b % 32 ≤ w in the first case | k = 1 (w = 2), lane 0, b = 2: 2 ≤ 2, yet source 2 is outside segment 0: pval false, j = 0 | 1 (REJECTED) | src/Corollaries.antt:89:21: TypeMismatch: in `shfl_down_closed_mod`: expected type `lane % 2 ^ k + b % 32 < 2 ^ k`, but this has type `lane % 2 ^ k +  … |
| m13 | `shfl_bfly_closed_mod` | statement | dropped hypothesis b % 32 < w (proof's argument replaced by omega) | k = 2 (w = 4), lane 1, b = 6: lane xor b = 7 lies in a later segment: pval false, j = 1 | 1 (REJECTED) | src/Corollaries.antt:96:50: TacticRefused: in `shfl_bfly_closed_mod`: `omega`: the goal does not follow from what it read. All of that holds, and the  … |
| m14 | `shfl_bfly_closed_mod` | statement | off by one: b % 32 ≤ w | k = 2 (w = 4), lane 1, b = 4: lane xor b = 5 lies in the next segment: pval false, j = 1 | 1 (REJECTED) | src/Corollaries.antt:96:50: TypeMismatch: in `shfl_bfly_closed_mod`: expected type `b % 32 < 2 ^ k`, but this has type `b % 32 ≤ 2 ^ k` |
| m15 | `shfl_idx_closed_mod` | statement | b % 32 instead of b % w in the source | k = 2 (w = 4), lane 0, b = 5: j = 0 + 5 % 4 = 1, not 5 | 1 (REJECTED) | src/Corollaries.antt:104:4: TypeMismatch: in `shfl_idx_closed_mod`: as printed, the two types differ only where one has `32` (expected), right after ` … |
| m16 | `shfl_idx_closed_mod` | statement | segment base dropped: j = b % w | k = 0 (w = 1), lane 1, b = 0: j = 1, not 0 | 1 (REJECTED) | src/Corollaries.antt:104:4: TypeMismatch: in `shfl_idx_closed_mod`: expected type `shfl_j 3 lane b (cuda_c 3 (2 ^ k)) ≡ b % 2 ^ k`, but this has type  … |
| m17 | `xor_step_agree` | statement | dropped hypothesis b < 32 (its two uses replaced by omega) | b = 32, x = y = indicator of lane 32, l = 0: the model reads lane 0 (bval = 0) and gets 0, the literal stage reads lane 32 and gets 1 | 1 (REJECTED) | src/Corollaries.antt:123:33: TacticRefused: in `xor_step_agree`: `omega`: the goal does not follow from what it read. All of that holds, and the goal  … |
| m18 | `xor_step_agree` | definition | wrong literal stage: x_(l or b) instead of x_(l xor b) in lit_xor_step | b = 1, x = y = indicator of lane 0, l = 1: the model stage gives 1, the or-stage gives 0 | 1 (REJECTED) | src/Corollaries.antt:127:3: TypeMismatch: in `xor_step_agree`: computed as far as they go, the two types differ only where one has `bit_or` (expected) … |
| m19 | `lit_xor_allreduce_eq` | definition | wrong literal program: offsets 16, 8, 4, 2, 2 (bit 0 never combined) | v = indicator of lane 1, l = 0: the model gives 1 (the warp sum), the wrong program 0 | 1 (REJECTED) | src/Corollaries.antt:141:3: TypeMismatch: in `lit_xor_allreduce_eq`: computed as far as they go, the two types differ only where one has `2` (expected … |
| m20 | `lit_xor_allreduce_eq` | statement | off by one: l < 33 | l = 32, v = indicator of lane 32: the model's lane 32 always reads itself (32), the literal program reads lanes 32..63 (1) | 1 (REJECTED) | src/Corollaries.antt:141:13: TypeMismatch: expected type `l < 32`, but this has type `l < 33` — `omega` may prove what is wanted; `omega h` also reads … |
| m21 | `lit_xor_allreduce_sum` | statement | lane_sum v 31 (a lane dropped from the sum) | v = indicator of lane 31, l = 0: the program gives 1, lane_sum v 31 = 0 | 1 (REJECTED) | src/Corollaries.antt:145:32: TypeMismatch: in `lit_xor_allreduce_sum`: expected type `lit_xor_allreduce v l ≡ lane_sum v 31 % 4294967296`, but this ha … |
| m22 | `lit_xor_allreduce_sum` | statement | no % 2^32 on the sum | v k = 2^27 for all k, l = 0: the program gives 2^32 % 2^32 = 0, lane_sum v 32 = 2^32 | 1 (REJECTED) | src/Corollaries.antt:145:32: TypeMismatch: in `lit_xor_allreduce_sum`: expected type `lit_xor_allreduce v l ≡ lane_sum v 32`, but this has type `lit_x … |
| m23 | `shfl_bfly_onto` | statement | b < 32 instead of b < w | k = 2 (w = 4), b = 6, m = 7: no lane l < 32 has source 7 (lane 1 reads itself, lane 7 reads lane 1) | 1 (REJECTED) | src/Corollaries.antt:153:120: TypeMismatch: in `shfl_bfly_onto`: expected type `b < 2 ^ k`, but this has type `b < 32` — `omega` may prove what is wan … |
| m24 | `shfl_bfly_onto` | statement | preimage claimed below 16 | k = 0 (w = 1), b = 0, m = 31: the only lane with source 31 is 31 | 1 (REJECTED) | src/Corollaries.antt:153:38: TypeMismatch: in `shfl_bfly_onto`: expected type `shfl_j 2 m b (cuda_c 2 (2 ^ k)) < 16`, but this has type `shfl_j 2 m b  … |
| m25 | `down_step_out_of_range` | statement | dropped hypothesis 31 < l + b (its use replaced by omega) | b = 1, l = 0, x = indicator of lane 1: the stage gives 1, (x 0 + x 0) % 2^32 = 0 | 1 (REJECTED) | src/Corollaries.antt:160:40: TacticRefused: in `down_step_out_of_range`: `omega`: the goal does not follow from what it read. All of that holds, and t … |
| m26 | `down_step_out_of_range` | statement | reads x (l + b) (the raw, out-of-range source) instead of x l | b = 1, l = 31, x = indicator of lane 32: the stage gives 0, (x 31 + x 32) % 2^32 = 1 | 1 (REJECTED) | src/Corollaries.antt:161:3: TypeMismatch: in `down_step_out_of_range`: computed as far as they go, the two types differ only where one has `(l + b)` ( … |
| m27 | `shfl_bfly_wide_examples` | statement | lane 5 claimed to read lane 7 | width 4, lane 5, b = 6: j = 3 | 1 (REJECTED) | src/Corollaries.antt:169:28: TypeMismatch: in `shfl_bfly_wide_examples`: computed as far as they go, the two types are `Path ℕ 3 7` (expected) and `Pa … |
| m28 | `shfl_bfly_wide_examples` | statement | lane 1 claimed to have pval true | width 4, lane 1, b = 6: pval is false | 1 (REJECTED) | src/Corollaries.antt:169:46: TypeMismatch: in `shfl_bfly_wide_examples`: computed as far as they go, the two types are `Path Bool false true` (expecte … |
| m29 | `xor_step_agree` | statement | agreement assumed only on lanes < 16 | b = 0, x = 0, y = indicator of lane 16, l = 16: the model stage gives 0, the literal stage 2 | 1 (REJECTED) | src/Corollaries.antt:125:28: TypeMismatch: expected type `l < 16`, but this has type `l < 32` — `omega` may prove what is wanted; `omega h` also reads … |
| m30 | `lit_xor_allreduce_eq` | statement | compared with only four model stages (b = 16, 8, 4, 2) | v = indicator of lane 1, l = 0: the literal program gives 1, four model stages give 0 | 1 (REJECTED) | src/Corollaries.antt:141:3: TypeMismatch: in `lit_xor_allreduce_eq`: as printed, the two types first differ where one has `lit_xor_allreduce v l` |

m03, m05 and m09 restate `shfl_up_full`, `shfl_down_full` and `shfl_up_closed` in their pre-review README wording,
for every b (b in place of `b % 32`, without `b < 32`). The checker refuses all three; lane 0, b = 32 (source lane 0
with pval true) is a counterexample to each.

### Native test (receipts/native_test.json, receipts/v2/native_test.json)

`python3 -I test_native.py` loads `runs/final/gpu_mm_warp_proved.so` with ctypes (and, for the 33.5 M shfl cases,
from a C harness compiled with `cc`) and compares every export with a reference written independently from the
PTX ISA text and SHFL_SPEC.md: the shfl reference uses C's signed `int` for `up` (`pval = (j >= maxLane)`) and C's
`~` for the complement, the vote references loop over the 32 lanes, popc is `bin(x).count("1")`, cuda_c is CUDA's
`((32 - w) << 8) | 0x1f` formula. A deliberately wrong reference (down with `<`) differs from the library in
162,176 of the exhaustive cases, so the harness detects a one-character rule change.

How independent the references are:

* The shfl reference and the model are written separately, but both follow the shared `shared/SHFL_SPEC.md`, so a
  fault in SHFL_SPEC itself would be shared and not detected. The independent verifier checked SHFL_SPEC against
  the PTX pseudocode and 32 values computed by hand from the PTX ISA and the CUDA guide
  (`verify/handcheck.py`, `verify/handcheck_result.json`: 0 mismatches).
* cuda_c: 256 of the 520 cases have a CUDA width 1..32 and are checked against CUDA's formula. The other 264 cases
  (width 0 or 33..64) test the module's documented convention, the clamp `s = (32 - width) if width < 32 else 0`
  that `gpu_mm_warp.rt` also uses, not CUDA itself (CUDA defines c only for power-of-two widths up to 32). The v2
  receipt counts the two groups separately (`cases_with_cuda_width_1_to_32`,
  `cases_outside_cuda_domain_documented_convention`, `mismatches_with_cuda_width_1_to_32`).

The script: the first version (kept byte-identical as `test_native_v1.py`, sha256 `b7b9d281…`, which made
`receipts/native_test.json`) always wrote `native/shfl_harness.c` and compiled `native/shfl_harness` beside itself,
whatever output path it was given, and by default wrote `receipts/native_test.json`. Running it again would write
into the module folder and over that receipt, so do not run it without arguments. `test_native.py` v2 (sha256
`c6c3778b…`) differs only in where it writes: the harness folder follows the output file (`<dir of OUT>/native/`,
or a third argument), the output defaults to `receipts/v2/native_test.json`, and the receipt records the script's
sha256 and the harness folder; its references, seeds and case lists are unchanged. Its run produced
`receipts/v2/native_test.json`, with the harness in `receipts/v2/native/` (same `shfl_harness.c`, sha256 `d28be3b8…`);
`native/` was not touched.

## Proved versus tested

* **Proved (AnTT, checked twice: the antt checker and antt-core with both kernels):** every theorem above, about
  the model, and the corollaries in `extras/corollaries`. **Proved (Rattle theorem/typing/verdict):** each export's
  source body meets its `ensures` over the model, for all u32 inputs, and is total; the verdict lists the seven
  proved exports.
* **Tested, not proved:** the compiled library `runs/final/gpu_mm_warp_proved.so`. That it agrees with the
  independent references is tested (exhaustively for `shfl_src` over its meaningful domain; randomized and edge
  cases for the rest). Rattle's verdict covers the source bodies; its own output says "No theorem covers the
  executable. It also trusts the backend, the link, libc and all other code in the image.", and the object stage
  notes "this code is specialized, so no theorem covers it".
* **Neither:** agreement with NVIDIA silicon (the separate `silicon` check), the CUDA driver, ptxas.
* **Trusted base.** (1) Both AnTT kernels accept answers from the native ℕ extension (`"native-extensions":
  ["nat"]` in the project file; antt-core runs with `--allow-native-ext nat`): native code computes the arithmetic
  and the bit operations (`bit_and`, `bit_or`, `bit_xor`) that the `refl`-computed checkers rely on (`seg_*_ok`,
  `cf_*_ok`, `xor_coef_ok`, `ks_coef_ok`, `down_*_ok`, `bfly_*_ok`, ...). In `receipts/dual_kernel.txt` 1,364 of the
  6,242 kernel items took an answer from native code (the first checker's line reports 1,080 items of this library or
  what it reaches); in `receipts/v2/extras_dual_kernel.txt` 1,396 of the 6,290 kernel items took an answer from native code. (2) The checkers themselves: the antt
  binary and antt-core's two kernels. (3) The Rattle side: the compiler build (`compiler_sha256`
  `e3139e4e16e06c7e297405d232fd7d6b14137e4082320cf549ba79e213cd67ae` in the build receipt), its core-library
  contracts (`core.contracts` `1c65486f9bba885c082e73b63842f096c4d2332e2e6d719a3375f37004c2a183`, `core.theorem`
  `454ca3c4f13570cbae8590154fe048928b9912ba2c00ec867d7a93619173691e`), and the backend, the link and libc.
* The verdict is printed as conditional ("the program's MIR keeps `main`'s contract if these axioms hold") and the
  build writes `runs/final/gpu_mm_warp_proved.so.axioms` (`axioms_file_present: true` in the build receipt). Its
  text is the verdict's own statement: the seven exported contracts above and the trust in the backend, the link and
  libc, the same form as the suite's passing smoke crate. The crate declares no axioms and GpuWarp.antt uses none
  (`forbidden_token_scan: []`); neither does `extras/corollaries`.

## Limits (what the model leaves out)

* A specification-level model of the PTX ISA text (SHFL_SPEC transcribed), not NVIDIA's hardware design, SASS
  semantics or microarchitecture; no timing, latency, issue, scoreboards, register banks or power.
* Undefined results are not modeled as such: the model's `shfl` returns `v j` whatever the active set and
  membermask are. PTX's definedness condition is stated separately (`shfl_defined`) and used only by
  `shfl_full_warp_defined`. The reduction and scan programs take no active or membermask input, so they are full-warp
  programs (all 32 lanes active and in membermask) by construction, and in a full warp every shuffle is defined.
  Partial membermasks, inactive or exited lanes, divergence, reconvergence and independent thread scheduling are
  outside M2. The `.sync` rendezvous/agreement semantics (all members executing the same instruction with the same
  mask and qualifiers) are not re-proved here: Dot's warp-collective-agreement proves per-member
  instance/qualifier/mask agreement and a full-width BFLY opposite-half guard
  (`rattle/experiments/masked-softmax-fp32/warp-collective-agreement`, ref
  ee9c4f621ed43a970489bfb2df0470f793d1e99b), on top of the fixed-cohort SIMT generation trace (ref
  c4167f29ca01610fe790ba0fc554e400915f8ce5). M2 covers the general source decoding, the width segments,
  vote/ballot/match and the reduction/scan theorems.
* The closed forms in GpuWarp.antt assume b < 32 (b < w for bfly): for b ≥ 32 their plain wording is false (lane 0,
  b = 32 has source 0 with pval true, since `bval = b % 32`). The `_mod` corollaries in `extras/corollaries` cover
  every b with `b % 32`.
* Data: lane values are ℕ and each program step takes `% 2^32` (b32 registers). 64-bit shuffles (two b32 shuffles),
  floating-point reductions (non-associative), `redux.sync` (sm_80+, not on sm_75) and `match` on b64 as a
  distinct type are not modeled (match here compares naturals).
* Export conventions outside PTX's domain are choices, documented above: mode % 4, lane % 32, and cuda_c's clamp for
  width > 32 (CUDA requires a power of two ≤ 32). b and c follow SHFL_SPEC's masking. The native test checks the
  clamp against the same convention, not against CUDA.
* The native references share `shared/SHFL_SPEC.md` with the model (see the native test section).
* The earlier fixed-program PTX model (`experiments/gpu-execution-proof`: a 5-stage shfl.down over ℕ with a
  simplified keep-own-value rule, lane 0 only) is generalized here: the exact SHFL_SPEC rule, all lanes, mod 2^32,
  both the literal CUDA idiom and the pval-gated reading, every width.

## Independent verification (2026-12-27)

An independent verifier re-did the module's checks; its evidence is in `verify/` (40 MB). Overall verdict:
confirmed with notes (wording and hygiene only).

* **Rebuild:** an independent full build passed all 7 stages (bodies, object, imports, shared-image, theorem,
  typing, `verdict -O3 --no-fallback`, all rc 0), with an empty forbidden-token scan and no `--unproved`. Its library
  is byte-identical to `runs/final/gpu_mm_warp_proved.so` (sha256 `a9d5f0c1…`), and its axioms file is identical too.
  Files: `verify/rebuild/build_receipt.json`, `verify/rebuild.log`.
* **Dual kernel:** a fresh cache (`verify/antt/cache-fresh-1798338878484371690`) admitted 191 declarations, 0
  rejected, 0 with holes (`ANTT_CHECK_RC=0`); antt-core with the kernels new and proved checked 50 modules and 6,242
  items, 1,364 of them answered by the native nat extension, and passed (`ANTT_CORE_DUAL_RC=0`), identical to
  `receipts/dual_kernel.txt`. The theory's sha256 at the start (`verify/theory_sha_at_start.txt`) is the builder's.
  File: `verify/dual_kernel.txt`.
* **Extra mutants:** 9 wrong variants of the verifier's own (`verify/mutants/v01`..`v09`; edits in `manifest.json`,
  `manifest2.json`; results in `results.json`, `results2.json`, `results3.json`), none repeating m01..m13: all 9
  rejected. v01 (popc returns count % 32), v03 (shfl_src returns raw j when pval is false), v06 (up's pval compared
  in ℕ, the signed-compare pitfall) and v07 (CUDA c for up also ors in 0x1f) fail on the meaning; v02, v04 and v05
  fail because their proofs name a branch label that the edit renamed. v08 and v09 redo v02 and v04 with adapted
  omega proofs: each fails only at its exact counterexample (width = 31, s = 0; active & pred = 1 with result 0),
  while the matching correct controls k01 and k02 are accepted.
* **Native re-test:** a byte-identical copy of the original `test_native.py` (sha256 `b7b9d281…`), run with
  `python3 -I` from `verify/native_run/`: 41,080,632 cases, 0 mismatches, identical field by field to
  `receipts/native_test.json` (`verify/native_run/native_test.json`). 32 values computed by hand from the PTX
  pseudocode and the CUDA guide match both libraries (`verify/handcheck.py`, `verify/handcheck_result.json`,
  `verify/handcheck_result_rebuild.json`: 0 mismatches). A separate simulation of PTX and the CUDA idioms
  (`verify/ptx_semantics_check.py`, `.json`) agrees with every closed form, segment fact and reduction/scan theorem
  over its AnTT domain (0 failures; the reductions and scans over 300 random lane-value vectors, the segmented ones at
  every width).
* **Audit:** all 19 claimed theorem groups read in their AnTT text: 17 confirmed and 2 overstated in wording only
  (the full-width and segmented closed forms were stated without the `b < 32` that the AnTT carries; the AnTT itself
  is correct). No vacuous hypotheses, no definition that bakes in its answer; all seven export contracts pin the
  result exactly with no `requires` clause. Listed: 6 defects, all of severity "note", and 5 README fixes. Every
  README number and sha256 matched a receipt.

## Changes after review

The verifier's six defects, its five README fixes and its two "overstated" audit entries, and what was done. The
frozen files (the theory, the crate, `runs/`, `mutants/` and the first receipts) were not changed; the pre-review
README is kept as `README_v1.md`.

1. **`b < 32` missing in plain wording** (defect 1; audit entries "shfl_idx_full, shfl_bfly_full, shfl_down_full,
   shfl_up_full, cuda_c_full" and "shfl_up_closed, shfl_down_closed, shfl_bfly_closed, shfl_idx_closed"; README
   fixes 1 and 5). README: the rows of `shfl_down_full`, `shfl_up_full`, `shfl_bfly_full` and the four segmented
   closed forms now carry `b < 32` (`b < w` for bfly), and every row now carries all the hypotheses of its AnTT
   statement (lane < 32, k ≤ 5, l < 32, both sides mod 2^32, ...). The closed forms are written as their two cases:
   the old wording "up j = lane - b iff b ≤ lane % w" was not literally true in ℕ, since lane 0, b = 1 has
   j = 0 = 0 - 1 although b > lane % w. The segmented idx form is marked as proved for b < 32 only. Lemmas:
   `shfl_up_full_mod`, `shfl_down_full_mod`, `shfl_bfly_full_mod`, `shfl_up_closed_mod`, `shfl_down_closed_mod`,
   `shfl_bfly_closed_mod` and `shfl_idx_closed_mod` (with `mod32_pow`) state the closed forms for every b through
   `shfl_j_bmod` and `shfl_pval_bmod`. The old plain wording itself was entered as mutants (m03, m05, m09 of the
   corollaries) and is rejected. The builder's report is a workflow output that this module cannot edit; its
   full-width and closed-form statements (including `shfl_bfly_full`'s) are superseded by these rows.
2. **Native nat extension not named in the trusted base** (defect 2; README fix 2). "Proved versus tested" now has
   a "Trusted base" item: both kernels accept answers from the native ℕ extension, 1,364 of 6,242 kernel items in
   `receipts/dual_kernel.txt` and 1,396 of 6,290 kernel items for the corollaries in `receipts/v2/extras_dual_kernel.txt`;
   the Rattle compiler, its core-library
   contracts and the backend, link and libc are trusted too. The `.so` is stated as tested, not proved.
3. **Inaccurate limit "undefined results are not given values"** (defect 3; README fix 3). Replaced, in "Limits"
   and in the model's description: `shfl` returns `v j` whatever the masks; `shfl_defined` is separate and used only
   by `shfl_full_warp_defined`; the programs take no mask inputs and are full-warp by construction.
4. **test_native.py writes its C harness beside itself** (defect 4; README fix 4, first half). The original is kept
   as `test_native_v1.py` (byte-identical, sha256 `b7b9d281…`). `test_native.py` (v2, sha256 `c6c3778b…`) writes the
   harness into the output file's folder (or a third argument) and defaults to `receipts/v2/native_test.json` (v1's
   default was the frozen `receipts/native_test.json`). Re-run: `receipts/v2/native_test.json`, 41,080,632 cases,
   0 mismatches, identical to the first receipt in every data field; harness in `receipts/v2/native/`; `native/`
   untouched. The edit itself is `extras/tools/patch_test_native_v2.py`.
5. **Native reference not fully independent in two places** (defect 5; README fix 4, second half). Documented in
   the native test section and in "Limits": the 264 cuda_c cases with width outside 1..32 test the documented
   convention (the same clamp as `gpu_mm_warp.rt`), not CUDA, and the v2 receipt counts them separately; the shfl
   reference and the model share SHFL_SPEC, which the verifier checked against the PTX pseudocode and 32
   hand-computed values. This sharing is a documented limit: no second, independent source of the PTX rule is used.
6. **Theorem 4 not proved for the literal `x_(l xor b)` program** (defect 6). Lemmas: `lit_xor_step` and
   `lit_xor_allreduce` define the brief's program; `xor_step_agree` (one stage, b < 32, from `shfl_bfly_full`),
   `lit_xor_allreduce_eq` (equal to `xor_allreduce` on every lane l < 32) and `lit_xor_allreduce_sum` (every lane
   l < 32 holds `(Σ_{k<32} v k) % 2^32`, for every v). Agreement is proved lane by lane on the 32 lanes rather than
   with `fun_ext`, because on naturals ≥ 32 the model's source is not `l xor b`.
7. **Plain claims without a theorem** (found while auditing the rows for point 1). The README said that bfly's
   source map is a permutation ("onto ... not stated as a separate theorem"), that out-of-range down lanes add their
   own value, and that a bfly source with b ≥ w may lie in an earlier segment. Each is now a checked lemma:
   `shfl_bfly_onto`, `down_step_out_of_range`, `shfl_bfly_wide_examples`.

All 30 wrong variants of the corollaries are rejected, at least two for each new theorem (`down_step_out_of_range` 2, `lit_xor_allreduce_eq` 3, `lit_xor_allreduce_sum` 2, `mod32_pow` 2, `shfl_bfly_closed_mod` 2, `shfl_bfly_full_mod` 2, `shfl_bfly_onto` 2, `shfl_bfly_wide_examples` 2, `shfl_down_closed_mod` 2, `shfl_down_full_mod` 2, `shfl_idx_closed_mod` 2, `shfl_up_closed_mod` 2, `shfl_up_full_mod` 2, `xor_step_agree` 3); see `receipts/v2/extras_mutants.json`.

## Folder layout

`GpuWarp.antt` (theory), `SpecLib.antt`, `crate.json`, `gpu_mm_warp.rt`, `Lib.antt` (contract answers),
`Invariants.antt` (popc loop), `mutants.py` + `mutants/mNN/` (one copy per variant), `test_native.py` (v2) and
`test_native_v1.py` (the original), `native/` (the C harness that v1 generated), `receipts/` (first receipts) and
`receipts/v2/` (receipts made after review, with the v2 harness in `receipts/v2/native/`), `runs/final/` (the final
build; `runs/r01`..`r05` are earlier development builds), `verify/` (the independent verifier's evidence),
`extras/corollaries/` (the corollaries project, with the receipt cache `cache-fresh-1798348799940772537` named in
`receipts/v2/extras_check.txt`; the empty `cache-fresh-1798345206043473537` was left by the stopped first run;
`dev/` holds the development check, its cache and the logs of the gated runs),
`extras/corollaries-mutants/` (its wrong variants, the shared mutant cache and `run.log`), `extras/tools/` (the
scripts named above, and `README.v2.template.md` with `fill_readme_v2.py`, which wrote this README from the
receipts), `README_v1.md` (the README before review). `scratch/`, `goals.sh`, `README.template.md`, the `antt*/`
project folders and `__pycache__/` (a byte-compiled copy of `test_native.py` left by a syntax check of the v2 edit)
are working files, not receipts.

## Reproduce

```sh
W=/mnt/geth-vol1/cc-gpu-machine-model-20261227; M=$W/m2-warp
ANTT=/mnt/geth-vol1/dot-rattle-core-prep.ZVlEyG/source/rattle/build/cargo/release/antt
CORE=/mnt/geth-vol1/gram-upgrade.4WrPYF/corebuild/release/antt-core
$W/tools/antt_check.sh $M/antt $M/GpuWarp.antt                      # theory, standalone
$W/tools/antt_check.sh --fresh --dual $M/antt_dual $M/GpuWarp.antt   # receipts/dual_kernel.txt
python3 $W/tools/build_crate.py $M $M/runs/<new>                     # full build (runs/final is the receipt)
python3 $M/mutants.py                                                # receipts/mutants.json
python3 -I $M/test_native.py                                         # v2: writes receipts/v2/native_test.json
# corollaries: the receipts in receipts/v2/ were made by ONE gate call that runs all the steps below in one slot:
#   $W/tools/gate.sh antt bash $M/extras/tools/run_extras_all_in_one_slot.sh
# (run_extras_receipts.sh does the check and the dual kernel as two gate calls; its first run was stopped while
#  still queued for a slot and made no receipt). Step by step, each in its own gate call:
C=$M/extras/corollaries/cache-fresh-$(date +%s%N); mkdir -p $C
(cd $M/extras/corollaries && ANTT_CACHE_DIR=$C $W/tools/gate.sh antt $ANTT check -j 1 src)   # receipts/v2/extras_check.txt
$W/tools/gate.sh antt $CORE --kernel both --allow-native-ext nat --hashes $C               # receipts/v2/extras_dual_kernel.txt
# mutants of the corollaries (make_extras_mutants.py refuses to overwrite an existing mNN)
python3 -I $M/extras/tools/make_extras_mutants.py
$W/tools/gate.sh antt bash $M/extras/tools/run_extras_mutants.sh $M/extras/corollaries-mutants
python3 -I $M/extras/tools/check_mutant_counterexamples.py > $M/receipts/v2/extras_mutant_counterexamples.json
python3 -I $M/extras/tools/collect_extras_mutants.py $M/receipts/v2/extras_mutants.json $M/receipts/v2/extras_mutant_counterexamples.json
```
