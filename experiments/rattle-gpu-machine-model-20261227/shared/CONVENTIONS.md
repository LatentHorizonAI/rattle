# cc-gpu-machine-model-20261227 conventions (all modules)

* Work root: /mnt/geth-vol1/cc-gpu-machine-model-20261227 on geth. One module per folder (m1-grid ... m6-memmodel, silicon).
* Never `rm -r` / `rm -rf` (SG blocks it): make new directories (runs/r01, runs/r02, ...). Keep disk use small.
* Crate names: gpu_mm_grid, gpu_mm_warp, gpu_mm_simt, gpu_mm_barrier, gpu_mm_atomics, gpu_mm_memmodel.
  Theory files: GpuGrid.antt, GpuWarp.antt, GpuSimt.antt, GpuBarrier.antt, GpuAtomics.antt, GpuMemoryModel.antt.
* C-ABI exports: `gpu_mm_<module>_<name>`, scalar arguments and results only (u32/u64/i64), no pointers.
* Theory files import only Prim.Native.Nat, std.*, native.* so they check standalone (tools/antt_check.sh) and in the crate.
* 32-bit words: native ℕ with explicit `% 4294967296`. Lanes 0..31. Bits of a word: (x / 2^k) % 2.
* Final build: runs/final (python3 tools/build_crate.py <module> <module>/runs/final). Receipts in <module>/receipts/.
* shfl rule: shared/SHFL_SPEC.md. Litmus tests, outcome encoding, expected verdicts: shared/litmus_catalogue.json.
* No axioms, postulates, holes, --unproved, `proved = False`. Never weaken a statement to make it pass.
