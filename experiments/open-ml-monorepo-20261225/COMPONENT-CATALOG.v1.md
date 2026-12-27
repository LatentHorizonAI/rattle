# Verified component catalogue — v1

A pointer-only continuation of the open ML / GPU research workspace, not an integrated production runtime or shared API claim. [Machine-readable catalogue](COMPONENT-CATALOG.v1.json). Existing [upstream pins](MONOREPO.json), [reference manifest](refs-MANIFEST.json), README, and licenses are unchanged. Current stack has 15 gitlinks: the original 14 pins plus the previously added OpenRattle Explorer. OpenCUDA remains excluded/reference-only. No submodule initialization, binaries, model weights or corpus added here.

| Component | Evidence level | Decision |
|---|---|---|
| [N8192 guarded FP32 softmax candidate](https://github.com/Marxist-Leninist/rattle/tree/f5f0bda932d51c77b3b5ccf2095a975035bfb60d/experiments/rattle-n8192-candidate-20261227) | physical operator pair | Operator-only index 111.019094 vs PyTorch 100; experimental |
| [Multi-regime SM75 self-optimizing batched GEMM](https://github.com/Marxist-Leninist/rattle/tree/1acb5bc448cb89e559049ad6126b8d9a30a40f80/experiments/rattle-selfopt-gemm-20261227) | physical operator forward and both gradients | 184 physical operator runs; independent checker gap remains |
| [Bounded native GEMM fixed matched six-cell candidate](https://github.com/Marxist-Leninist/rattle/tree/f11b9410f50864c538537d081bf0af6b51843a1b/experiments/rattle-optimization-20261227) | physical operator forward and both gradients | Exact native_256 operator index 84.541780; PyTorch faster |
| [Complete tiny causal Transformer direct-SASS baseline integration](https://github.com/Marxist-Leninist/rattle/tree/1456a172d59b07876d7bed487658956e1e838b76/experiments/rattle-transformer-native-integration-20261227) | cpu host dispatch simulation and local proof | Complete tiny graph CPU mock; physical trainer unverified |
| [Complete tiny Transformer self-opt GEMM integration](https://github.com/Marxist-Leninist/rattle/tree/87db63d92036496ba44bee5dfc0eef9ef5c484ba/experiments/rattle-transformer-selfopt-integration-20261227) | cpu peer abi and numerical simulation | 477 vs 2,102 simulated launches; physical gate closed |

## Current selected-kernel gate

At 04:30 UTC, a read-only reviewer check of the exact selected C3 k4/k8 images returned 705 from both native checker and independent oracle: 4 of 128 slots and 41 of 160 slots respectively, 45 unknown slots across **10 observed opcode families**. This is an observed gate status, not a released independent zero-verdict receipt or proof, nor a count of all ISA gaps. The full self-opt Transformer physical gate remains closed until independent exact-image clearance, matching proved DSO, and fresh authorized device admission. No component operator benchmark is a physical whole-Transformer training result. Do not pool these different timing protocols or claim whole-model speed from CPU dispatch counts.

Public source pins and exact README/evidence Git blob IDs are in the JSON; every cited pair was read back from the published commits. Use the component's own exact scope, contracts, and reproduction procedure. This catalogue does not authorize any GPU launch or alter active training.
