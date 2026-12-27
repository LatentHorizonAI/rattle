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
| Review lemmas `extras/slots_census` (disjoint `atom.add` slots; `seqs01` lists each schedule once), fresh cache | ⟦X_DECL⟧ declarations admitted (119 in the byte-identical theory copy, ⟦X_NEW⟧ new), 0 rejected, 0 holes, `ANTT_CHECK_RC=0` | `receipts/v2/extras_check.txt` |
| `antt-core --kernel both` on that cache | both kernels pass, ⟦X_ITEMS⟧ items, ⟦X_NATIVE⟧ of which took an answer from the native ℕ extension; `ANTT_CORE_DUAL_RC=0` | `receipts/v2/extras_dual_kernel.txt` |
| Mutants of the review lemmas | ⟦MUT_REJ⟧ of ⟦MUT_TOTAL⟧ rejected, each refusal naming its target theorem | `receipts/v2/extras_mutants.json` |
| Independent verification | rebuild byte-identical; dual kernel passes; 9 of 9 extra mutants rejected; native re-test 11,043,198 cases, 0 mismatches; 26 of 26 audit rows confirmed | `verify/verify_receipt.json` |

## Trusted base

The results called "proved" below rest on the following, besides the AnTT statements themselves.

- **The native ℕ extension.** The project files enable `"native-extensions": ["nat"]`, and both antt-core kernels
  (`new` and `proved`) accept answers that native code computes for natural-number arithmetic, comparisons and bit
  operations; those answers are trusted, not checked. For the theory, 1364 of the 6197 checked items took such an answer
  (`receipts/dual_kernel.txt`: "native extensions enabled: nat; items that took an answer from native code: 1364"; the
  verifier's re-run `verify/dual_kernel.txt` reports the same). For the review lemmas it is ⟦X_NATIVE⟧ of ⟦X_ITEMS⟧ items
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

