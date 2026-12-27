# M4: CTA barriers and barrier-phased shared memory (`gpu_mm_barrier`)

Module M4 of the cc-gpu-machine-model suite (Turing sm_75: GTX 1650 / GTX 1660 SUPER). Folder
`/mnt/geth-vol1/cc-gpu-machine-model-20261227/m4-barrier/`, agent `cc-opus55-gpu-mm-m4`, 2026-12-27.

**What this is.** A precise, specification-level machine model of the PTX barrier and shared-memory
programming model (bar.sync / bar.arrive / bar.red, 16 named barriers, counted barriers, exited threads,
barrier-separated phases), written in AnTT; theorems about it checked by AnTT (and re-checked from a fresh
cache by the independent antt-core checker with both kernels); a C-ABI oracle written in Rattle whose
results are proved equal to the model's functions (at the level of the Rattle source; the compiler
backend and linker are trusted); 23 deliberately wrong variants that the checkers reject;
and a native test of the compiled oracle against independent Python references.

**What this is not.** It is not NVIDIA's hardware design: the RTL is proprietary and was not used. Nothing
here ran on a GPU. Whether real sm_75 silicon behaves like this model is a separate check (module `silicon`).

## Files

| File | Role |
|---|---|
| `GpuBarrier.antt` | the theory: 226 declarations, all `pub`, checked standalone with no holes |
| `crate.json`, `SpecLib.antt` (`pub mod GpuBarrier`), `Lib.antt` (default tactic) | the Rattle crate `gpu_mm_barrier` |
| `barrier.rt` | the six C-ABI exports; each `ensures` gives the result through theory functions |
| `runs/final/` | final full build: `build_receipt.json`, `gpu_mm_barrier_proved.so` (+ `.axioms`) |
| `receipts/dual_kernel.txt` | fresh-cache AnTT check + antt-core `--kernel both` |
| `mutants.py`, `receipts/mutants.json`, `mutants/mNN/` | 23 negative controls, each in its own crate copy |
| `test_native.py`, `receipts/native_test.json` | ctypes test of the `.so` against independent Python references |
| `dev/` | working drafts and logs (not deliverables) |

## The model

**(a) Barrier counters (Part A).** A barrier's state is `(arrived, generation)`. `arrive E s` is one
arrival with expected count `E`: if `arrived + 1 < E` the state becomes `(arrived + 1, generation)`,
otherwise the barrier releases: `(0, generation + 1)`. `released a E` is 1 exactly when an arrival with
`a` threads already arrived completes the barrier. A bar.sync waiter that arrived in generation `g` may
continue once the generation exceeds `g` (`waiter_released`). `BarKind` distinguishes `Sync` (bar.sync,
the issuing thread waits unless its own arrival completes the barrier) from `ArriveOnly` (bar.arrive,
never waits) through `blocks`. Named barriers: a CTA has ids 0..15 (`valid_bar_id`), each with its own
state; `bar_arrive id E bs` changes barrier `id` only. A thread count `b` is valid (`valid_count`) when
it is a positive multiple of 32 and at most the CTA size rounded up to whole warps. bar.red: arrivals
carry a predicate and the barrier accumulates the population count (`red_arrive`, `red_value`).

**Exited threads (episode model).** One barrier episode with `n` participants: each thread either
`Arrives` or `Exits` (exits, or takes a path that skips the barrier). A schedule is any list of thread
ids; a thread acts at most once per episode (later events of that thread, and ids `>= n`, do nothing).
Whether an exited thread counts as arrived is the explicit parameter `xc` of `ep_step` / `ep_run`. For
sm_70 and later this is not precisely documented, so the theorems use the conservative `xc = false`.

