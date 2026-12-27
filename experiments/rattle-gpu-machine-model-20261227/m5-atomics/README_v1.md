# M5: PTX atomic read-modify-write operations on one 32-bit word (`gpu_mm_atomics`)

Module M5 of the cc-gpu-machine-model suite (Turing sm_75, GTX 1650 / GTX 1660 SUPER), agent
`cc-opus55-gpu-mm-m5`, 2026-12-27. Folder: `/mnt/geth-vol1/cc-gpu-machine-model-20261227/m5-atomics/`.

**What this is.** An AnTT model of the PTX ISA instructions `atom.{add,min,max,exch,cas,inc,dec,and,or,xor}.u32`
acting on one 32-bit memory word. It comes with theorems about what any total order of such atomics produces,
and with an executable oracle: a C-ABI shared library compiled from Rattle, each of whose exports is proved
equal to the model function.

**What it is not.** It is not NVIDIA's hardware design (the RTL is proprietary) and it says nothing proved about
silicon: nothing in this folder ran on a GPU. It is a specification-level model of the programming model, written
from the PTX ISA text. Checking it against a real sm_75 GPU is a separate, later step of the suite.

## Status (each line points at its receipt)

| What | Result | Receipt |
|---|---|---|
| Theory `GpuAtomics.antt`, standalone, fresh cache | 119 declarations admitted, 0 rejected, 0 holes, `ANTT_CHECK_RC=0` | `receipts/dual_kernel.txt` |
| Independent checker `antt-core --kernel both` on that fresh cache | kernels `new` and `proved` both pass, 6197 items, `ANTT_CORE_DUAL_RC=0` | `receipts/dual_kernel.txt` |
| Final crate build, all stages (`verdict -O3 --no-fallback`) | `status: passed`; bodies, object, imports, shared-image, theorem, typing, verdict all exit 0; `forbidden_token_scan: []`; `unproved_option_used: false` | `runs/final/build_receipt.json` |
| Exported symbols of the proved library | 10 `gpu_mm_atomics_*` symbols | `receipts/exports_nm.txt` |
| Mutants (wrong definitions, dropped hypotheses, off-by-one bounds, wrong bodies, wrong contract) | 17 of 17 rejected | `receipts/mutants.json` |
| Native test of `runs/final/gpu_mm_atomics_proved.so` against an independent Python reference | 11,043,198 cases, 0 mismatches | `receipts/native_test.json` |
| Sensitivity of that native test (stand-in C libraries with one subtle bug each) | the correct stand-in passes; each buggy one is flagged on exactly its export | `receipts/native_test_sensitivity.json` |

## The model (`GpuAtomics.antt`)

A word is a native natural number below 2^32 = 4294967296. `AtomOp` has one constructor per instruction:
`aadd b`, `amin b`, `amax b`, `aexch b`, `acas b c`, `ainc b`, `adec b`, `aand b`, `aor b`, `axor b`.
Every atomic returns the old value (PTX `d = old`). It stores the new value given below, which is written from the PTX ISA
description of `atom` (`inc(r,s) = (r >= s) ? 0 : r+1`, `dec(r,s) = (r==0 || r > s) ? s : r-1`, `cas(r,s,t) = (r == s) ? t : r`):

| op | AnTT function | new value |
|---|---|---|
| add | `add_new old b` | `(old + b) % 4294967296` (the only one that can overflow; it wraps) |
| min / max | `min_new`, `max_new` | `min old b`, `max old b` (unsigned) |
| exch | `exch_new old b` | `b` |
| cas | `cas_new old b c` | `cond (eqb old b) c old` |
| inc | `inc_new old b` | `cond (leb b old) 0 (old + 1)` |
| dec | `dec_new old b` | `cond (eqb old 0 \|\| ltb b old) b (old - 1)` |
| and / or / xor | `and_new`, `or_new`, `xor_new` | `bit_and`, `bit_or`, `bit_xor` of `Prim.Native.Nat` |

