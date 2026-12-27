# A verified 256-thread exchange and an RTX 2060 test

**Scope.** Under the stated execution and memory rules, every completed read in this kernel gets its producer's word from the same round. The proof covers every thread order allowed by the model. Three RTX 2060 launches matched that prediction. Equivalence to the circuitry inside the NVIDIA GPU remains open.

This experiment extends the [earlier numerical work](https://github.com/Marxist-Leninist/rattle/tree/5a7ca412a5e61d3f27de9061e893857f598a65ec/rattle/experiments/masked-softmax-fp32/sfu-lattice-envelope) with a separate integer kernel designed to isolate cross-warp communication. The previous [SIMT proof](https://github.com/Marxist-Leninist/rattle/tree/a09a81885f7240982ab7606c7a44f6fbb9da00c5/rattle/experiments/gpu-execution-proof) covers a different program. Neither previous result is assumed by this proof.

## The result on silicon

Each of 64 blocks has 256 threads. In round e of eight, thread t in block b writes its own shared slot, waits for the block, reads slot p = (t + 33) mod 256 in another warp, publishes that word and waits again before reusing memory.

- Output index = 256 × (64 × e + b) + t
- Output value = 256 × (64 × e + b) + p

Each output identifies its round, block and producer. One incorrect substitution changes the expected word. The CPU reference maps producers back to consumers, reversing the direction used in the kernel.

| RTX 2060 launch on 27 December 2026 | Exact words | Guards intact | Observation |
|---|---:|---:|---|
| [Baseline PTX](silicon/rtx2060.json) | 131,072 | 128 | Driver JIT |
| [Instrumented PTX](silicon/rtx2060_smid.json) | 131,072 | 192 | Sampled IDs 0 through 29 |
| [Linked CUDA binary](linked/rtx2060_linked.json) | 131,072 | 128 | Complete 4,384-byte image retained |
| **Total** | **393,216** | **448** | **Zero mismatches** |

These are three evaluations of 131,072 distinct expected words on one device. The hardware sample includes every SM ID reported by the driver. [NVIDIA describes the ID as a momentary observation](https://docs.nvidia.com/cuda/parallel-thread-execution/#special-registers-smid). Sampling an SM gives no fraction of its circuitry verified. The instrumented program includes additional instructions and has a separate digest.

## What breaks when a barrier is omitted

[Replay the schedules](skew.py) using one block, eight rounds and a deliberately uneven warp schedule. The single score is the fraction of all 2,048 words correct. The two faulty variants run in the model only.

| Rank | Synchronisation | Correct | Score |
|---:|---|---:|---:|
| 1 | Both barriers | 2,048 | 100% |
| 2 | Omit the barrier before reuse | 1,600 | 78.125% |
| 3 | Omit the barrier before reading | 512 | 25% |

In the second case, thread 0 expected 33 and got 16,417 from the next round. In the third, thread 32 read slot 65 before its producer wrote it. [The traces](evidence/skew.json) demonstrate possible failures under this schedule. The percentages cannot estimate field failure rates.

## Proof and evidence

| Layer | Checked property | Evidence |
|---|---|---|
| AnTT | Preservation by induction over arbitrary trace lengths, current word, safe reuse, unique producer and output addresses | [Proof](rattle/Exchange.antt) · [Both kernels](evidence/antt.json) |
| Rattle | Two total signed-integer functions for the oracle and thread state, including rejection of invalid descriptors | [Source](rattle/exchange.rt) · [Verdict](evidence/verdict.log) · [136,683 calls](evidence/native.json) |
| x86-64 | Return values of both compiled leaves across all 64-bit input triples under the modelled instruction semantics | [Checker](x86/README.md) · [Full image binding](evidence/x86_image.json) |
| Instruction stream | 34 PTX and 24 encoded SASS checks of this workload including offsets, data flow and control | [PTX](README_ptx.md) · [SASS checker](sass_audit.py) · [Binary](linked/README.md) |
| Interleaving | 22 symbolic checks over per-thread program counters, registers, shared and global arrays, projection, ordering and completion | [Machine](machine.py) · [Results](evidence/machine.json) |
| Original reference circuit | Eight-warp barrier, 256-thread collector and arbitrary producer slot, each checked at RTL and generic gate level. All 21 faulty designs detected | [Barriers](rtl/README.md) · [Data path](rtl/EXCHANGE.md) |

### Why a reader gets the current word

At each block let q be the number of completed barrier releases. For any thread let w count stores and r count reads retired after the global write. The invariant is

    q ≤ w + r ≤ q + 1      and      r ≤ w ≤ r + 1

The induction permits arbitrary delays. A thread can store, load, commit or wait. A release advances the whole block only after every participating thread has arrived. At q = 2e + 1 every producer has exactly e + 1 stores. At q = 2e every previous read has retired. A separate induction on the producer's single-writer slot proves that the value stored there is its latest payload, regardless of initial contents. Register latches model the gap between load and publication. Disjoint global output indices let other blocks interleave without changing any committed word.

The machine checks one arbitrary actor, observer, producer and round. Local facts instantiate the universal invariant only at these points. For release the proof uses the weaker premise that the observed lanes have arrived. A genuine full-block release implies this premise. The Z3 projection checks use a hand transcription of AnTT's transition relation. The correspondence between the proof languages is reviewed at source level.

The architectural assumption comes from [NVIDIA PTX ISA](https://docs.nvidia.com/cuda/parallel-thread-execution/) §§8.9.4, 8.10.1, 8.10.6 and 9.7.15.1. All threads execute the same two aligned barriers in each round with no early exits. For each byte, the producer's write precedes the consumer's read in causality via the first barrier. The read precedes the next write via the second. The same thread writes successive values in coherence order. These rules exclude older and future sources. This requires valid, aligned, non-aliasing allocations, the same memory proxy and no other writers. No assumption of warp lockstep or grid-wide ordering is needed.

Safety allows stalls. In the non-stuttering abstract machine a store, load or commit advances one thread's measure by one, up to 24. A release advances the block generation, up to 16. If unfinished, some thread can progress or all have arrived. This explains termination under continuing service. The circuit can wait forever for an absent arrival.

### The remaining gap to the chip

The [linked image](linked/exchange.cubin.hex) contains 72 instruction slots. Its 1,152-byte code section matches the hexadecimal disassembly. The image-specific decoder follows the 64 slots through EXIT. It checks eight ordered groups of a shared store, barrier, shared load, global store and barrier. Arithmetic is fixed width. Loads remain arbitrary symbols in the instruction checks, so forwarding is a separate obligation. Eight changes to encoded operands produced semantic counterexamples. Two missing barriers were rejected structurally.

The SASS model assumes the observed Turing instruction meanings, the output parameter at constant offset 0x160, normal serial data dependencies within a thread, correct barrier semantics and the declared memory layout. It does not model hardware scheduling control bits, cache coherence circuitry, relocations performed at load, timing or faults. The saved image is the one submitted to the loader. Device instruction memory was not read back. The Rattle driver explicitly limits its theorem to the source-level contracts and trusts core inputs, the compiler backend and link. The separate leaf checks leave the rest of that image outside the claim.

The SystemVerilog implements an original projection with truthful arrivals and one arbitrary tracked word. A whole-chip theorem would need a complete target specification and the actual design or equivalent implementation evidence. It would also need verified links through the driver and instruction decoder to the scheduler, memory hierarchy, interconnect, arithmetic and special-function units, and the remaining device subsystems. This workload makes no floating-point, softmax or other-kernel claim. There is no defensible whole-GPU coverage percentage here.

## Replay

Use Python 3.10 or newer, GNU objdump and z3-solver. The recorded run used Z3 5.5.0. Run from this directory.

```sh
python3 -B verify.py
python3 -B verify.py --rtl
```

The first command checks the manifest and receipts, reruns the PTX, SASS, interleaving, schedule and x86 fixture checks, and reconstructs the linked binary. The second also runs Yosys as described in [the circuit notes](rtl/README.md). Neither launches a GPU. See [the device runner](silicon/README.md) and [linked runner](linked/README.md) to repeat the device experiments.

For a fresh AnTT proof, set ANTT and ANTT_CORE to the two executables, and ANTT_STD to the AnTT standard library root containing src/Path.antt. Run `python3 -B verify.py --antt`. The checker uses a new project directory, checks the whole source folder, requires the exchange module in the cache, and runs both kernels with the trusted natural-number extension. Both checked 189 items including dependencies. The 17 local declarations include definitions and lemmas. Six deliberately broken proofs were rejected.

The Rattle rebuild requires the fork's cdylib verdict driver and matching checked core and logic inputs. The environment names in [build.py](rattle/build.py) select the compiler, core directory, JSON profile containing logic name/path pairs, checked logic, logic hashes and Linux host logic directory. [Build hashes](evidence/build.json) identify the exact inputs and outputs. These external toolchain files are not vendored here.

```sh
python3 -B rattle/build.py fresh
python3 -B rattle/check_native.py rattle/fresh
```

The native check compares both initial device receipts. The top-level verifier also checks the linked run. For a byte-identical build use `python3 -B verify.py --image rattle/fresh/exchange.so`. A different compiler or link can produce different bytes and needs new leaf validation. The original x86 library was checked in full for its digest and leaf extraction. Only the two leaf byte ranges are included here.