**(b) One barrier phase (Part B).** `n` threads; thread `t` has a finite list of operations
`Ld r a` (r := shared[a]), `St a e` (shared[a] := e), `Comp r e` (r := e); addresses are concrete;
expressions `Lit c | Reg r | Tid | Add | Mul` read only the thread's own registers and its tid, with
32-bit wrap-around. State `PState` = shared memory, per-thread registers, per-thread program counters.
A schedule is any list of thread ids; `step` runs the chosen thread's next operation, or does nothing if
that thread has finished or is not a participant (`t >= n`). `RaceFree n prog`: if `t < n` writes
address `a` and `u < n` reads or writes `a`, then `t = u` (for distinct threads, no address written by
one is read or written by the other). `Complete n prog s`: running `s` takes every thread `t < n`
through all `len (prog t)` of its operations (a property of the program counters alone, `pc_run`;
the lemma `run_pc` proves that `pc_run` is exactly the program-counter part of `run`).

**(c) Two phases with a real barrier (Part C).** `CState` adds a second program counter, per-thread
"arrived" flags and a barrier counter. A thread's events run its phase-1 operations, then its arrival
(Part A counter, `E = n`), then (while the generation is unchanged) nothing, then its phase-2 operations.
Any interleaving is allowed: fast threads reach the barrier early and wait while others are still in phase 1.

## Theorems (all proved; AnTT names in `GpuBarrier.antt`)

| # | AnTT name | Statement in plain words |
|---|---|---|
| 1 | `barrier_counts` | For `E >= 1` and any `g`: after `k < E` arrivals from `(0, g)` the state is `(k, g)`; the `E`-th arrival gives `(0, g + 1)`; after any number of arrivals from `(0, g)`, `arrived < E` (it never reaches, let alone exceeds, `E` between releases). Helpers: `counts_from` (from `(a, g)`, `a + k < E` arrivals give `(a + k, g)`), `arrive_gen` (one arrival advances the generation by exactly `released a E`), `arrive_bounded`. |
| 2 | `sync_waits_for_all` | No early release: from any state `(a, g)`, if a bar.sync waiter of generation `g` is released after `k` more arrivals, then `E <= a + k`, i.e. `E` arrivals happened in generation `g`. `sync_waits_from_start`: from `(0, g)`, released implies `E <= k`. `release_frees_waiters`: the completing arrival releases every waiter of generation `g`. `arrive_only_never_blocks`: bar.arrive never waits. `sync_blocks_until_release`: bar.sync blocks exactly when its own arrival left the generation unchanged. |
| 2b | `barrier_separation` | In every schedule of an episode with `E = n` (exits not counted): if a bar.sync waiter of generation `g` has been released, then every participant `u < n` has executed its arrival and none of them exited. |
| - | `named_self`, `named_other`, `named_commute` | An arrival at barrier `id` updates exactly barrier `id`; arrivals at two different ids commute (the 16 barriers are independent). |
| 3 | `drf_schedule_independence` | **Main result.** For every `n`, every program `prog`, every initial memory and registers: if the phase is `RaceFree`, any two complete schedules give the same final shared memory (pointwise) and the same registers for every thread. General `n`, arbitrary schedules (finished threads and non-participants may appear in them). |
| 3 | `drf_canonical` | The final state of every complete schedule of a race-free phase is the canonical state: an address written by thread `t` holds the value of `t`'s own local run of its whole program, every other address its initial value; the registers are each thread's local run. (Proof: the invariant `Inv`, preserved by every step (`inv_exec`, `inv_step`, `inv_run`), says that the state equals the canonical state of its own program counters; `load_value` is where race freedom is used.) |
| 3 | `seq_complete`, `drf_equals_sequential` | Complete schedules exist for every program (thread 0 to completion, then thread 1, ...), so Theorem 3 is never vacuous; every complete schedule of a race-free phase gives the sequential schedule's result. |
| 4 | `phases_compose` | A program of any number of race-free phases, where phase `i + 1` starts from phase `i`'s final memory and registers, has a result independent of the (complete) schedule chosen in every phase. |
| 4b | `barrier_phases_canonical`, `barrier_phases_independent`, `barrier_phases_match_composition` | Part C: with an actual counted barrier between two race-free phases and an arbitrary interleaving, every complete run (barrier released, every thread through phase 2) ends in the canonical two-phase result; two complete runs agree; and the result equals Theorem 4's phase composition for any complete per-phase schedules. So the phase boundary used in Theorem 4 is justified by the counter semantics for two phases. |
| 4b | `barrier_progress`, `barrier_phases_reachable` | Progress: with every one of `n >= 1` threads participating (no exits), the schedule "all of phase 1, then every arrival, then all of phase 2" (`full_sched`) is a complete run of the barrier machine, for every pair of programs; so the hypotheses of Theorem 4b are always satisfiable and, for race-free phases, the canonical two-phase result is reached by an actual run. With Theorem 6 this gives the dichotomy of the counter model: all participants arrive, the barrier releases; one exits, it never does. |
| 4b | `exchange_demo` | Concrete instance: two threads write their own slots, meet at the barrier (thread 0 arrives first and its extra event while waiting does nothing), then each reads the other's slot: values 6 and 5. Both phases are certified race-free by the checker below. |
| 5 | `race_witness` | The hypothesis of Theorem 3 is needed: `t0: St 0 1`, `t1: Ld r0 0`; schedules `[0, 1]` and `[1, 0]` are both complete; thread 1's register 0 ends as 1 in one and 0 in the other; and the phase is not `RaceFree`. |
| 6 | `divergent_barrier_deadlock` | `n` participants, some `t0 < n` exits or skips the barrier, exits are not counted, expected count `E >= n` (in particular the default `E = n`): for every schedule the generation stays `g`, fewer than `n` arrivals are recorded, and every bar.sync waiter of generation `g` stays blocked (in the counter model: it waits forever). |
| 6 | `exit_counting_matters` | The parameter is not vacuous: in a concrete 2-thread episode where thread 0 exits, the barrier releases if exits count (`xc = true`) and does not if they do not. |
| 7 | `bar_red_popc`, `red_and_popc`, `red_or_popc` | bar.red: with `E` participants each contributing a predicate, the completing arrival delivers the population count of the predicates and resets the barrier to `(0, g + 1, 0)`; `.and` is true exactly when popc equals the number of participants, `.or` exactly when popc > 0. |
| - | `race_free_b_sound`, `demo_race_free`, `demo_complete`, `demo_deterministic`, `demo_value` | A Boolean checker `race_free_b` that certifies `RaceFree` by evaluation, and a 4-thread instance (store own slot, reload it, read a never-written address, add) certified by `refl`, hence schedule independent by Theorem 3. |
| - | `pair_race_sound`, `pair_race_complete` | The exported 2-thread race checker is exact: `pair_race` reports a race iff the 2-thread, one-operation-each phase is not `RaceFree`. |

