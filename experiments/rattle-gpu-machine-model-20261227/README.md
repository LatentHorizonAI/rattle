# A formal machine model of an NVIDIA Turing GPU (sm_75), in Rattle and AnTT

*2026-12-27. Work folder `geth:/mnt/geth-vol1/cc-gpu-machine-model-20261227`. Lead agent `cc-opus55-rattle-gpu-model`.*

## The short answer

Scott asked for "a proof of NVIDIA's entire GPU hardware". **That is not possible from outside NVIDIA.** The chip's register-transfer-level design, its microcode and its PTX compiler (ptxas) are closed. This suite does the strongest honest thing instead, in three parts:

1. **It proves a machine model.** The model is a precise formal description of the GPU as NVIDIA documents it to programmers (the PTX ISA and the CUDA guide), on Turing sm_75. It has six modules and 1,276 AnTT declarations, and uses **zero axioms**. Every proof is re-checked by a second, independent checker with both of its kernels.
2. **It proves code against the model.** 48 C-ABI functions in six Rattle libraries are proved, at source level, to compute exactly what the model says (`verdict -O3 --no-fallback`, never `--unproved`). The compiled `.so` files are tested against independent references: 79.3 million cases, 0 mismatches.
3. **It checks the model against real silicon.** Two runs on a GTX 1650 (driver 595.91.07):
   - every warp, barrier, atomic, divergence and thread-numbering test passed;
   - a stronger litmus test **caught the chip doing real weak memory orderings** (MP, SB, LB), all of which the model allows;
   - **no outcome the model forbids** was ever observed.

What is proved, what is tested and what lies outside the boundary is set out in **[TRUST_BOUNDARY.md](TRUST_BOUNDARY.md)**.

## The modules

| Module | What it models | Main results (all proved, for every input the statement quantifies over) |
|---|---|---|
| [m1-grid](m1-grid/) | grid → CTA → warp → lane | 3D thread, CTA and global ids are bijections for any extents. A warp is 32 consecutive ids. Launch lane masks are bit-exact (with popcounts). A grid-stride loop visits each index exactly once. Tile mappings are bijections. A valid sm_75 launch can exceed 2^64 threads, which is why the oracle guards its u64 results. |
| [m2-warp](m2-warp/) | `shfl.sync`, `vote`, `ballot`, `match`; warp reductions and scans | The exact PTX shuffle source rule (all four modes, every CUDA width, segment containment, closed forms for every `b`). The butterfly all-reduce leaves **every lane** with the warp sum, for every input function. Down-reduction and Kogge–Stone inclusive scan, mod 2^32. Ballot, any, all, uni and popc laws. `match.any` is an equivalence. Segmented versions hold for every width 2^k. |
| [m3-simt](m3-simt/) | divergence and reconvergence | **`simt_refines_threads`:** masked SIMT execution of any structured program (nested if/while) gives each lane exactly what that lane computes alone, under any branch order or scheduler. Lanes are independent. Uniform branches don't diverge. Mask algebra. An issue-cost model. |
| [m4-barrier](m4-barrier/) | `bar.sync`, `bar.arrive`, named and counted barriers, shared memory | No early release. The barrier releases after exactly E arrivals, and the 16 named barriers are independent. **`drf_schedule_independence`:** a race-free phase gives the same memory and registers under any two complete schedules, for any number of threads; multi-phase composition holds, as does a real-barrier machine. A race witness. Divergent-barrier deadlock (conservative counting), NVIDIA's documented rule that exited threads release the CTA barrier, and "every schedule in which all participants arrive releases it". `bar.red`. |
| [m5-atomics](m5-atomics/) | `atom.{add,inc,dec,min,max}.u32` and `atom.{and,or,xor,exch,cas}.b32` | Add, max, min, and, or and xor are order-independent, with closed forms mod 2^32. Tickets are unique: the k-th returns init + k, and the bound is tight. Exch is order-dependent. CAS has a single winner. A non-atomic RMW loses an update in 18 of 20 interleavings. Inc and dec wrap. Offsets are disjoint exactly when the sum doesn't wrap. |
| [m6-memmodel](m6-memmodel/) | a fragment of the scoped PTX memory consistency model | An axiomatic (herd-style) model of relaxed, acquire and release accesses with `fence.acq_rel` and `fence.sc` at `.gpu` scope, with a Boolean checker proved sound and complete. All 15 catalogue verdicts match PTX's intent, and every SC outcome is allowed. Release/acquire alone is not SC (proved counterexamples). Axiom coverage: new tests make each axiom decisive, and SC-per-location is implied by causality and coherence. |