`atom_new op old` dispatches on the constructor, and `atom op old = (old, atom_new op old)` is the RMW as a function
from the old value to (returned value, new value). **Atomicity**: all atomics on the word are totally ordered.
`exec m ops` is the final value after the list `ops` runs in that order (a left fold), and `rets m ops` is the list of
values the atomics returned. A kernel `prog : ℕ → AtomOp` gives each thread id its atomic, and a **schedule**
`s : List ℕ` is the order of the threads on the word. Then `final prog init s = exec init (map prog s)` and
`returned prog init s = rets init (map prog s)`.

As a contrast, there is a small non-atomic machine `NState` with two threads, each running
`ld.u32 r,[a]; add.u32 r,r,1; st.u32 [a],r` (`nstep`, `nrun`, `nonatomic_final`). A second one, `cstep`, is a check-then-set lock.

## Theorems (all `pub` in `GpuAtomics.antt`; line numbers refer to that file)

All are proved without holes or added axioms. The checker's verdict on them is `receipts/dual_kernel.txt`.

**The seven required theorems**

1. **add is order independent.**
   - `add_order_independent` (l.270): for a 32-bit `init` and any list `vs` of increments, `exec init (map aadd vs) ≡ (init + sum vs) % 2^32`. Any `ws` with `Perm vs ws` (std.List `Perm`) gives the same final value.
   - `add_final_closed` (l.277) gives the same closed form for a thread schedule.
   - `add_schedule_order_independent` (l.282) needs no hypothesis on `init`: every permutation of a schedule of `atom.add` gives the same final value.
2. **Tickets.**
   - `ticket_value` (l.299): n threads each run `atom.add 1`, in any schedule `s` of length n. The k-th one executed returns `(init + k) % 2^32`.
   - `tickets_unique` (l.309): if n ≤ 2^32, then for j < k < n the j-th and k-th returned values differ. An atomic counter hands out unique tickets.
   - `tickets_wrap_beyond_2_32` (l.486): with more than 2^32 threads, tickets 0 and 2^32 coincide, so the bound cannot be dropped.
3. **max, min, and, or, xor are order independent.**
   - `max_order_independent`, `min_order_independent`, `and_order_independent`, `or_order_independent`, `xor_order_independent` (l.195-215): every permutation of the schedule gives the same final value.
   - Each one is an instance of `commuting_order_independent` (l.169): if every pair of the kernel's atomics commutes on the word (`Commute`), the final value does not change under `Perm` of the schedule. The proof turns the left fold into a right fold (`final_is_fold`, l.161) and then uses `std.List.Perm.foldr-eq`.
   - Laws (l.221-237): `max_laws` and `min_laws` give commutativity, associativity and idempotence. So do `and_laws` and `or_laws`. `xor_laws` gives commutativity, associativity and `a ^ b ^ b = a`.
   - At the atomic level (l.242-248): `max_atom_idempotent` and `min_atom_idempotent` (repeating the same atomic changes nothing), and `xor_atom_twice_cancels`.
   - `max_final_closed` (l.252): the final value is the max of `init` and all operands.
   - `mixed_and_or_order_dependent` (l.505): order independence holds within a class only; mixing and with or depends on the order.
4. **exch is order dependent.**
   - `exch_last_wins` (l.374): the final value is the value exchanged by the last thread in the schedule.
   - `exch_order_dependent` (l.380) is the concrete witness: `Perm [0,1] [1,0]`, yet from 0 the two orders of `exch 1` and `exch 2` end at 2 and at 1.
   - `exch_not_order_independent` (l.386): the order-independence statement is false for exch.
5. **CAS has a single winner.**
   - `cas_single_winner` (l.356): take any non-empty schedule `t ∷ s` of threads, each running `atom.cas(compare 0, new 1)` once on a word holding 0. The returned values are exactly `0 ∷ replicate (length s) 1`. So exactly one 0 is returned (by the first-scheduled thread) and `length s` ones, and the word ends at 1.
   - The general forms are `cas_first_wins` (l.330) and `cas_exactly_one_winner` (l.492), for any compare value c and any new value n ≠ c.