## Oracle exports (`runs/final/gpu_mm_barrier_proved.so`)

All are `#[total]` Rattle functions; their `ensures exact` clauses are proved by the crate's theorem stage.

| Symbol | C signature | `ensures` (theory function) |
|---|---|---|
| `gpu_mm_barrier_arrive` | `uint64_t (uint32_t arrived, uint32_t expected, uint32_t generation)` | `result ≡ arrive_packed expected arrived generation`, i.e. `(g' mod 2^32) * 2^32 + a'` where `(a', g') = arrive expected (arrived, generation)` |
| `gpu_mm_barrier_released` | `uint32_t (uint32_t arrived_before, uint32_t expected)` | `result ≡ released arrived_before expected` (1 iff `arrived_before + 1 >= expected`) |
| `gpu_mm_barrier_valid_count` | `uint32_t (uint32_t b, uint32_t cta_size)` | `result ≡ b2n (valid_count b cta_size)` |
| `gpu_mm_barrier_valid_id` | `uint32_t (uint32_t id)` | `result ≡ b2n (valid_bar_id id)` (`id < 16`) |
| `gpu_mm_barrier_blocks` | `uint32_t (uint32_t kind, uint32_t arrived, uint32_t expected)` | `result ≡ b2n (blocks (kind_of kind) expected (arrived, 0))` (kind 0 = bar.sync, other = bar.arrive) |
| `gpu_mm_barrier_pair_race` | `uint32_t (uint32_t k0, uint32_t a0, uint32_t k1, uint32_t a1)` | `result ≡ b2n (pair_race k0 a0 k1 a1)` (kind 0 = Ld, 1 = St, other = Comp; exact by `pair_race_sound` / `pair_race_complete`) |

## Receipts

