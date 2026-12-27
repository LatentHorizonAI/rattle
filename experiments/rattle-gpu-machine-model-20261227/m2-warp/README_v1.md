# M2: warp collectives (shfl.sync, vote, ballot, match) and warp reductions and scans

Module M2 of the cc-gpu-machine-model suite (crate `gpu_mm_warp`, theory `GpuWarp.antt`), written in
Rattle + AnTT on geth, 2026-12-27.

**What this is.** A specification-level machine model of the warp-collective part of the PTX/SIMT programming
model as implemented on Turing sm_75 (GTX 1650 / GTX 1660 SUPER): the exact `shfl.sync` source-lane rule of
`shared/SHFL_SPEC.md` (transcribed from the PTX ISA text), CUDA's width encoding, `vote`/`ballot`/`popc`/`match`,
and the warp reductions and scans that CUDA programs build from them. Theorems about the model are proved in AnTT;
a C-ABI oracle written in Rattle is proved against the model; deliberately wrong variants are rejected; the
compiled oracle is tested against independent references. **It is not NVIDIA's hardware design** (the RTL is
proprietary) and nothing here is a statement about silicon; checking the model against real GPUs is a separate step
of the suite (the `silicon` module).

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
* `shfl mode v lane b c = v (shfl_j mode lane b c)`: the value `d = a[j]` for lane values `v : ℕ → ℕ`.
  `shfl_defined active membermask mode lane b c` states PTX's definedness condition (executing lane in membermask,
  source lane active and in membermask). The reductions and scans run a full warp, where every shuffle is defined.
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
  `match_any v active l` = mask of active lanes `k` with `v k = v l`; `match_all v active l` = `active` if every
  active lane holds `v l`, else 0.

How finite facts are proved: by computation. A Bool checker over the finite range (e.g. all `k < 6`, `lane < 32`,
`b < 32`) is closed by `refl` (AnTT evaluates it, native bit operations included), and `of_all_below` /
`of_all_below3` turn it into the ∀-statement. Facts about all `v : ℕ → ℕ` are proved symbolically: a generic
soundness lemma (`step_sound`, `run_sound`) shows each step maps "lane l holds Σ_k C l k · v k (mod 2^32)" to the
same with the stepped coefficient table, and the final table is then computed.

## Theorems (all `pub` in GpuWarp.antt, no holes, no axioms)