**Per-module numbers**

| | m1 | m2 | m3 | m4 | m5 | m6 | total |
|---|---|---|---|---|---|---|---|
| AnTT declarations (frozen theory) | 100 | 191 | 174 | 226 | 119 | 466 | 1,276 |
| proved C-ABI exports | 16 | 7 | 6 | 6 | 10 | 3 | 48 |
| native test cases, 0 mismatches | 16,837,931 | 41,080,632 | 5,349,302 | 4,697,906 | 11,043,198 | 242,492 | 79,251,461 |
| wrong variants rejected (builder + verifier + extras) | 20+5+6 | 13+9+30 | 18+10+21 | 23+7+18 | 17+9+35 | 17+6+232 | **496 of 496** |

## How it was checked

1. **Build.** Six builder agents wrote each theory, its proofs, a proved oracle crate, mutants and native tests. Each final build passes theorem → typing → `verdict -O3 --no-fallback`, with an empty forbidden-token scan. Each `receipts/dual_kernel.txt` ends `ANTT_CORE_DUAL_RC=0`.
2. **Independent verification.** Six verifier agents, plus one for silicon:
   - rebuilt every module from scratch, and every library came out **byte-identical**;
   - re-ran the dual-kernel check from a fresh cache;
   - audited every theorem statement against its plain-English claim;
   - wrote 46 new wrong variants of their own, all rejected;
   - re-ran the native tests.

   Of 116 theorem groups, 113 were confirmed as worded and 3 were overstated in wording only. No theorem was wrong. Evidence is in `<module>/verify/`.
3. **Fixes.** Seven fixer agents addressed every finding without touching any frozen proof file. New lemmas sit in checked `extras/` projects that import byte-identical copies of the frozen theories, each with its own dual-kernel receipt and mutants (`receipts/v2/`). The most important fix: the memory model's original catalogue only ever exercised one axiom (causality). New tests now make coherence and the fence rule decisive, and a model without coherence is rejected.
4. **Lead audit.** `audit/lead_audit.json` re-checks, with no help from the agents:
   - every build status and every `.so`, theory and source hash against its receipt;
   - every dual-kernel exit code, mutant count, native result and silicon verdict.

   It reports 0 problems.

## Silicon: GTX 1650 (Turing sm_75, driver 595.91.07, Vast instance 67907896)

**Run 1, the full suite** (lease Lca75cd0fd5, 46 s of GPU time). Every test passed against independent references and against the proved oracles:

| Test | What ran | Result |
|---|---|---|
| T1 `shfl.sync` | all 4,194,304 mode × lane × b × c combinations, plus random operands: 4,210,688 lanes | PASS (matches the m2 oracle) |
| T2 vote / ballot / match | 65,536 lanes under divergence and exits | PASS |
| T3 barriers | producer/consumer across warps, named counted barriers, barriers in loops, race-free determinism | PASS |
| T4 atomics | 16,384-thread tickets (a permutation), a 2,048-value add chain, max/min, a single CAS winner, a contended spinlock | PASS (matches the m5 oracle) |
| T6 divergence | 20 divergent nested if/while programs, 40,960 threads, against per-thread semantics | PASS |
| T7 special registers | 13 odd 3D launch shapes, 133,149 threads: the linearisation bijection, and `laneid` = linear id mod 32 | PASS (matches the m1 oracle) |

Run 1's litmus part was too gentle to tell anything: the threads rarely raced. So it was redone.

**Run 2, a stronger litmus test** (T5v2: grid-wide timer alignment, targeted stress, a skew scan; lease L6fb12feb6f, 30 s of GPU time):