6. **Lost update.**
   - `lost_update` (l.425): for every `init`, the non-atomic interleaving `ld0 ld1 add0 add1 st0 st1` ends at `(init+1) % 2^32`, the serial order ends at `(init+2) % 2^32`, and the two differ. `lost_update_small` (l.433) states the same without the modulus when `init + 2 < 2^32`, next to the two orders of the atomic version.
   - `atomic_adds_never_lose` (l.440): with `atom.add` instead, every schedule of the increments ends at `init` plus the number of threads.
   - `lost_update_census` (l.650): for every 32-bit `init`, every interleaving ends at `(init + offset l) % 2^32` (`nonatomic_is_offset`, l.640). This is proved through the simulation `sim_step` and `sim_run` (l.621, l.629) between the real machine and an offset machine. Of the 20 complete interleavings (all schedules of length 6 with three steps per thread), exactly 2, the two serial ones, keep both updates; the other 18 lose one.
   - `interleavings_census` (l.560) is the same count at `init = 0`, by evaluation.
   - `nonatomic_cas_two_winners` (l.682): a non-atomic check-then-set lets both threads win, while `atom.cas` has one winner in either order.
7. **inc wraps.**
   - `inc_wraps` (l.457): `exec (j % (b+1)) (replicate k (ainc b)) ≡ (j + k) % (b+1)`. Repeated `atom.inc` with bound b counts modulo b+1.
   - `inc_cycle` (l.464): from 0, the k-th `atom.inc` returns `k % (b+1)`, so the values cycle through 0, 1, ..., b, 0, 1, ...
   - `inc_period` (l.474): b+1 increments return any m ≤ b to itself.
   - For dec: `dec_wraps` (l.534) gives `(j + k*b) % (b+1)`, that is, counting down; `dec_period` (l.541); `dec_inc_inverse` (l.482).
   - With b = 2^32-1, inc and dec are the wrapping increment and decrement (l.510, l.513).

**Supporting structure**

- `atom_returns_old` (l.106): every atomic returns the old value.
- `rets_at` (l.110): the k-th executed atomic returns the value left by the first k (`exec m (take k ops)`).
- `word_closed` (l.130), `final_word` (l.142), `returned_words` (l.572): with 32-bit operands, the word and every returned value stay below 2^32.
- `exec_append` (l.567).
- `add_returns_prefix_sum` (l.581): `atom.add` returns the exclusive prefix sum of the increments in the serialization order. This is why atomic offsets allocate disjoint slots.

## The oracle (`atomics.rt` → `runs/final/gpu_mm_atomics_proved.so`)

Ten C-ABI exports, each `#[total]` (no panic, no overflow, terminates) with `u32` arguments and a `u32` result. Each returns the
**new** value of the word. The instruction's returned value is the input `old` itself, so it is not exported.
Each export has two ensures clauses. `exact` gives the result as the per-operation function of the theory, and `model`
gives it as `atom_new` of the matching constructor. The verdict reprints every export with its contract (`runs/final/verdict.stderr`).

| export | body | ensures exact | ensures model |
|---|---|---|---|
| `gpu_mm_atomics_add(old, v)` | `((old as u64 + v as u64) % 2^32) as u32` | `result ≡ add_new old v` | `result ≡ atom_new (aadd v) old` |
| `gpu_mm_atomics_min(old, v)` | `if v < old { v } else { old }` | `result ≡ min_new old v` | `atom_new (amin v) old` |
| `gpu_mm_atomics_max(old, v)` | `if old < v { v } else { old }` | `result ≡ max_new old v` | `atom_new (amax v) old` |
| `gpu_mm_atomics_exch(old, v)` | `v` | `result ≡ exch_new old v` | `atom_new (aexch v) old` |
| `gpu_mm_atomics_cas(old, cmp, val)` | `if old == cmp { val } else { old }` | `result ≡ cas_new old cmp val` | `atom_new (acas cmp val) old` |
| `gpu_mm_atomics_inc(old, b)` | `if old >= b { 0 } else { old + 1 }` | `result ≡ inc_new old b` | `atom_new (ainc b) old` |
| `gpu_mm_atomics_dec(old, b)` | `if old == 0 { b } else if old > b { b } else { old - 1 }` | `result ≡ dec_new old b` | `atom_new (adec b) old` |
| `gpu_mm_atomics_and(old, v)` | `old & v` | `result ≡ and_new old v` | `atom_new (aand v) old` |
| `gpu_mm_atomics_or(old, v)` | `old \| v` | `result ≡ or_new old v` | `atom_new (aor v) old` |
| `gpu_mm_atomics_xor(old, v)` | `old ^ v` | `result ≡ xor_new old v` | `atom_new (axor v) old` |

