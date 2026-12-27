# Proven GPU model training preflight (27 December 2026)

This optional host-only preflight consumes the **actual native Rattle-proved M1 grid and M4 barrier libraries** from the independently reviewed GPU machine-model suite. It applies their exact geometry and conditional barrier contracts to the selected C3 GEMM pair used by the 6,352-parameter two-layer Transformer training integration.

Run with Python 3 on the x86-64 Linux host that rebuilt the pinned native libraries:

```sh
python3 model_geometry_preflight.py /path/to/gpu-machine-model
```

The libraries are pinned by SHA-256, and the geometry comes from the exact selected 16×16×16 forward and fused-backward plans (peer commit 1acb5bc448cb89e559049ad6126b8d9a30a40f80). The native checks and independently enumerated host-tile owner fixtures passed:

- 306,688 forward/backward plan checks across 153,344 admissible shapes.
- 86 distinct geometry cases; 256 thread/lane identities; 2,383,186 independently enumerated output cells; 768 model-conditional barrier arrivals.
- 12 invalid geometry or deliberately wrong plan controls rejected.

The source and actual JSON result are included. The exact build receipts for M1 and M4 were independently checked as passed, seven stages each, without the unproved option. M1 source `57a29273bb341421f7ee5093267fba2bbd7795c7ab2df6a6829818f1b511ef27`; M4 source `54a4532d06b7516dd880c497954c18d643df0ade4f5f1a03b6db3315bf14a54a`. Receipt SHA-256: M1 `2f7bde82ad61be8b570b4b876b6f5930e09a48544d1f5140fc081362e832cd09`; M4 `8510ab94e51b88cbaf6798648800aad9bf4044cf3e46bdc3caf1e2455c678ca0`.

**Scope:** this is a concrete host-side training-preflight use of the verified model, not a GPU performance result or proof that the SASS actually follows the abstract tile/arrival schedule. In particular the conditional barrier model assumes each participant arrives once. Control-flow refinement, shared-memory race freedom, memory ordering, floating-point arithmetic, compiler/backend, driver and physical training remain separate obligations. The existing physical admission gate in `selfopt_bridge.py` remains unchanged and closed: the exact selected k4/k8 cubin checker verdict must be independently accepted before any physical pilot. Do not use this preflight as a replacement for that gate.

No model weights, native binaries or machine details are included.