| # | AnTT name | Statement in plain words |
|---|---|---|
| 1 | `shfl_src_lane_lt` | For every mode, lane < 32, b, c: the source `j < 32` (a real lane), and `pval = false` implies `j = lane`. |
| 1 | `shfl_j_bmod`, `shfl_pval_bmod` | Only `b % 32` is read. |
| 2 | `shfl_segment` | For every CUDA width `w = 2^k` (k ≤ 5) with CUDA's `c`, all four modes, lane < 32 and every b (b < w for bfly): `j / w = lane / w`, the source stays in the lane's segment. Per mode: `shfl_segment_up`, `shfl_segment_down`, `shfl_segment_bfly`, `shfl_segment_idx`. |
| 2 | `shfl_bfly_no_later_segment` | For bfly with any b (also b ≥ w), the source is never in a later segment: `j / w ≤ lane / w` (it may reach an earlier one, as the CUDA guide says). |
| 3 | `shfl_idx_full` | Full width (`c = cuda_c 3 32 = 31`): idx gives `j = b % 32` for every lane and every b, pval true (a broadcast). |
| 3 | `shfl_bfly_full` | Full width: bfly gives `j = lane xor b`, pval true (b < 32). |
| 3 | `shfl_down_full` | Full width: down gives `j = lane + b`, pval true, when `lane + b ≤ 31`; otherwise `j = lane`, pval false. |
| 3 | `shfl_up_full` | Full width (`c = 0`): up gives `j = lane - b`, pval true, when `b ≤ lane`; otherwise `j = lane`, pval false. |
| 3 | `shfl_up_closed`, `shfl_down_closed`, `shfl_bfly_closed`, `shfl_idx_closed` | The segmented closed forms for every `w = 2^k`: up `j = lane - b` iff `b ≤ lane % w`; down `j = lane + b` iff `lane % w + b < w`; bfly `j = lane xor b` for b < w; idx `j = (lane / w) * w + b % w`; with the pval values, else `j = lane`. |
| 3 | `shfl_bfly_involution`, `shfl_bfly_injective` | For every w and b < w, bfly's source map is an involution on lanes, hence injective; with the range fact of `shfl_src_lane_lt` it is a permutation of the 32 lanes (onto, since m = j(j(m)); that step is not stated as a separate theorem). |
| 3 | `cuda_c_full`, `shfl_pack_decode`, `shfl_full_warp_defined` | `c` at full width is 0 / 31; the packed oracle result decodes to `(j, pval)`; in a full warp every shuffle is defined. |
| 4 | `xor_allreduce_sum` | For every `v : ℕ → ℕ` (symbolic) and every lane l < 32, five xor stages 16, 8, 4, 2, 1 of `x_l := (x_l + shfl.bfly(x)_l) % 2^32` (the source is `l xor b` by `shfl_bfly_full`) leave `(Σ_{k<32} v k) % 2^32`. |
| 5 | `down_reduce_lane0` | Five down stages 16 .. 1 under the exact rule leave lane 0 holding `(Σ_{k<32} v k) % 2^32`. |
| 5 | `down_reduce_lanes`, `down_coef_shape` | What every other lane holds: lane l ends with `(Σ_k down_coef l k · v k) % 2^32` for an explicit computed weight table; its weights vanish below l and add up to 32 (out-of-range lanes double their own value). |
| 5 | `down_gated_suffix`, `down_gated_lane0` | With `if (pval) x += y` instead, every lane l ends with the suffix sum `(Σ_{l ≤ q < 32} v q) % 2^32`; lane 0 the warp sum. |
| 6 | `ks_scan_prefix` | Kogge-Stone with shfl.up (stages 1, 2, 4, 8, 16, adding only where pval is true): lane l ends with `(Σ_{k ≤ l} v k) % 2^32`, for all l < 32 and all v. |
| 7 | `ballot_bit`, `ballot_and`, `ballot_word` | Bit l of the ballot is `l < 32 ∧ active_l ∧ pred_l`; as words `ballot active pred = (active & pred) % 2^32`, `= active & pred` for a 32-bit active. |
| 7 | `vote_any_ballot`, `vote_all_ballot`, `vote_uni_ballot` | any iff ballot ≠ 0; all iff ballot = active (`active % 2^32`, the active lanes); uni iff ballot = 0 or ballot = active. |
| 7 | `popc_ballot`, `popc_le`, `popc_count` | `popc (ballot active pred)` = the number of active lanes with pred true; `popc x ≤ 32`; popc counts the set bits. |
| 8 | `match_any_bit`, `match_any_self`, `match_any_symm`, `match_any_trans` | match.any is the mask of active lanes k with `v k = v l`; it contains l when l is active; for active lanes k, l: k ∈ match(l) iff l ∈ match(k); matching is transitive. |
| 8 | `match_all_any`, `match_all_agree`, `match_all_differ` | match.all = active when match.any(l) is the whole active mask, else 0; it is active when all active values agree, and 0 when some active lane differs. |
| 9 | `seg_xor_allreduce_sum` | For every width `w = 2^k` (k ≤ 5) with CUDA's c: the width-w butterfly leaves every lane holding the sum of its own segment (mod 2^32). |
| 9 | `seg_down_reduce_leader` | Width-w down reduction: every segment leader (`lane % w = 0`) holds its segment's sum. |
| 9 | `seg_scan_prefix` | Width-w Kogge-Stone: every lane holds the inclusive prefix sum of its segment. |