All 20 clauses are closed by the crate's default tactic (`Lib.antt`, `native.List.lengths`); no clause needed a hand proof.
`atomics.rt` ends with `#[total] pub fn main() {}`, which the cdylib verdict driver requires. `wrapping_add` is not in scope in this
core build, so the add is done in u64 and narrowed.

## Receipts and hashes (sha256)

| file | sha256 |
|---|---|
| `GpuAtomics.antt` | `53a5fd1f0eceb96752cf2559f7db1b16b6291893b2e80b7cdbbe2809b1757abe` |
| `atomics.rt` | `d6b5cb4cd0e02715c9261272a8c1a8860edb0062404bac52fb7cb7283f1f28eb` |
| `Lib.antt` (proofs) | `1bf218a6362d36c4f46c6d7a69db9fd6a07f463f7ce9509c79ed5b8aed5491ab` |
| `SpecLib.antt` | `9c48558fb0e1bcadb7b2d12e615bf3e18d03b6c075752879942aa53c33a49885` |
| `crate.json` | `f8b26e281acf2dabef2162e97844ce6411022186aabd2f4e511ee08336efbe29` |
| `runs/final/gpu_mm_atomics_proved.so` | `172482844b80a3a58a0ec94f42cb84314f9467714fca2cdedd98e141dbdcbff5` |
| `runs/final/build_receipt.json` | `8fde24f91288633f82a46ac637e5f11006a7244a7845abf01acb34bfeaec1b3e` |
| `runs/final/verdict.stderr` | `24d5757d0be548a72dce503e07f453d62398c7d0d3a16169316939765dc36a95` |
| `runs/final/gpu_mm_atomics_proved.so.axioms` | `3a660b63f35bce0e2aa9bcda1cdc24ddb9f8edb4fd74658abcaabcd77f5bf357` |
| `receipts/dual_kernel.txt` | `1b1ee36df4042ef4fff4f63aed0fb7f7920af1340a9ed9cba51179032a79c757` |
| `receipts/mutants.json` | `08c75bd238d6a807e31509152531e61096b65b1420e9c27d23361f94ea64f60f` |
| `receipts/native_test.json` | `982bfbd58195b4a528b2957aa679a518dab84d8f4c81dc4a8f556ec5105418b4` |
| `receipts/native_test_sensitivity.json` | `e8cf174b9b1d8ad01d6155d1005d41a368f0aa144f5057f0a6e4535d56436813` |
| `receipts/exports_nm.txt` | `f0f6f1836c6c33988ee528239afce04b1497e44dde01d0a56a178cf176ba9655` |
| `test_native.py` | `5555192796fd9162a9d9f735aaf8ab7083a6273b107a9598b8c2477a0a7891e8` |
| `mutants.py` | `2e6546726cec8b2d1bae4986d61d297e5c02f5333c77221a3e061c5a8da3f420` |
| `native_sensitivity.py` | `7d0cabccea02f2ab874706b192f09ebf82d63c1999395883a0839e18b7ee74f9` |

`receipts/SHA256SUMS` repeats these hashes and adds the README's. The build receipt also records the compiler
(`e3139e4e...`), profile, logic hashes and core inputs. The `.axioms` file and `verdict.stderr` begin with the driver's standard
sentence "this verdict is conditional: the program's MIR keeps `main`'s contract if these axioms hold". No axiom name follows it:
the rest is the list of proved exports, the same shape as the suite's passing smoke crate.

## Proved versus tested

- **Proved, theory** (AnTT, 119 declarations; `receipts/dual_kernel.txt`): every theorem listed above, about the model.
- **Proved, oracle against model** (Rattle theorem stage and verdict; `runs/final/build_receipt.json`): for every `u32` input, each export returns
  exactly the model's new value, and it cannot panic or overflow. The theorem covers the Rattle program and its proof terms as
  checked by this compiler build. The verdict states what it does not cover: "No theorem covers the executable. It also trusts the
  backend, the link, libc and all other code in the image."
