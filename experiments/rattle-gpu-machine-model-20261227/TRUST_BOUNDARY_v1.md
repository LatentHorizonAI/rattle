# What this suite proves, what it tests, and what nobody outside NVIDIA can prove

Scott's request was "a proof of NVIDIA's entire GPU hardware". That cannot be done from outside NVIDIA:
the register-transfer-level design of every NVIDIA GPU, its microcode and its JIT compiler (ptxas)
are closed. What can be done, and what this suite does, is to prove a precise machine model of the
GPU as programmers see it, to tie executable code to that model by proof, and to check the model
against real silicon. Each layer below says exactly what kind of evidence backs it.

| Layer | What it covers | Evidence | Strength |
|---|---|---|---|
| 1. Model theorems | Grid/CTA/warp/lane hierarchy, warp collectives (shfl.sync, vote, ballot, match), SIMT divergence and reconvergence, CTA barriers and race-free shared memory, atomics, a fragment of the scoped PTX memory model | AnTT proofs, zero axioms, checked by the Rattle theorem stage and re-checked by the independent antt-core checker with both kernels (`receipts/dual_kernel.txt` per module) | Mathematical proof, for every input the statements quantify over |
| 2. Proved oracle code | C-ABI functions (`gpu_mm_*`) whose contracts state their results in terms of the model | Rattle `theorem`, `typing`, `verdict -O3 --no-fallback`, no `--unproved` (`runs/final/build_receipt.json`) | Proof about the source, modulo the Rattle compiler's own trusted base (see rattle/docs/THREAT_MODEL.md) |
| 3. Mutation checks | Deliberately wrong definitions, bodies, hypotheses and bounds | Each must be rejected by the checker (`receipts/mutants.json`) | Shows the statements are not vacuous for those faults |
| 4. Native tests | The built `.so` files | ctypes comparison with independent references written from the PTX ISA text (`receipts/native_test.json`) | Testing of the binary, exhaustive where the domain is small |
| 5. Silicon conformance | GTX 1650 / GTX 1660 SUPER (Turing, sm_75) | `silicon/` harness: every observed result is compared with the model and the proved oracles; litmus outcomes forbidden by the model would be reported as findings | Sampled observation on one device and driver: evidence, never proof |

## Outside the boundary (not proved here, and not provable from outside NVIDIA)

* The silicon itself: RTL, timing, electrical behaviour, manufacturing faults, ECC, thermals.
* Microarchitecture that the programming model hides: the warp scheduler's choices and fairness,
  caches and the coherence protocol that implements the memory model, the SFU's internal algorithms
  (Dot's SFU error-envelope work measures them; it does not prove them), the memory controller, PCIe.
* The CUDA driver, the PTX JIT (ptxas) and the closed runtime. Kernels that Rattle emits directly as
  SASS avoid ptxas, but still rely on the driver loader and the hardware.
* Behaviour that PTX leaves undefined: shfl.sync reading an inactive or non-member lane, divergent
  barriers, data races outside the modelled fragment. The model marks these undefined or stuck instead
  of guessing what the hardware does.
* Other GPU generations, other scopes (.cta mixing, .sys), proxies (texture, surface, constant), mixed-size
  accesses, and the parts of the PTX memory model outside the litmus catalogue's fragment.

## How the layers connect

The model is a specification of the programming model that NVIDIA documents (the PTX ISA and the CUDA
programming guide). The proofs say that the model has the stated properties. The oracle code is proved
to compute the model. The silicon run checks that one real Turing GPU did not contradict the model on
the executions that were sampled. If silicon ever shows an outcome that the model forbids, the model,
not the silicon, is what has to change, and that is reported as a finding.