Supporting lemmas (also proved): `max_lane_lt`, `raw_j_lt`, the reflection lemmas `of_all_below2/3`, the linear
combination calculus `lin_add`, `lin_ext`, `lin_ind`, `lin_unit`, `lin_one`, `step_sound`, `run_sound`,
`fsum_prefix`, `fsum_ext`, `fsum_all`, the mask calculus `test_bit_mask`, `mask_zero_iff`, `mask_eq_iff`, `mask_self`,
and the oracle-side lemmas `pack_true`, `pack_false`, `pack_parts`, `raw_j_word`, `raw_p_word`, `vote_any_word`,
`vote_all_word`, `vote_uni_word`, `cuda_c_word`, `or32`, `popc_upto_step`.

## The oracle (gpu_mm_warp.rt): what it exports

Each export is `#[total]`, `extern "C"`, scalar `u32` in and out, and its `ensures` gives the result in terms of
the theory, so the code is proved against the model (contract answers in `Lib.antt`, the popc loop invariant in
`Invariants.antt`):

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
| `runs/final/gpu_mm_warp_proved.so` | The proved oracle library | `a9d5f0c14006b30e1283da7557620a4cb0524abbb7b3c53d23de842d6b26dbbb` |
| `receipts/dual_kernel.txt` | `antt_check.sh --fresh --dual`: GpuWarp.antt checked standalone in a brand-new cache (191 declarations admitted, 0 rejected, 0 holes), then antt-core with both kernels: `ANTT_CORE_DUAL_RC=0` | `a8ba6489920a053f7c05ca1f4be0d8039d09a6c3c3c5607f4d2f1485f5c73267` |
| `receipts/mutants.json` | 13 wrong variants, 13 REJECTED (each with its edit, command, exit code, first error line), plus 1 positive control ACCEPTED | `665d6baf4addff2d92caa9881a0aa551524a90193bbe96035156b48871ec6c06` |
| `receipts/native_test.json` | 41,080,632 cases, 0 mismatches: shfl_src exhaustive over 4 × 32 × 32 × 8192 = 33,554,432 cases + 2,000,000 random high-bit cases + 20,000 ctypes spot checks; votes/ballot 1,126,400 pairs each; popc 1,000,080 words; cuda_c 520 cases | `e3ea4a659606a949202b99c2774468dbad493d348c7710de162713e665bd136e` |

Inputs: `GpuWarp.antt` `cc96caff2ee02cd7ebe17f4cc0e2deb5bf835834045a3e19c77642afe5886581`, `gpu_mm_warp.rt` `67f1576542979bb3998ebe500f913835bab49136f7dd9e1a5be4cb42e5c64128`, `Lib.antt` `1e29a7517a52fd11b0880e7920452bebe2002cb50b537bcd773887448b20a1ca`,
`Invariants.antt` `fa4c1b53913ae37f11a75b4f0c04c8bbe5d3c7984fca6ba3e98d748c08ea8629`, `SpecLib.antt` `06a8944542239e40603a3befe708b37176ccc18665eea740bdf8e943274bb9b3`, `crate.json` `173fc4c8847e5f884b8d8926d2a2f931b5fc6b4551178faa29e6a8311f491489`,
`mutants.py` `93cb1cf51d9f9e6bc42cc9f895c00f2d820ac076eb137ada7f0a07ad7cd7b7d4`, `test_native.py` `b7b9d281cfba544054e42546318f6698e5cd418f096449c522e95bf45ad01446`.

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

### Native test (receipts/native_test.json)

`python3 -I test_native.py` loads `runs/final/gpu_mm_warp_proved.so` with ctypes (and, for the 33.5 M shfl cases,
from a C harness compiled with `cc`) and compares every export with a reference written independently from the
PTX ISA text and SHFL_SPEC.md: the shfl reference uses C's signed `int` for `up` (`pval = (j >= maxLane)`) and C's
`~` for the complement, the vote references loop over the 32 lanes, popc is `bin(x).count("1")`, cuda_c is CUDA's
`((32 - w) << 8) | 0x1f` formula. A deliberately wrong reference (down with `<`) differs from the library in
162,176 of the exhaustive cases, so the harness detects a one-character rule change.

## Proved versus tested

* **Proved (AnTT, checked twice: the antt checker and antt-core with both kernels):** every theorem above, about
  the model. **Proved (Rattle theorem/typing/verdict):** each export's body meets its `ensures` over the model, for
  all u32 inputs, and is total; the verdict lists the seven proved exports.
