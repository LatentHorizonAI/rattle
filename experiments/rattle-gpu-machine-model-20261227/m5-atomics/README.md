# M5: PTX atomic read-modify-write operations on one 32-bit word (`gpu_mm_atomics`)

Module M5 of the cc-gpu-machine-model suite (Turing sm_75, GTX 1650 / GTX 1660 SUPER), agent
`cc-opus55-gpu-mm-m5`, 2026-12-27. Folder: `/mnt/geth-vol1/cc-gpu-machine-model-20261227/m5-atomics/`.
An independent verifier (`cc-opus55-gpu-mm-v5`) checked the module the same night, and `cc-opus55-gpu-mm-f5` then
addressed its findings: see "Independent verification (2026-12-27)" and "Changes after review". The theory, the crate,
`runs/`, `mutants/` and the first-round files in `receipts/` are unchanged since the build. The README as it was before the
review is kept byte for byte as `README_v1.md`.

**What this is.** An AnTT model of ten PTX ISA `atom` instructions acting on one 32-bit memory word: the integer operations
`atom.{add,inc,dec,min,max}.u32` and the bit-size operations `atom.{and,or,xor,exch,cas}.b32`. It comes with theorems about
what any total order of such atomics produces, and with an executable oracle: a C-ABI shared library compiled from a Rattle
program, each of whose exports is proved equal to the model function. That proof covers the Rattle program. The compiled
`.so` itself is tested against an independent reference, not proved (see "Trusted base" and "Proved versus tested").

**What it is not.** It is not NVIDIA's hardware design (the RTL is proprietary) and it says nothing proved about
silicon: nothing in this folder ran on a GPU. It is a specification-level model of the programming model, written
from the PTX ISA text. Checking it against a real sm_75 GPU is a separate, later step of the suite.

**Type names.** The PTX ISA types the bit-size operations `.b32` (`and`, `or`, `xor`, `exch`, `cas`) and the integer
operations `.u32` (`add`, `inc`, `dec`, `min`, `max`; `inc` and `dec` exist only as `.u32`). The header comment of
`GpuAtomics.antt` (lines 2-3) and the module brief call all ten `.u32`. The theory is frozen, so that comment stays as it is.
The modelled semantics on 32-bit operands is the same under either name.

## Status (each line points at its receipt)

| What | Result | Receipt |
|---|---|---|
| Theory `GpuAtomics.antt`, standalone, fresh cache | 119 declarations admitted, 0 rejected, 0 holes, `ANTT_CHECK_RC=0` | `receipts/dual_kernel.txt` |
| Independent checker `antt-core --kernel both` on that fresh cache | kernels `new` and `proved` both pass, 6197 items, 1364 of which took an answer from the native ℕ extension; `ANTT_CORE_DUAL_RC=0` | `receipts/dual_kernel.txt` |
| Final crate build, all stages (`verdict -O3 --no-fallback`) | `status: passed`; bodies, object, imports, shared-image, theorem, typing, verdict all exit 0; `forbidden_token_scan: []`; `unproved_option_used: false` | `runs/final/build_receipt.json` |
| Exported symbols of the library | 10 `gpu_mm_atomics_*` symbols | `receipts/exports_nm.txt` |
| Mutants (wrong definitions, dropped hypotheses, off-by-one bounds, wrong bodies, wrong contract) | 17 of 17 rejected | `receipts/mutants.json` |
| Native test of `runs/final/gpu_mm_atomics_proved.so` against an independent Python reference | 11,043,198 cases, 0 mismatches | `receipts/native_test.json` |
| Sensitivity of that native test (stand-in C libraries with one subtle bug each) | the correct stand-in passes; each buggy one is flagged on exactly its export | `receipts/native_test_sensitivity.json` |
| Review lemmas `extras/slots_census` (disjoint `atom.add` slots; `seqs01` lists each schedule once), fresh cache | 140 declarations admitted (119 in the byte-identical theory copy, 21 new), 0 rejected, 0 holes, `ANTT_CHECK_RC=0` | `receipts/v2/extras_check.txt` |
| `antt-core --kernel both` on that cache | both kernels pass, 6264 items, 1413 of which took an answer from the native ℕ extension; `ANTT_CORE_DUAL_RC=0` | `receipts/v2/extras_dual_kernel.txt` |
| Mutants of the review lemmas | 35 of 35 rejected, each refusal naming its target theorem | `receipts/v2/extras_mutants.json` |
| Independent verification | rebuild byte-identical; dual kernel passes; 9 of 9 extra mutants rejected; native re-test 11,043,198 cases, 0 mismatches; 26 of 26 audit rows confirmed | `verify/verify_receipt.json` |

## Trusted base

The results called "proved" below rest on the following, besides the AnTT statements themselves.