| Test | Weak outcome observed / instances | Model says | Roles raced |
|---|---|---|---|
| MP | **3** / 3,670,016 | allowed | 22% |
| SB | **3** / 3,670,016 | allowed | 22% |
| LB | **1** / 3,670,016 | allowed | 37% |
| MP+rel+acq, MP+F.ar, MP+F.sc | 0 / 3,670,016 each | forbidden | 87–91% |
| SB+F.sc / SB+F.ar | 0 / 3,670,016 each | forbidden / allowed | 87% |
| LB+acq+rel | 0 / 3,670,016 | forbidden | 99% |
| CoRR | 0 / 3,670,016 | forbidden | 12% |
| 2+2W | 0 / 3,670,016 | allowed | 24% |
| IRIW / IRIW+F.sc | 0 / 1,835,008 each | allowed / forbidden | 5% / 27% |
| WRC / WRC+rel+acq | 0 / 2,097,152 each | allowed / forbidden | 5% / 28% |

What this run shows:
- **Relaxed `.gpu` accesses between CTAs on this chip are not sequentially consistent.** The weak outcomes appeared only in the cross-CTA placement (each role in a different CTA; in those launches 91-96% of instances had their roles on different SMs, but the SMs of the 7 weak instances themselves were not recorded) with `x`, `y` 64 words apart, and never in the same-SM placement; one MP case had no stress at all.
- **Release/acquire and fences stopped every one of them**, even though those tests' roles raced 87–99% of the time.
- **Nothing the model forbids was ever seen.**

The analysis is in `silicon-review/t5v2/notes/run2_weak_outcomes.md`. This is sampled evidence from one device and one driver, never a proof.

## Builds on, and credits

- **Dot** (`dot-rattle-softmax`): `warp-collective-agreement` (ee9c4f62) and `simt-generation-trace` (c4167f29). The m2 and m4 modules cite these and do not redo them.
- Earlier Rattle experiments: `gpu-execution-proof` and `gpu-barrier-model`; `SassFullIsaV2.antt` (sm_75 SASS semantics); `Sm75PipelineHazards.antt`.
- OpenRattle's Lean PTX model (`ptx-model/`: Barrier.lean, RaceCheck.lean, Grid.lean).
- The formal PTX memory model of Lustig, Sahasrabuddhe and Giroux (ASPLOS 2019). m6 is our own formalization of a fragment, not theirs.
- GPU litmus methodology: Alglave et al. (ASPLOS 2015), Sorensen and Donaldson (2016), Kirkham et al. (OOPSLA 2020).

## Reproduce

- **Proofs and oracle:** `python3 tools/build_crate.py <module> <module>/runs/<new>` (add `--upto theorem` for the fast proof loop).
- **Dual-kernel check:** `tools/antt_check.sh --fresh --dual <dir> <module>/<Theory>.antt`.
- **Native test:** `python3 -I <module>/test_native.py`.
- **Silicon:**
  1. `silicon/run_gpu.py` and `silicon-review/t5v2/run_t5v2.py` run on the GPU host; `silicon/README.md` gives the full commands, the copy-back route and the safety limits.
  2. Then run `silicon/check_results.py` and `silicon-review/t5v2/check_t5v2.py` on geth.
- **Every compiler run** goes through `tools/gate.sh`, which allows at most two compiles at once, enforces a memory floor and runs at nice 19.

## Open items (known, stated, not hidden)

- **Litmus coverage.** The weak outcomes the model allows for 2+2W, IRIW, WRC and SB+F.ar were never observed; IRIW and WRC raced only about 5% of the time. So whether the model is more permissive than this chip there is untested. A confirmatory run focused on the cross-CTA, 64-word placement would also pin down the 7 weak instances, which kept no per-instance timing or SM ids.
- **Exited threads.** How an exited thread counts against an explicit barrier thread count is undocumented, so m4 keeps it as a parameter.
- **Fence-SC.** That Fence-SC never decides a verdict in this fragment is shown by computation, not by an AnTT theorem.
- **Model limits.** `bar.arrive never waits` holds by definition. m3 has no per-side cost lower bound and no singleton-groups corollary. These are listed in each module README.
- **Scope of the evidence.** One device and one driver were tested, and the 1660 SUPER was not run. The `.so` files are tested, not proved. Rattle's verdict covers the source, and says itself that no theorem covers the executable.