| File | sha256 | What it shows |
|---|---|---|
| `GpuBarrier.antt` | `d2f05d97a65eceeea12fce9858918748730fedb20371f15f89164600e28e8d1b` | the checked theory text (identical to `antt/src/Lib.antt`, the copy checked by the dual-kernel run) |
| `barrier.rt` | `54a4532d06b7516dd880c497954c18d643df0ade4f5f1a03b6db3315bf14a54a` | oracle source |
| `SpecLib.antt` / `Lib.antt` / `crate.json` | `a6a0c51091626709017b4468e278d7327debf3b65fb497e7ad3e8147ff1399d0` / `1bf218a6362d36c4f46c6d7a69db9fd6a07f463f7ce9509c79ed5b8aed5491ab` / `a8da7d1a932679661f316c493ca22a8f5abe7aeecbfdd7ba4849cc5605ca32df` | crate wiring |
| `receipts/dual_kernel.txt` | `0329da9c52537aa2c6bc5794e033fe12d27f76256e08b4afb4fa9ce03d7d85fb` | fresh cache: `226 declaration(s) admitted, 0 rejected, 0 with holes`, `ANTT_CHECK_RC=0`; antt-core `--kernel both`: `kernel: new`, `kernel: proved`, `checked: 4219 items`, `passed`, `ANTT_CORE_DUAL_RC=0` |
| `runs/final/build_receipt.json` | `8510ab94e51b88cbaf6798648800aad9bf4044cf3e46bdc3caf1e2455c678ca0` | all stages (bodies, object, imports, shared-image, theorem, typing, verdict `-O3 --no-fallback`) exit 0; `status: passed`; `forbidden_token_scan: []`; `unproved_option_used: false`; theory sha `d2f05d97a65eceeea12fce9858918748730fedb20371f15f89164600e28e8d1b` |
| `runs/final/gpu_mm_barrier_proved.so` | `52a879ac99c051c0b0c8a4a9124fdf2ed58941ada60a41fca7c23e9222fdc4c4` | the proved library; its `.axioms` file lists the six proved exports and no axioms |
| `receipts/mutants.json` | `ba7870c2f79aa4a720375368ead1378843e88fd8bd8d737d01ab3cda1fe82318` | `total: 23, rejected: 23, all_rejected: true`: per mutant the edit, command, exit code and first error line |
| `receipts/native_test.json` | `1ed8534bb18285f3e63deb5e60cfcbdde1c1f0658c97b4dfb6f26037c56638cf` | `total_cases: 4,697,906`, `total_mismatches: 0`, `passed: true`, library sha as above |
| `mutants.py` / `test_native.py` | `8eec2a9e8a814099ec3fc975087295182d1cd213cdaa6e6d1a5c9628f24714ab` / `0e1dd31a87d4ba1184c9ac70c9ccec913e42937d11064b281221a47809070a0c` | the scripts that produced the two receipts above |

## Proved versus tested

* **Proved in AnTT** (receipt `receipts/dual_kernel.txt`; also checked as the crate's `--spec` module in
  `runs/final`): every statement in the theorem table, for all parameter values (general `n`, arbitrary
  programs, arbitrary schedules, arbitrary initial memory and registers). No axioms, postulates or holes
  (`forbidden_token_scan: []` in `runs/final/build_receipt.json`).
* **Proved in Rattle** (`runs/final/build_receipt.json`): the six exports' Rattle bodies satisfy their
  `ensures exact` clauses, which give the results through the theory functions above. The compiled
  machine code itself is not covered by a theorem: as the `.axioms` file states, the verdict trusts the
  backend, the link and libc. The theorem stage was shown to be non-vacuous: 7 wrong bodies (mutants m11
  to m17) are refused.
* **Rejected mutants** (`receipts/mutants.json`): 16 theory mutants (early release, release without a new
  generation, read/write conflicts ignored, dropped race-freedom hypothesis, off-by-one participant bound,
  exits counted in the deadlock theorem, off-by-one no-early-release bound, a false race witness, a
  one-sided race checker, a leaking named-barrier arrival, a barrier machine that does not wait, a checker
  that ignores loads, a dropped `n <= E`, separation with exits counted, a barrier releasing on the first
  arrival, progress claimed without `n >= 1`) and 7 oracle-body mutants; all 23 exit 1.