- **Tested, library against an independent reference** (`receipts/native_test.json`, `python3 -I test_native.py`). The reference is written from
  the PTX ISA text, not translated from `atomics.rt` or the theory.
  - Per export: every `(old, b)` pair in `[0,256)^2` (65,536); all pairs of 103 edge values (10,609); and 10^6 random 32-bit cases.
    For inc and dec, half of the random cases put b near old.
  - For cas: every triple in `[0,64)^3` (262,144); 20,188 edge triples; and 10^6 random triples, half of them with `cmp = old`.
  - In total 10,967,637 instruction cases, 0 mismatches.
  - Schedule-level checks through the exports: tickets, add/max/min/and/or/xor permutation invariance, exch last-wins and the witness,
    the CAS single winner, inc/dec cycles and periods, and inc/dec at b = 2^32-1.
  - An independent Python enumeration of the 20 non-atomic interleavings (20/2/18 for 26 initial values).
  - Schedule-level total: 75,561 cases, 0 mismatches.
- **Tested, the test itself** (`receipts/native_test_sensitivity.json`): stand-in C libraries with one subtle bug each are all flagged on the right export.
  The bugs are a saturating add, a signed max, a 16-bit CAS compare, inc with `>` and dec with `>=`.

## Mutants (`python3 -I mutants.py`, `receipts/mutants.json`)

Each mutant is a copy in `mutants/mNN/` with one exact edit (two or three edits for a dropped hypothesis). Theory mutants are checked by
`tools/antt_check.sh --fresh mutants/mNN/antt mutants/mNN/GpuAtomics.antt`. Crate mutants are checked by
`tools/build_crate.py mutants/mNN mutants/mNN/run --upto theorem`. All 17 exit with code 1 (rejected). The receipt records for each one
the edit, the command, the exit code, the first error line, every declaration or contract goal that was refused, and the first counterexample shown.

| id | kind | wrong variant | refused (examples) |
|---|---|---|---|
| m01 | theory | `add_new` without the 2^32 wrap | `add_list_closed`, `exec_add_ones`, `word_closed`, ... |
| m02 | theory | inc tests `old > b` (off by one) | `inc_lemma` (counterexample r=0, b=0), `word_closed`, `dec_inc_inverse` |
| m03 | theory | dec tests `old >= b` (off by one) | `dec_lemma`, `dec_inc_inverse` |
| m04 | theory | cas branches swapped | `cas_first_wins`, `nonatomic_cas_two_winners` |
| m05 | theory | `tickets_unique` without `n ≤ 2^32` (dropped hypothesis) | `tickets_unique` (omega counterexample) |
| m06 | theory | `tickets_unique` with `n ≤ 2^32 + 1` (off-by-one bound) | `tickets_unique` |
| m07 | theory | xor modelled as or | `xor_laws`, `xor_commute`, `xor_atom_twice_cancels`, `word_closed` |
| m08 | theory | exch modelled as max | `exch_order_dependent`, `exch_not_order_independent`, `exch_last_wins`, `word_closed` |
| m09 | theory | non-atomic st increments memory itself | `lost_update`, `lost_update_census`, `interleavings_census` |
| m10 | theory | `add_list_closed` without `init < 2^32` (dropped hypothesis) | `add_list_closed` |
| m11 | crate | max body returns the minimum | `returns-clause-exact`, `returns-clause-model` |
| m12 | crate | inc body uses `old > b` | the two clauses and `overflow_add-result` (counterexample old = 4294967295) |
| m13 | crate | dec body uses `old >= b` | the two clauses |
| m14 | crate | add body adds one too many | the two clauses |
| m15 | crate | cas body compares `!=` | the two clauses |
| m16 | crate | xor body computes or | the two clauses |
| m17 | crate | add's model clause names `amax` instead of `aadd` | `returns-clause-model` |

The mutants were run once. The fields `first_error`, `refused_declarations`, `failing_goals` and `first_counterexample` were then
re-extracted from the saved logs with `python3 -I mutants.py --from-logs`, because the first extractor did not know the `NoProofFound` error kind.
That step did not re-run any check, and the exit codes are those of the original run.

## Prior art and overlap