* **Tested, not proved:** that the compiled `.so` agrees with the independent references (exhaustive for
  `shfl_src` over its meaningful domain; randomized + edge cases for the rest). The Rattle verdict says itself that
  no theorem covers the executable and that it trusts the backend, the link, libc and the rest of the image.
* **Neither:** agreement with NVIDIA silicon (separate `silicon` check), the compiler, the CUDA driver, ptxas.
* The verdict is printed as conditional ("the program's MIR keeps `main`'s contract if these axioms hold") and the
  build writes `runs/final/gpu_mm_warp_proved.so.axioms` (`axioms_file_present: true` in the build receipt). Its
  text is the verdict's own statement: the seven exported contracts above and the trust in the backend, the link and
  libc, the same form as the suite's passing smoke crate. The crate declares no axioms and GpuWarp.antt uses none
  (`forbidden_token_scan: []`).

## Limits (what the model leaves out)

* A specification-level model of the PTX ISA text (SHFL_SPEC transcribed), not NVIDIA's hardware design, SASS
  semantics or microarchitecture; no timing, latency, issue, scoreboards, register banks or power.
* Reductions and scans are proved for a full warp (all 32 lanes active and in membermask). Partial membermasks,
  inactive or exited lanes, divergence, reconvergence and independent thread scheduling are outside M2 (only the
  definedness predicate `shfl_defined` is stated; undefined results are not given values). The `.sync`
  rendezvous/agreement semantics (all members executing the same instruction with the same mask and qualifiers) are
  not re-proved here: Dot's warp-collective-agreement proves per-member instance/qualifier/mask agreement and a
  full-width BFLY opposite-half guard (`rattle/experiments/masked-softmax-fp32/warp-collective-agreement`, ref
  ee9c4f621ed43a970489bfb2df0470f793d1e99b), on top of the fixed-cohort SIMT generation trace (ref
  c4167f29ca01610fe790ba0fc554e400915f8ce5). M2 covers the general source decoding, the width segments,
  vote/ballot/match and the reduction/scan theorems.
* Data: lane values are ℕ and each program step takes `% 2^32` (b32 registers). 64-bit shuffles (two b32 shuffles),
  floating-point reductions (non-associative), `redux.sync` (sm_80+, not on sm_75) and `match` on b64 as a
  distinct type are not modeled (match here compares naturals).
* Export conventions outside PTX's domain are choices, documented above: mode % 4, lane % 32, and cuda_c's clamp for
  width > 32 (CUDA requires a power of two ≤ 32). b and c follow SHFL_SPEC's masking.
* The earlier fixed-program PTX model (`experiments/gpu-execution-proof`: a 5-stage shfl.down over ℕ with a
  simplified keep-own-value rule, lane 0 only) is generalized here: the exact SHFL_SPEC rule, all lanes, mod 2^32,
  both the literal CUDA idiom and the pval-gated reading, every width.

## Folder layout

`GpuWarp.antt` (theory), `SpecLib.antt`, `crate.json`, `gpu_mm_warp.rt`, `Lib.antt` (contract answers),
`Invariants.antt` (popc loop), `mutants.py` + `mutants/mNN/` (one copy per variant), `test_native.py` +
`native/` (the generated C harness), `receipts/`, `runs/final/` (the final build; `runs/r01`..`r05` are earlier
development builds). `scratch/`, `goals.sh`, `README.template.md` and the `antt*/` project folders are working
files, not receipts.

## Reproduce

```sh
W=/mnt/geth-vol1/cc-gpu-machine-model-20261227; M=$W/m2-warp
$W/tools/antt_check.sh $M/antt $M/GpuWarp.antt                      # theory, standalone
$W/tools/antt_check.sh --fresh --dual $M/antt_dual $M/GpuWarp.antt   # receipts/dual_kernel.txt
python3 $W/tools/build_crate.py $M $M/runs/<new>                     # full build (runs/final is the receipt)
python3 $M/mutants.py                                                # receipts/mutants.json
python3 -I $M/test_native.py                                         # receipts/native_test.json
```