* **Tested, not proved** (`receipts/native_test.json`, `python3 -I test_native.py`): the compiled `.so`
  against independent Python references written from the PTX description (exhaustive small boxes plus
  randomized and edge cases near 2^32): `arrive`, `released`, `valid_count`, `valid_id`, `blocks`,
  `pair_race` (also cross-checked dynamically: whenever it reports no race, both schedules of the 2-thread
  phase agree), 16 named barriers driven through `arrive`; plus an independent Python phase simulator:
  3000 random race-free phases x 20 random complete schedules, 800 multi-phase programs, 1500 two-phase
  programs on a machine with a real counted barrier x 10 interleavings, the race witness, divergent and
  separation episodes driven through the `.so`. 4,697,906 cases, 0 mismatches. As information only,
  1751 of 1792 random racy phases showed schedule-dependent results.
* **Not done here:** no GPU was used; no claim about silicon.

## Limits (what the model leaves out)

* A specification-level model of the PTX programming model as used on sm_75, not NVIDIA's hardware
  design or RTL, and not validated against silicon in this module.
* Shared memory inside a phase uses an interleaving semantics (each operation atomic, sequentially
  consistent). The PTX memory model with its relaxed orders is not modeled here (module M6). The memory
  effect of bar.sync (writes before the barrier visible to participants after it) is built into the
  model (one shared memory), not derived.
* Part C covers one barrier between two phases with `E = n` and no exits (progress is proved for this
  case); chains of more phases are covered by the composition model (`phases_compose`), whose phase
  boundary Part C justifies for two phases.
* Arrivals are counted per thread. Warp-granular counting and divergence rules of older architectures,
  and the exact sm_70+ treatment of exited threads, are not modeled beyond the explicit parameter `xc`
  (conservative choice `xc = false` in the theorems).
* In the episode model a participant arrives at most once per generation (repeated bar.arrive by one
  thread in the same generation is outside Theorems 2b and 6; the counter itself counts any arrivals).
* Operations: one memory space (shared), concrete addresses, `Ld`/`St`/`Comp` only; no atomics, fences,
  vector or byte-granular accesses, address arithmetic, or cp.async. `bar.red` is modeled at the counter
  level only, not inside the phase machine.
* The model's generation is unbounded; the `arrive` export reports it modulo 2^32. `valid_count` follows
  this suite's specification (positive multiple of 32, at most the CTA size rounded up to whole warps).
* Housekeeping: to keep the folder under 200 MB without deleting anything, duplicate checker-cache files
  under `mutants/*/antt*/cache*` and `antt/cache*` were replaced by hard links to byte-identical files
  (util-linux `hardlink`, sha256 compare; logs `dev/hardlink_dedup.log`, `dev/hardlink_dedup2.log`). No
  receipt or source was touched.

## Prior art

* Dot's `simt-generation-trace` (Marxist-Leninist/rattle @ c4167f29, masked-softmax-fp32) proves a
  fixed-cohort SIMT barrier-generation trace (per-member clocks, release only when every member arrived,
  no exits, no counted or named barriers). M4 covers the general counter semantics, named and counted
  barriers, exits and deadlock, and race freedom implies schedule independence for general `n`.
* The earlier `experiments/gpu-execution-proof` crate proves, for a fixed sum4 kernel, that disjoint
  shared stores commute and that a same-slot store pair is a race; Theorem 3 here covers arbitrary
  race-free programs and schedules. (Not read for this module: the OpenRattle Lean model and Dot's
  warp-collective-agreement, which concern other parts of the suite.)

## Reproduce

```
cd /mnt/geth-vol1/cc-gpu-machine-model-20261227/m4-barrier
python3 ../tools/build_crate.py . runs/<new-dir>                                   # full build
../tools/antt_check.sh --fresh --dual "$PWD/antt" "$PWD/GpuBarrier.antt"           # dual kernel
MUT_TAG=_rN python3 mutants.py                                                      # 23 mutants (new antt dirs)
python3 -I test_native.py                                                           # native test
```