- The OpenRattle Lean PTX model (`ptx-model/PTXModel/Barrier.lean`, branch `experiments/native-windows/open-rattle`) has an executable scoped
  `atom.add.u32`: it returns the old value and stores `old + inc` in a wrapping `UInt32`, with threads run in one fixed order. Its race
  checker treats any two atomics on the same cell as race-free, and it is checked by tests. M5 uses the same add semantics and proves why the
  fixed order is harmless for add: the order-independence, ticket and prefix-sum theorems. It also covers the nine other operations, and shows
  where order does matter (exch, mixed classes, non-atomic RMW).
- `experiments/gpu-execution-proof` (a sum4 kernel, epoch-tagged shared memory, shfl.down, a 1D grid bijection) and Dot's
  `warp-collective-agreement` / `simt-generation-trace` contain no atomics. M5 does not overlap with them.
- The sm_75 SASS semantics (`SassFullIsaV2.antt`) and scoreboard model (`Sm75PipelineHazards.antt`) are at the SASS level. M5 stays at the PTX
  level and does not claim how ptxas lowers `atom` (for example to `ATOM`, `ATOMS` or `RED`).

## Limits (what the model leaves out)

- **One word, one total order.** Atomicity is assumed as the PTX guarantee: the atomics to one location are totally ordered. It is not derived
  from any hardware description. There are no other locations, no memory consistency model (scopes `.cta/.gpu/.sys`, `.relaxed/.acquire/.release`,
  fences; that is module M6), no address spaces, and no mixing with plain loads and stores except the two small non-atomic contrast machines.
- **Operations covered**: `.u32` forms only. Not modelled: `.s32` min/max, `.u64`/`.b64`, `.f32`/`.f16`/`.bf16` add, vector atomics,
  `red` (atom without a result), and `.noftz`/rounding variants.
- **Inputs outside 32 bits.** The AnTT functions are defined on all of ℕ. They agree with PTX on 32-bit inputs, which `word_closed`
  keeps closed, and theorems that need it carry `init < 2^32` as a hypothesis. The oracle takes `u32`, so it is only ever called on words.
- **Progress, fairness, contention and performance** are not modelled. A schedule is any order, with no claim about which orders hardware
  actually produces or how often. Warp-aggregated atomics (several lanes combined into one update) are not modelled as such. The
  order-independence theorems say that for add, max, min, and, or and xor the final value is the same whatever order hardware picks.
- **The non-atomic census** covers one program (ld/add/st), two threads and complete interleavings of length 6.
- **Executable trust.** The proof is about the Rattle program as checked by this compiler build. The `.so` additionally trusts the backend, the linker and libc (see the
  verdict), and it is only tested, not proved, against the Python reference.
- **No silicon.** Nothing here was run on a GPU. Agreement with real sm_75 behaviour is for the suite's later silicon step.

## Files

- `GpuAtomics.antt`: the theory (the crate's `--spec` module, and checked standalone).
- `SpecLib.antt` (`pub mod GpuAtomics`), `Lib.antt` (proof module, default tactic), `crate.json`, `atomics.rt`: the crate.
- `runs/final/`: final build (proved library, receipt, verdict). `runs/r01`-`r03` are earlier iterations; `r01` is the `wrapping_add` scope error.
- `receipts/`: dual kernel, mutants, native test, sensitivity, export table, SHA256SUMS.
- `mutants/m01`-`m17`: mutant copies and their logs. `mutants.py`, `test_native.py`, `native_sensitivity.py`: the scripts.
- `work/`: scratch theory iterations `t1`-`t11`, a sanity project that showed a false lemma is refused, and a probe crate. Nothing in it is a deliverable.

## Reproduce

```sh
W=/mnt/geth-vol1/cc-gpu-machine-model-20261227; M=$W/m5-atomics
$W/tools/antt_check.sh --fresh --dual $M/antt $M/GpuAtomics.antt          # ends ANTT_CORE_DUAL_RC=0
python3 $W/tools/build_crate.py $M $M/runs/NEW                            # new output dir each time
python3 -I $M/test_native.py --so $M/runs/final/gpu_mm_atomics_proved.so  # writes receipts/native_test.json
python3 -I $M/mutants.py                                                  # writes receipts/mutants.json (about 9 MB of cache per theory mutant)
```
