# NVIDIA Jetson AGX Orin (`sm_87`) Formal AnTT Proofs & Hardware Kernel Verification

This package provides the Jetson AGX Orin / Orin NX / Orin Nano (`sm_87`, `aarch64-linux`,
64 GB unified LPDDR5) formal AnTT model proofs and live hardware verification harness,
complementing the full `emit_ptx --target sm_87` compiler backend and `stack/gpu` driver/cuBLAS/
unified-memory upgrade integrated in `LatentHorizonAI/rattle-f` (`b2af2c99c`) and
`Marxist-Leninist/rattle` (`49348e2c3`).

## Contents

- `ptx_model/src/JetsonSM87.antt`: 31 machine-checked AnTT declarations (0 axioms, 0 holes, 0 warnings)
  covering `sm_87` target/BF16 capability gating, 16-byte vector alignment, 1D CTA + 8-lane BF16 tile
  disjointness/bounds, and Jetson unified-memory OS-reserve preservation and host-read sync coherence.
- `check_jetson_sm87_mutants.py`: Verifies clean `--no-cache` checking and 6 adversarial negative mutants.
- `kernels/jetson_sm87.rt` & `jetson_sm87.py`: Pure-Rattle GPU kernels and live CUDA 13.2 `ptxas --gpu-name=sm_87`
  0-spill CUBIN execution verifier (`fma_rn_f32`, `div_rn_f32`, `ld_global_nc_*`, `prmt_b32`, `f32` bitcasts,
  `fma.rn.bf16`, `rsqrt.approx.f32`, `ex2.approx.f32`).
- `kernels/narrow.rt` & `narrow.py`: Exhaustive FP16/BF16 and native Ampere `fma.rn.bf16` verifier.

## Verified Physical Hardware Receipts (Jetson AGX Orin `sm_87`, CUDA 13.2)

- `JetsonSM87.antt`: 31/31 admitted, 0 axioms, 0 holes, 6/6 negative mutants rejected.
- `narrow.py orin.ptx`: 2,268,672 / 2,268,672 results bit-exact (0 `ptxas` register spills).
- `jetson_sm87.py jetson_sm87.ptx`: 11,048 B `sm_87` CUBIN, 0 stack / 0 spill stores / 0 spill loads,
  256/256 bit-exact on `fma_div`, `nc_prmt_bits`, and `bf16_fma`; `rsqrt`/`ex2` `max_rel <= 1.24e-7`.