- **The native ℕ extension.** The project files enable `"native-extensions": ["nat"]`, and both antt-core kernels
  (`new` and `proved`) accept answers that native code computes for natural-number arithmetic, comparisons and bit
  operations; those answers are trusted, not checked. For the theory, 1364 of the 6197 checked items took such an answer
  (`receipts/dual_kernel.txt`: "native extensions enabled: nat; items that took an answer from native code: 1364"; the
  verifier's re-run `verify/dual_kernel.txt` reports the same). For the review lemmas it is 1413 of 6264 items
  (`receipts/v2/extras_dual_kernel.txt`). `omega`, `grind` and the evaluation of numerals rely on it.
- **The checkers.** The `antt` elaborator (`/mnt/geth-vol1/dot-rattle-core-prep.ZVlEyG/source/rattle/build/cargo/release/antt`)
  and the two kernels of antt-core (`/mnt/geth-vol1/gram-upgrade.4WrPYF/corebuild/release/antt-core`), with the std and native
  libraries they read (`/mnt/geth-vol1/gram-upgrade.4WrPYF/checker/antt/lib`).
- **Rattle.** The compiler build (`compiler_sha256` `e3139e4e…` in `runs/final/build_receipt.json`), its core library's
  interface and contracts (`core.rti`, `core.rtc`, `core.rto`, `core.contracts`, hashed under `core_inputs` in the same
  receipt), and the backend, the linker and libc. The oracle theorem is about the Rattle program as this compiler build
  checks it.
- **The `.so` is tested, not proved.** Rattle's verdict covers the source bodies of the exports. Its own output says what
  it does not cover: the object stage prints "note: this code is specialized, so no theorem covers it"
  (`runs/final/object.stderr`), and the verdict ends "No theorem covers the executable. It also trusts the backend, the
  link, libc and all other code in the image." (`runs/final/verdict.stderr`). The library is checked by the native test
  (`receipts/native_test.json`, re-run by the verifier in `verify/native_test.json`).
- **The PTX text.** The model is a reading of the PTX ISA description of `atom`. Whether hardware behaves so is for the
  suite's silicon step.

## The model (`GpuAtomics.antt`)

A word is a native natural number below 2^32 = 4294967296. `AtomOp` has one constructor per instruction:
`aadd b`, `amin b`, `amax b`, `aexch b`, `acas b c`, `ainc b`, `adec b`, `aand b`, `aor b`, `axor b`.
Every atomic returns the old value (PTX `d = old`). It stores the new value given below, which is written from the PTX ISA
description of `atom` (`inc(r,s) = (r >= s) ? 0 : r+1`, `dec(r,s) = (r==0 || r > s) ? s : r-1`, `cas(r,s,t) = (r == s) ? t : r`):

| op | PTX instruction | AnTT function | new value |
|---|---|---|---|
| add | `atom.add.u32` | `add_new old b` | `(old + b) % 4294967296` (the only one that can overflow; it wraps) |
| min / max | `atom.min.u32`, `atom.max.u32` | `min_new`, `max_new` | `min old b`, `max old b` (unsigned) |
| exch | `atom.exch.b32` | `exch_new old b` | `b` |
| cas | `atom.cas.b32` | `cas_new old b c` | `cond (eqb old b) c old` |
| inc | `atom.inc.u32` | `inc_new old b` | `cond (leb b old) 0 (old + 1)` |
| dec | `atom.dec.u32` | `dec_new old b` | `cond (eqb old 0 \|\| ltb b old) b (old - 1)` |
| and / or / xor | `atom.and.b32`, `atom.or.b32`, `atom.xor.b32` | `and_new`, `or_new`, `xor_new` | `bit_and`, `bit_or`, `bit_xor` of `Prim.Native.Nat` |

`atom_new op old` dispatches on the constructor, and `atom op old = (old, atom_new op old)` is the RMW as a function
from the old value to (returned value, new value). **Atomicity** is assumed, not derived: all atomics on the word are
totally ordered. PTX promises that only for atomics that are morally strong relative to each other (see "Limits").
`exec m ops` is the final value after the list `ops` runs in that order (a left fold), and `rets m ops` is the list of
values the atomics returned. A kernel `prog : ℕ → AtomOp` gives each thread id its atomic, and a **schedule**
`s : List ℕ` is the order of the threads on the word. Then `final prog init s = exec init (map prog s)` and
`returned prog init s = rets init (map prog s)`.

As a contrast, there is a small non-atomic machine `NState` with two threads, each running
`ld.u32 r,[a]; add.u32 r,r,1; st.u32 [a],r` (`nstep`, `nrun`, `nonatomic_final`). A second one, `cstep`, is a check-then-set lock.

## Theorems (all `pub` in `GpuAtomics.antt`; line numbers refer to that file)

All are proved without holes or added axioms. The checker's verdict on them is `receipts/dual_kernel.txt`.

**How to read them.** Each plain statement keeps the hypotheses of its AnTT signature. "For a 32-bit `init`" stands for
the hypothesis `init < 2^32` (written `init < 4294967296` in the file), and `% 2^32` is the reduction modulo 2^32 that the
AnTT text carries. Increments, operands and thread ids are arbitrary natural numbers unless a hypothesis says otherwise.
The general theorems are quantified over every initial value, operand function, schedule and permutation; the witnesses
are concrete and are marked as such.

**The seven required theorems**

1. **add is order independent.**
   - `add_order_independent` (l.270): for a 32-bit `init` and any list `vs` of increments, `exec init (map aadd vs) ≡ (init + sum vs) % 2^32`, and any `ws` with `Perm vs ws` (std.List `Perm`) gives the same final value.
   - `add_final_closed` (l.277): for a 32-bit `init`, a schedule `s` of threads running `atom.add (v t)` ends at `(init + sum (map v s)) % 2^32`.
   - `add_schedule_order_independent` (l.282), with no hypothesis on `init` or the increments: every permutation of a schedule of `atom.add` gives the same final value.
2. **Tickets.**
   - `ticket_value` (l.299): for a 32-bit `init`, let n threads each run `atom.add 1` in any schedule `s` of length n. For k < n, the k-th one executed returns `(init + k) % 2^32`.
   - `tickets_unique` (l.309): for a 32-bit `init` and n ≤ 2^32, for j < k < n the j-th and k-th returned values differ. An atomic counter hands out unique tickets.
   - `tickets_wrap_beyond_2_32` (l.486): for a 32-bit `init` and more than 2^32 threads, tickets 0 and 2^32 coincide, so the bound n ≤ 2^32 cannot be dropped.
3. **max, min, and, or, xor are order independent.**
   - `max_order_independent`, `min_order_independent`, `and_order_independent`, `or_order_independent`, `xor_order_independent` (l.195-215): for every operand function `v`, every `init` and every `Perm s s'`, the two schedules give the same final value.
   - Each one is an instance of `commuting_order_independent` (l.169): if every pair of the kernel's atomics commutes on the word (`Commute (prog t) (prog u)` for all t, u), the final value does not change under `Perm` of the schedule. The proof turns the left fold into a right fold (`final_is_fold`, l.161) and then uses `std.List.Perm.foldr-eq`.
   - Laws (l.221-237), for all a, b, c: `max_laws` and `min_laws` give commutativity, associativity and idempotence. So do `and_laws` and `or_laws`. `xor_laws` gives commutativity, associativity and `(a ^ b) ^ b = a`.
   - At the atomic level (l.242-248), for all m, v: `max_atom_idempotent` and `min_atom_idempotent` (running the same atomic twice in a row changes nothing more), and `xor_atom_twice_cancels` (twice in a row restores the word).
   - `max_final_closed` (l.252): for every `v`, `init` and `s`, the final value is `max init (foldr max 0 (map v s))`, the maximum of `init` and all operands.
   - What these theorems use: the order-independence theorems use only that the operations commute, and the laws hold for other commutative, associative operations too. Which operation each one is, is fixed by its definition (the table above), by the oracle contracts and by the native test. Of the max theorems only `max_final_closed` tells max from min (the verifier's mutant v07).
   - `mixed_and_or_order_dependent` (l.505), a concrete witness that order independence does not carry over to a mixture of classes: from 0, `[and 0, or 1]` ends at 1 and `[or 1, and 0]` at 0.
4. **exch is order dependent.**
   - `exch_last_wins` (l.374): for every `v`, `init`, `s` and `t`, the schedule `s ++ [t]` ends at `v t`, the value exchanged by the last thread.
   - `exch_order_dependent` (l.380), a concrete witness: `Perm [0,1] [1,0]`, and from 0, with thread t exchanging t+1, the schedule [0,1] ends at 2 and [1,0] at 1.
   - `exch_not_order_independent` (l.386): the general order-independence statement is false for exch.
5. **CAS has a single winner.**
   - `cas_single_winner` (l.356): take any non-empty schedule `t ∷ s` of threads, each running `atom.cas(compare 0, new 1)` once on a word holding 0. The returned values are exactly `0 ∷ replicate (length s) 1`. So exactly one 0 is returned (by the first-scheduled thread) and `length s` ones, and the word ends at 1.
   - `cas_first_wins` (l.330): for any compare value c, any new value n and any non-empty schedule on a word holding c, the first returns c and every other returns n. It needs no hypothesis n ≠ c.
   - `cas_exactly_one_winner` (l.492): with the hypothesis n ≢ c as well, exactly one c and `length s` copies of n are returned.
6. **Lost update.**
   - `lost_update` (l.425): for every `init`, with no hypothesis, the non-atomic interleaving `ld0 ld1 add0 add1 st0 st1` ends at `(init+1) % 2^32`, the serial order ends at `(init+2) % 2^32`, and the two differ. `lost_update_small` (l.433): when `init + 2 < 2^32`, the interleaving ends at `init + 1` without the modulus, and the two orders of the atomic version end at `init + 2`.
   - `atomic_adds_never_lose` (l.440): for a 32-bit `init`, with `atom.add 1` every schedule `s` of the threads ends at `(init + length s) % 2^32`, that is init plus the number of threads, modulo 2^32.
   - `lost_update_census` (l.650): for a 32-bit `init`, every interleaving `l` ends at `(init + offset_final l) % 2^32` (`nonatomic_is_offset`, l.640). This is proved through the simulation `sim_step` and `sim_run` (l.621, l.629) between the real machine and an offset machine. Counted over the enumerator `seqs01 6`, 20 schedules are complete (three steps per thread); exactly 2 of them, the two serial ones, keep both updates, and the other 18 lose one. The review lemma `seqs01_exactly_once` (`extras/slots_census`, below) proves that `seqs01 6` lists every 0/1 schedule of length 6 exactly once. So these are counts of distinct schedules, and the 20 are all the complete interleavings there are.
   - `interleavings_census` (l.560) is the same count at `init = 0`, by evaluation.
   - `nonatomic_cas_two_winners` (l.682), concrete schedules: the non-atomic check-then-set lets both threads win in the interleaved schedule `[0,1,0,1]` (and one in the serial `[0,0,1,1]`), while `atom.cas(0, 1)` from 0 has exactly one winner in both orders of two threads.
7. **inc wraps.**
   - `inc_wraps` (l.457): for all b, j, k, `exec (j % (b+1)) (replicate k (ainc b)) ≡ (j + k) % (b+1)`. Repeated `atom.inc` with bound b counts modulo b+1.
   - `inc_cycle` (l.464): for k < n, from 0 the k-th of n `atom.inc` with bound b returns `k % (b+1)`, so the values cycle through 0, 1, ..., b, 0, 1, ...
   - `inc_period` (l.474): for m ≤ b, b+1 increments return m to itself.
   - For dec: `dec_wraps` (l.534): for all b, j, k, `exec (j % (b+1)) (replicate k (adec b)) ≡ (j + k*b) % (b+1)`, that is, counting down; `dec_period` (l.541): for m ≤ b, b+1 decrements return m to itself; `dec_inc_inverse` (l.482): for m ≤ b, dec undoes inc and inc undoes dec.
   - For a 32-bit m and b = 2^32-1, inc is the wrapping increment and dec the wrapping decrement (`inc_full_range_is_wrapping_increment` l.510, `dec_full_range_is_wrapping_decrement` l.513).

**Supporting structure**

- `atom_returns_old` (l.106): every atomic returns the old value.
- `rets_at` (l.110): for k < `length ops`, the k-th executed atomic returns the value left by the first k (`exec m (take k ops)`).
- `word_closed` (l.130): for m < 2^32 and operands that are words (`op_words`), the new value stays below 2^32. `final_word` (l.142) and `returned_words` (l.572): for a 32-bit `init` and a kernel all of whose operands are words, the final value and every returned value (k < `length s`) stay below 2^32.
- `exec_append` (l.567).
- `add_returns_prefix_sum` (l.581): for a 32-bit `init` and k < `length s`, the k-th executed `atom.add (v t)` returns `(init + sum (map v (take k s))) % 2^32`, the exclusive prefix sum of the increments in the serialization order, offset by `init` and reduced modulo 2^32. Whether such offsets allocate disjoint slots depends on wrap-around: the review lemma `add_slots_disjoint` proves it when `init + Σv ≤ 2^32`, and `add_slots_bound_needed` shows the bound is needed (`extras/slots_census`, below).

## Review lemmas (`extras/slots_census/`, checked, importing the unchanged theory)

The project follows `m1-grid/extras/sentinels/`. `antt-project.json` names the library `gpumodel` with the native
extension `nat`. `src/Lib.antt` is the root and lists three modules: `GpuAtomics`, `Slots` and `Census`.
`src/GpuAtomics.antt` is a byte copy of the frozen `../../GpuAtomics.antt` (both sha256
`53a5fd1f0eceb96752cf2559f7db1b16b6291893b2e80b7cdbbe2809b1757abe`, `receipts/v2/theory_copy_sha256.txt`). The two
lemma modules import it by the library name (`from gpumodel.GpuAtomics use …`). Nothing in the theory or the crate was
changed. Line numbers below refer to `extras/slots_census/src/Slots.antt` and `.../Census.antt`.

`Slots.antt`: disjoint `atom.add` slots. The thread at position k of the schedule gets back r_k (by
`add_returns_prefix_sum`), and a kernel that uses r_k as an offset owns the slot [r_k, r_k + v t).

- `add_slots_disjoint` (l.50): for every v, init and schedule s with `init + sum (map v s) ≤ 2^32`, if positions j < k of s hold threads tj and tk that got back rj and rk, then no address a lies in both [rj, rj + v tj) and [rk, rk + v tk). It needs no hypothesis on init: if init ≥ 2^32, the bound forces every increment to be 0.
- `add_slots_bound_needed` (l.89): without the bound the same statement is false.
- `add_slots_overlap_on_wrap` (l.84), the witness, one past the bound: init 0 and increments 2^31, 2^31, 1 for threads 0, 1, 2 (`wrap_v`, so init + Σv = 2^32 + 1) return 0, 2^31 and 0. Address 0 is then in the first slot [0, 2^31) and in the third [0, 1). This is the verifier's counterexample.
- Helpers about prefix sums of the increments: `lt_of_get_elem` (l.21), `sum_take_suc` (l.27), `sum_take_mono` (l.36), `sum_take_le` (l.43).

`Census.antt`: the census enumerator `seqs01` of the theory.

- `seqs01_exactly_once` (l.88): for every n and every list l, `occ l (seqs01 n) ≡ cond (is01 n l) 1 0`. So l occurs in `seqs01 n` exactly once if it has length n and each entry is 0 or 1 (`is01 n l = eqb (length l) n && all01 l`), and never otherwise.
- `list_eqb_refl` (l.38) and `list_eqb_sound` (l.44): `list_eqb a b ≡ true` holds exactly when a ≡ b. So `occ l ms`, the number of members m of ms with `list_eqb m l ≡ true`, counts the members equal to l.
- Helpers: `occ_append` (l.55), `occ_map_cons_nil` (l.59), `cond_and_step` (l.63), `occ_map_cons_cons` (l.68), `eqb_suc` (l.76), `and_false` (l.83).

Mutants (`extras/slots_census-mutants/`, `receipts/v2/extras_mutants.json`): 35 wrong variants, at least two for
each of the 16 new theorems, each a copy `mNN/` of the project with one exact edit, made and run by
`mutants_extras.py` with `antt check -j 1 --no-cache src` (so no cached verdict can be reused). Each edited statement is
false, and the receipt gives a witness for each (`why_false`). The edits are off-by-one conclusions, dropped, weakened or
reversed hypotheses (among them the bound of `add_slots_disjoint`, dropped and moved one past 2^32), wrong definitions of
`list_eqb`, `is01` and `all01`, and, in m35, a theory copy whose `seqs01` lists the 0-branch twice and the 1-branch never.
35 of 35 exit with code 1, and in 35 of them the refused declarations include the targeted theorem.
The refused declarations were re-read from the saved logs with `mutants_extras.py --from-logs`, which runs no check: the first
extractor, kept as `mutants_extras_v1.py`, missed the form ``(in `name`)`` that TypeMismatch lines use (m11, m28, m29). The exit
codes are those of the run, and its first extraction is kept as `receipts/v2/extras_mutants_first_extract.json`.

## The oracle (`atomics.rt` → `runs/final/gpu_mm_atomics_proved.so`)

Ten C-ABI exports, each `#[total]` (no panic, no overflow, terminates) with `u32` arguments and a `u32` result. Each returns the
**new** value of the word. The instruction's returned value is the input `old` itself, so it is not exported.
Each export has two ensures clauses. `exact` gives the result as the per-operation function of the theory, and `model`
gives it as `atom_new` of the matching constructor. The verdict reprints every export with its contract (`runs/final/verdict.stderr`).
These clauses are proved about the Rattle source of each export; the compiled library is tested (see "Trusted base").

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

The first block is the table of the build, unchanged; `receipts/SHA256SUMS` repeats it and adds the README of that time,
whose bytes are now `README_v1.md` (the line `575f4be0…  README.md` in `receipts/SHA256SUMS` therefore matches
`README_v1.md`, not this revised README). The second block lists the files added in the review; `receipts/v2/SHA256SUMS`
repeats it and adds this README.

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

| file added in the review | sha256 |
|---|---|
| `README_v1.md` | `575f4be0adf6b0615bb74312296658db7d0343b801b4e556b4a02cb04ebfae60` |
| `extras/slots_census/antt-project.json` | `c0aadd4aaec3c21c77609c33f3de3a4d3df6dff33c6682da46afc09f72aa8b57` |
| `extras/slots_census/src/Lib.antt` | `62b5c36c630284a3eda1bc71a6ebe9a6e66f9fe811d8550515dd40bbae69df7f` |
| `extras/slots_census/src/GpuAtomics.antt` | `53a5fd1f0eceb96752cf2559f7db1b16b6291893b2e80b7cdbbe2809b1757abe` |
| `extras/slots_census/src/Slots.antt` | `0d12eaaacde4107023ac6c535a32f518db3e0b52f1e6795c7bcd7d1fcedf1d42` |
| `extras/slots_census/src/Census.antt` | `858d22bf57dcfe008b3fa733e414ec4e980b7300bcd66eabec4f207afbc9f0a1` |
| `extras/slots_census-mutants/mutants_extras.py` | `10b0bef9e19fded04539e56d131515f7fcd0736e86cb5f3054884fdedcda3973` |
| `extras/slots_census-mutants/mutants_extras_v1.py` | `4015911f42d9416c7340791f108d1553834158942b0932c89cbf6f3dc2e20912` |
| `extras/run_review_checks.sh` | `aae882382eca65151ee0155c15f5572e8a543d81210159af11e3d12d9a5e58a1` |
| `receipts/v2/theory_copy_sha256.txt` | `7b5d5d246fdab7eee91c1b20042560de4968bd39315d1bc9a95849e67102df65` |
| `receipts/v2/extras_check.txt` | `8f72c11526d333f371e32c54fb4f8cdae65b874d813cf99b99d00c4c3a8e13ca` |
| `receipts/v2/extras_dual_kernel.txt` | `cbfdccf2dd5e11ebb470c4f3268792ab825e47083715375066b02bef66e2ff36` |
| `receipts/v2/extras_mutants.json` | `316d94dcd86e20bb7e2b97df80987c12f2f796d74d835e66f8fa07c1d3e25adf` |
| `receipts/v2/extras_mutants_run.txt` | `a7cc2cc6af057a2677b21b8d261bee02e67f5e780e860bc9df37ab6b387d61df` |
| `receipts/v2/extras_mutants_first_extract.json` | `b4a2a29737f7a0f06a71c0a2494b9c51cc9d95164ccac3bd22d68061a5f1ada8` |
| `receipts/v2/extras_mutants_reextract.txt` | `aa3b0835c753f44154798a21ba337b8b0c5a202a83d9e72d54e7a00f463a06d7` |

The build receipt also records the compiler (`e3139e4e...`), profile, logic hashes and core inputs. The `.axioms` file and
`verdict.stderr` begin with the driver's standard sentence "this verdict is conditional: the program's MIR keeps `main`'s contract
if these axioms hold". No axiom name follows it: the rest is the list of proved exports, the same shape as the suite's passing
smoke crate.

## Proved versus tested

- **Proved, theory** (AnTT, 119 declarations; `receipts/dual_kernel.txt`): every theorem listed above, about the model,
  with the native ℕ extension trusted for 1364 of the 6197 kernel items (see "Trusted base").
- **Proved, review lemmas** (AnTT, 21 new declarations over the byte-identical theory; `receipts/v2/extras_check.txt`,
  `receipts/v2/extras_dual_kernel.txt`): disjoint `atom.add` slots under `init + Σv ≤ 2^32`, the need for that bound, and the
  exactly-once listing by `seqs01`, with the same native trust (1413 of 6264 items).
- **Proved, oracle against model** (Rattle theorem stage and verdict; `runs/final/build_receipt.json`): for every `u32` input, each export
  returns exactly the model's new value, and it cannot panic or overflow. The theorem covers the Rattle program (the source bodies) and
  its proof terms as checked by this compiler build. The verdict states what it does not cover: "No theorem covers the executable. It
  also trusts the backend, the link, libc and all other code in the image."
- **Tested, the library against an independent reference** (`receipts/native_test.json`, `python3 -I test_native.py`). The reference is written
  from the PTX ISA text, not translated from `atomics.rt` or the theory.
  - Per export: every `(old, b)` pair in `[0,256)^2` (65,536); all pairs of 103 edge values (10,609); and 10^6 random 32-bit cases.
    For inc and dec, half of the random cases put b near old.
  - For cas: every triple in `[0,64)^3` (262,144); a 14 × 14 × 103 edge grid (20,188 triples: `old` and `cmp` each from 14 small
    edge values, 0, 1, 2, 3, 0x7F, 0x80, 0xFF, 0x100, 0xFFFF, 0x10000, 0x7FFFFFFF, 0x80000000, 0xFFFFFFFE and 0xFFFFFFFF, and the new
    value from all 103 edge values), not all 103^3 triples; and 10^6 random triples, half of them with `cmp = old`. The receipt calls the
    grid `edge_triples`, and the docstring of `test_native.py` says "all pairs/triples of edge values"; for cas that phrase means this grid.
    The script is unchanged, so its sha256 still equals `test_script_sha256` in `receipts/native_test.json`.
  - In total 10,967,637 instruction cases, 0 mismatches.
  - Schedule-level checks through the exports: tickets, add/max/min/and/or/xor permutation invariance, exch last-wins and the witness,
    the CAS single winner, inc/dec cycles and periods, and inc/dec at b = 2^32-1.
  - An independent Python enumeration of the 20 non-atomic interleavings (20/2/18 for 26 initial values, through `itertools.product`).
  - Schedule-level total: 75,561 cases, 0 mismatches.
  - How independent: add, min and max are written differently from the Rattle bodies (add masks with `& 0xFFFFFFFF` instead of widening
    to u64), but inc, dec and cas follow the same shape as the PTX pseudo-code and the Rattle bodies, so a misreading of the PTX text
    shared by both would not show here. Real silicon, the suite's later step, is the stronger check.
- **Tested, the test itself** (`receipts/native_test_sensitivity.json`): stand-in C libraries with one subtle bug each are all flagged on the right export.
  The bugs are a saturating add, a signed max, a 16-bit CAS compare, inc with `>` and dec with `>=`.

## Mutants (`python3 -I mutants.py`, `receipts/mutants.json`)

Each mutant is a copy in `mutants/mNN/` with one exact edit (two or three edits for a dropped hypothesis). Theory mutants are checked by
`tools/antt_check.sh --fresh mutants/mNN/antt mutants/mNN/GpuAtomics.antt`. Crate mutants are checked by
`tools/build_crate.py mutants/mNN mutants/mNN/run --upto theorem`. All 17 exit with code 1 (rejected). The receipt records for each one
the edit, the command, the exit code, the first error line, every declaration or contract goal that was refused, and the first counterexample shown.
The verifier added 9 more (`verify/mutants/`, all rejected) and the review lemmas have their own 35 (`receipts/v2/extras_mutants.json`).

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

- **One word, one total order, morally strong atomics only.** Atomicity is assumed, not derived from any hardware description: the
  atomics to the word are totally ordered. The PTX memory model gives atomicity, and with it such an order, only among operations
  that are morally strong relative to each other: in program order, or each strong (an `atom` is) with a scope that includes the
  other's thread; through the same proxy; and on exactly the same bytes. So the model describes, for example, `atom` at the default
  `.gpu` scope from threads of one GPU on one 32-bit word. Atomics whose scopes do not include each other's threads are outside it:
  PTX does not promise, for example, that `atom.cta` operations from threads of two different CTAs on one global word are atomic
  with respect to each other. There are no other locations, no memory consistency model (scopes `.cta/.gpu/.sys`,
  `.relaxed/.acquire/.release`, fences; that is module M6), no address spaces, and no mixing with plain loads and stores except
  the two small non-atomic contrast machines.
- **Operations covered**: `atom.{add,inc,dec,min,max}.u32` and `atom.{and,or,xor,exch,cas}.b32`. Not modelled: `.s32` min/max,
  `.u64`/`.s64`/`.b64` forms, `.f32`/`.f16`/`.bf16` add, vector atomics, `red` (atom without a result), and `.noftz`/rounding variants.
- **Inputs outside 32 bits.** The AnTT functions are defined on all of ℕ. They agree with PTX on 32-bit inputs, which `word_closed`
  keeps closed, and theorems that need it carry `init < 2^32` as a hypothesis. The oracle takes `u32`, so it is only ever called on words.
- **Progress, fairness, contention and performance** are not modelled. A schedule is any order, with no claim about which orders hardware
  actually produces or how often. Warp-aggregated atomics (several lanes combined into one update) are not modelled as such. Given
  the total order assumed above, the order-independence theorems say that for add, max, min, and, or and xor the final value is the
  same whichever order hardware picks.
- **What the order-independence theorems pin down.** They use only commutation, so by themselves they do not distinguish one
  commutative operation from another; the definitions, the contracts and the native test do (see theorem group 3).
- **The non-atomic census** covers one program (ld/add/st), two threads and complete interleavings of length 6. That `seqs01 6`
  lists each schedule once is now proved (`seqs01_exactly_once`, review lemmas).
- **Disjoint slots** are proved only under `init + Σv ≤ 2^32` (`add_slots_disjoint`); past it they can overlap (`add_slots_bound_needed`).
- **Executable trust.** The proof is about the Rattle program as checked by this compiler build. The `.so` additionally trusts the backend,
  the linker and libc (see the verdict and "Trusted base"), and it is only tested, not proved, against the Python reference.
- **No silicon.** Nothing here was run on a GPU. Agreement with real sm_75 behaviour is for the suite's later silicon step.

## Independent verification (2026-12-27)

An independent verifier, `cc-opus55-gpu-mm-v5`, checked the module and wrote all its files to `verify/` (summary receipt
`verify/verify_receipt.json`, finished 2026-12-27T02:51:32Z). It repeated every check itself. Its overall verdict was
"confirmed with notes": the builder's claims hold, and nothing blocks acceptance.

- **Rebuild: byte-identical.** `python3 tools/build_crate.py m5-atomics m5-atomics/verify/rebuild` passed all seven stages (bodies,
  object, imports, shared-image, theorem, typing, verdict `-O3 --no-fallback`), with `forbidden_token_scan: []` and
  `unproved_option_used: false`. The rebuilt library has sha256 `172482844b80…dbcbff5`, the same as `runs/final`, and `verdict.stderr`
  and the `.axioms` file are byte-identical to the builder's (`verify/rebuild/`, `verify/rebuild.log`).
- **Dual kernel: passed.** `tools/antt_check.sh --fresh --dual` on a new cache admitted 119 declarations, 0 rejected, 0 holes
  (`ANTT_CHECK_RC=0`); antt-core `--kernel both` passed kernels `new` and `proved` on 51 modules and 6197 items, 1364 answered by
  the native ℕ extension (`ANTT_CORE_DUAL_RC=0`) (`verify/dual_kernel.txt`).
- **Extra mutants: 9 of 9 rejected** (`verify/mutants/`: `manifest.json`, `results.json`, `results_v09.json`, made by
  `verify/mk_mutants.py` and run by `verify/run_mutants.py`). v01-v06 are wrong crate bodies (add modulo 2^32-1, dec without the wrap at
  0, a saturating inc, a cas that stores cmp, `old & (v|1)` for and, xor for or), each refused on both ensures clauses. v07 (`max_new`
  as min) and v08 (`exec` as a right fold) are theory edits refused in the spec check. v09 (`max_new` as min with `max_final_closed`
  deleted) is refused only by the two contract goals of `gpu_mm_atomics_max`, which shows that the oracle contract alone pins the model function.
- **Native re-test: 0 mismatches.** `python3 -I test_native.py --so runs/final/gpu_mm_atomics_proved.so --out verify/native_test.json`
  (seed 20261227) reproduced the builder's receipt exactly: 11,043,198 cases (10,967,637 instruction cases and 75,561 schedule cases),
  0 mismatches, in 30.7 s (`verify/native_test.json`, `verify/native_test.log`). 37 hand-computed PTX/CUDA spot checks also agree,
  0 bad (`verify/spotcheck.py`, `verify/spotcheck.txt`).
- **Audit counts.** 26 theorem-audit rows (several rows group related theorems; one row is the 20 ensures clauses of the oracle),
  all 26 "confirmed": the AnTT text says what the plain claim says, with no vacuous hypothesis and no definition that bakes in the
  answer. Besides, 8 defects (1 "should fix", 7 notes) and 7 README fixes, all addressed in "Changes after review". Every number in
  the README matched a receipt, all 17 hash rows matched their files, and `receipts/SHA256SUMS` verified 18 of 18. The verifier also
  checked the prior-art statements and found them accurate.

## Changes after review

Every defect and README fix of the verification, and what was done. No frozen file was changed (the theory, `atomics.rt`,
`SpecLib.antt`, `Lib.antt`, `crate.json`, `runs/`, `mutants/` and the first-round files in `receipts/`), and no script of the
build was changed.

| # | Finding | What was done |
|---|---|---|
| D1 (should fix; README fix 1) | "This is why atomic offsets allocate disjoint slots" (after `add_returns_prefix_sum`) is backed by no theorem and is false once the running sum wraps past 2^32. | Lemma added and sentence replaced. `add_slots_disjoint` (`extras/slots_census/src/Slots.antt`) proves the slots pairwise disjoint when `init + Σv ≤ 2^32`. `add_slots_bound_needed` and `add_slots_overlap_on_wrap` check the verifier's counterexample (init 0, increments 2^31, 2^31, 1 return 0, 2^31, 0), so the bound is needed. Both kernels pass; 15 mutants of the slot lemmas are rejected. |
| D2 (note; README fix 2) | The atomicity limit reads as an unconditional PTX guarantee; PTX orders only morally strong atomics. | README fixed: "The model" and "Limits" now say that the total order is assumed for morally strong atomics (for example the default `.gpu` scope with all threads on one GPU and the same 32-bit word), and that `atom.cta` across CTAs is outside the model. |
| D3 (note; README fix 3) | and/or/xor/exch/cas are `.b32` in PTX, not `.u32`. | README fixed throughout ("What this is", "Type names", the model table, "Limits"). The theory's header comment (frozen) still says `.u32`; the README says so. |
| D4 (note; README fix 4) | The intro calls the exports "proved equal to the model function", but the proof covers the Rattle program, not the executable. | README fixed: the intro, the oracle section and the new "Trusted base" section say that the Rattle program is proved and the `.so` built from it is tested, quoting the verdict's "No theorem covers the executable" and the object stage's "no theorem covers it". |
| D5 (note; README fix 5) | The trust statement leaves out the native ℕ extension (1364 items). | README fixed: "Trusted base" and the status table give 1364 of 6197 items for the theory and 1413 of 6264 for the review lemmas, and list the checkers, the Rattle compiler, its core-library contracts and the backend, linker and libc. |
| D6 (note; README fix 6) | Plain statements drop `init < 2^32` or `% 2^32`: `ticket_value`, `tickets_unique`, `atomic_adds_never_lose`. | README fixed. Those three now carry "for a 32-bit `init`" and `% 2^32`. All other rows were re-read against their AnTT signatures, and the missing hypotheses were added: `add_final_closed`, `tickets_wrap_beyond_2_32` and `add_returns_prefix_sum` (init < 2^32), `final_word` and `returned_words` (init and operands are words), `rets_at` and `inc_cycle` (index in range), `dec_period` (m ≤ b), the two full-range inc/dec lemmas (32-bit m). `cas_first_wins` was wrongly said to need n ≠ c (only `cas_exactly_one_winner` does), and `mixed_and_or_order_dependent` is now called a witness rather than a general "within a class only". A "How to read them" paragraph says what "32-bit" and `% 2^32` stand for. |
| D7 (note; README fix 7) | No lemma proves that `seqs01` lists each schedule exactly once; the census claim rests on reading its definition. | Lemma added: `seqs01_exactly_once` (`extras/slots_census/src/Census.antt`), with `list_eqb_refl` and `list_eqb_sound` showing that the count is of equal lists. The census row and "Limits" cite it. 20 mutants of the census lemmas are rejected, among them a theory copy whose `seqs01` duplicates a branch. |
| D8 (note) | The builder's summary says "all edge pairs and triples"; the cas edge triples are a 14 × 14 × 103 grid. | README fixed ("Proved versus tested" lists the 14 values and the 103). The builder's report is not a file of this folder. `test_native.py` was not changed, since its sha256 is bound into `receipts/native_test.json`; the README says how to read its docstring. |
| Audit note | The order-independence theorems and laws would hold for other commutative operations; the operation's meaning comes from its definition, the contract (v09) and the native test. | README: a remark in theorem group 3 and a line in "Limits". Not a defect; no lemma needed. |
| Audit note | The native reference for inc, dec and cas follows the same pseudo-code shape as the Rattle bodies. | README: "How independent" under "Proved versus tested" says that a shared misreading of the PTX text would not show there, and that silicon is the stronger check. Documented limit. |
| Hash files | Editing the README breaks its line in `receipts/SHA256SUMS`, a frozen file. | The old README is kept byte-identical as `README_v1.md`, which that line matches. The new files and this README are hashed in `receipts/v2/SHA256SUMS`. |

## Files

- `GpuAtomics.antt`: the theory (the crate's `--spec` module, and checked standalone).
- `SpecLib.antt` (`pub mod GpuAtomics`), `Lib.antt` (proof module, default tactic), `crate.json`, `atomics.rt`: the crate.
- `runs/final/`: final build (proved library, receipt, verdict). `runs/r01`-`r03` are earlier iterations; `r01` is the `wrapping_add` scope error.
- `receipts/`: dual kernel, mutants, native test, sensitivity, export table, SHA256SUMS (first round, unchanged).
- `receipts/v2/`: review receipts: `extras_check.txt`, `extras_dual_kernel.txt`, `extras_mutants.json`, `extras_mutants_run.txt`,
  `extras_mutants_first_extract.json`, `extras_mutants_reextract.txt`, `theory_copy_sha256.txt`, `SHA256SUMS`.
- `extras/slots_census/`: the review lemmas (`antt-project.json`, `src/Lib.antt`, `src/GpuAtomics.antt` (byte copy), `src/Slots.antt`,
  `src/Census.antt`) and the fresh cache of the receipt run. `extras/slots_census-mutants/`: `mutants_extras.py` (and
  `mutants_extras_v1.py`, the version that ran the checks) and `m01`-`m35` with their logs. `extras/run_review_checks.sh`: the gated script that produced `receipts/v2/`. `extras/work/`: scratch of the review
  (copies `p0` and `p1` of the project, the second with alternative proofs, the drivers `batch.sh` and `combined.sh`, the README
  draft and `fill_readme.py`, which put the receipt numbers and line numbers into this README); nothing in it is a deliverable.
- `mutants/m01`-`m17`: mutant copies and their logs. `mutants.py`, `test_native.py`, `native_sensitivity.py`: the scripts.
- `verify/`: the independent verifier's files (see "Independent verification").
- `README_v1.md`: this README as it was before the review, byte for byte.
- `work/`: scratch theory iterations `t1`-`t11`, a sanity project that showed a false lemma is refused, and a probe crate. Nothing in it is a deliverable.

## Reproduce

```sh
W=/mnt/geth-vol1/cc-gpu-machine-model-20261227; M=$W/m5-atomics
$W/tools/antt_check.sh --fresh --dual $M/antt $M/GpuAtomics.antt          # ends ANTT_CORE_DUAL_RC=0
python3 $W/tools/build_crate.py $M $M/runs/NEW                            # new output dir each time
python3 -I $M/test_native.py --so $M/runs/final/gpu_mm_atomics_proved.so  # writes receipts/native_test.json
python3 -I $M/mutants.py                                                  # writes receipts/mutants.json (about 9 MB of cache per theory mutant)
$W/tools/gate.sh antt $M/extras/run_review_checks.sh                      # review lemmas: fresh-cache check, both kernels, 35 mutants -> receipts/v2/
```
