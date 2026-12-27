# What this suite proves, what it tests, and what nobody outside NVIDIA can prove

Scott asked for "a proof of NVIDIA's entire GPU hardware". That can't be done from outside NVIDIA:
the register-transfer-level design of every NVIDIA GPU, its microcode and its JIT compiler (ptxas)
are closed. What can be done, and what this suite does, is three things:

- prove a precise machine model of the GPU as programmers see it;
- tie executable code to that model by proof;
- check the model against real silicon.

Each layer below says exactly what kind of evidence backs it.

| Layer | What it covers | Evidence | Strength |
|---|---|---|---|
| 1. Model theorems | Grid/CTA/warp/lane hierarchy; warp collectives (shfl.sync, vote, ballot, match) with reductions and scans; SIMT divergence and reconvergence; CTA barriers and race-free shared memory; atomics; a fragment of the scoped PTX memory model | AnTT proofs with zero axioms. The Rattle theorem stage checks them, and the independent antt-core checker re-checks them with both kernels (`receipts/dual_kernel.txt` per module, reproduced from a fresh cache by an independent verifier in `<module>/verify/`) | Mathematical proof for every input the statements quantify over, given the trusted base below |
| 2. Proved oracle source | C-ABI functions (`gpu_mm_*`) whose contracts state their results in terms of the model | Rattle `theorem`, `typing` and `verdict -O3 --no-fallback`, without `--unproved` (`runs/final/build_receipt.json`); an independent rebuild was byte-identical for all six modules | Proof about the Rattle source bodies. Rattle's own verdict says no theorem covers the compiled executable |
| 3. Mutation checks | Deliberately wrong definitions, bodies, hypotheses and bounds | 496 wrong variants, every one rejected: 108 by the builders (`receipts/mutants.json`), 46 by the verifiers (`verify/`) and 342 against the review lemmas in `extras/` (`receipts/v2/`) | Shows the statements are not vacuous for those faults |
| 4. Native tests | The compiled `.so` files | Comparison through ctypes with independent references written from the PTX ISA text: about 79.3 million cases, 0 mismatches (`receipts/native_test.json`), re-run by the verifiers | Testing of the binary, exhaustive where the domain is small. This is where the executables are covered: by tests, not proofs |
| 5. Silicon conformance | One GTX 1650 (Turing, sm_75, driver 595.91.07) | Run 1: tests T1-T7 (`silicon/`). Run 2: the stronger litmus test T5v2 (`silicon-review/t5v2/`). Each observed result is compared with the model and with the proved oracles | Sampled observation on one device and one driver: evidence, never proof |

## The trusted base (what the proofs rely on)

- **The AnTT checkers.** The main `antt` checker, plus `antt-core` with both of its kernels ("new" and "proved"). Both kernels accept answers from AnTT's native natural-number extension (`native-extensions: nat`) for arithmetic and bit operations; the dual-kernel receipts record how many items took such an answer (between about 850 and 1,400 per module). Every computed (by evaluation) theorem relies on it.
- **The pinned Rattle compiler.** `rattle-cdylib`, sha256 recorded in every build receipt, together with its checked core-library contracts and logic.
- **For the `.so` files only:** the Rattle backend, the linker and libc. They are covered by the native tests, not by proofs.
- **NVIDIA's documentation**, read as the specification: the PTX ISA (the shfl.sync pseudocode, the memory consistency model chapter, atom/bar/exit semantics) and the CUDA programming guide (warp formation, compute-capability 7.5 limits). Where the documentation is silent or ambiguous, the model makes an explicit, named choice and says so. One example is the treatment of exited threads at counted barriers (m4).

## Outside the boundary (not proved here, and not provable from outside NVIDIA)

- **The silicon itself:** RTL, timing, electrical behaviour, manufacturing faults, ECC, thermals.
- **Microarchitecture that the programming model hides:** the warp scheduler's choices and fairness; the caches and coherence protocol that implement the memory model; the SFU's internal algorithms (Dot's SFU error-envelope work measures them, it does not prove them); the memory controller; PCIe.
- **NVIDIA's closed software:** the CUDA driver, the PTX JIT (ptxas) and the runtime. Kernels that Rattle emits directly as SASS avoid ptxas, but they still rely on the driver loader and on the hardware.
- **Behaviour that PTX leaves undefined:** shfl.sync reading an inactive or non-member lane, divergent barriers, and data races outside the modelled fragment. The model marks these as undefined or stuck instead of guessing what the hardware does.
- **The rest of the platform space:** other GPU generations; other scopes (.cta mixing, .sys); proxies (texture, surface, constant); mixed-size accesses; and the parts of the PTX memory model outside the litmus catalogue's fragment.

## What silicon showed (GTX 1650, 2026-12-27)

- **Run 1** (lease Lca75cd0fd5, 46 s of GPU time).
  - Every test T1-T7 passed against the model and the proved oracles: all 4,194,304 shfl.sync mode/lane/b/c combinations; vote, ballot and match under divergence; bar.sync and bar.arrive; atomics (unique tickets, a single CAS winner, a contended spinlock); divergent nested if/while programs, compared with per-thread semantics; and 3D special registers.
  - Its litmus part was too weak to tell anything (the roles rarely overlapped), so its "0 weak outcomes" says nothing.
- **Run 2, T5v2** (lease L6fb12feb6f, 30 s of GPU time; grid-wide timer alignment, targeted stress, 3.67 million instances per 2-thread test).
  - It observed real weak behaviour for relaxed .gpu accesses between CTAs (the cross-CTA placement; the SMs of those instances were not recorded): MP 3, SB 3 and LB 1. The model allows all three, so SC would be wrong for this chip.
  - It observed 0 forbidden outcomes. The release/acquire and fenced variants interleaved 87-99% of the time and never showed their weak outcome.
  - CoRR showed 0 violations.
  - 2+2W, IRIW and WRC showed no weak outcome, so this run did not exercise their allowed weak behaviour.

## How the layers connect

The model is a specification of the programming model that NVIDIA documents. The proofs say that the
model has the stated properties, and the oracle source is proved to compute the model. The silicon runs
check that one real Turing GPU did not contradict the model on the executions that were sampled. If
silicon ever shows an outcome that the model forbids, the model, not the silicon, is what has to change,
and that is reported as a finding. None has been seen so far.
