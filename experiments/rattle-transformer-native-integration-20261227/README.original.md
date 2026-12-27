# Tiny full causal Transformer: direct Rattle GPU composition (staged)

Actual CPU reference qualification only at this revision. No physical GPU training
result, no native whole-model proof, and no speedup claim. The staged candidate
requires separately reviewed GEMM composition and a physical idle sm75 lease.

Two layers, width 16, heads 2, context 8, batch 2, MLP width 32, vocabulary 32,
6,352 trainable scalars in 22 arrays. Learned embeddings and positions, RMSNorm,
full causal attention, SwiGLU FFN, residual connections, softmax CE, all reverse
parameter paths, and simple SGD (not AdamW). This is a deliberately tiny
architecture, not a production LLM. Host graph construction and data/checkpoint
validation are explicit. Candidate numerical operations call pinned SASS images;
no Python/PyTorch numerical fallback is implemented. Layout copies use CUDA Driver
D2D, not a proved Rattle memory implementation. PyTorch is the independent
comparator only. Native preexisting cubins cover bounded selected modes, not the
composition, compiler, SFU correctness or general training.

Frozen reference data SHA256 `48fec69d454170857a3e3af4f5fe2af84ad5b636f8e4da1f5888695e4684d432`.
Source is the existing checked CPython public documentation corpus derived from
pydoc; the tokenizer maps to 32 classes, so reported metric is bits/token, NOT
byte BPB. The input data manifest and exact private archive retain the original
provenance. Use unchanged data and exact pinned cubins, no arbitrary remote code.

Run lightweight independent tests:

```
python test_layout.py
python test_layout_contracts.py
```

`cpu-oracle-v1/receipt.json` records actual 3-seed 32-update CPU reference checks,
198 sampled finite-difference coordinates across all 22 parameter arrays,
12 directional derivatives, exact causal control and restart parity. Original test
results bits/token 5.04587→4.35594, 5.18681→4.41625, 5.14401→4.38578.
`layout-receipt.json` records 640 CPU-memory mock layout tests, 53,303 data values,
104 softmax dispatch frames, 12 rejected malformed controls; these do NOT execute
SASS. `layout_contracts.rt` is staged Rattle source, not a compiled theorem.

Physical pilot: before use, review the separate GEMM adapter implementation and
its exact SHA/provenance, verify cubins, explicit lease and idle hardware. Then
invoke `train_gpu.py --help`; actual execution requires `--run-physical-gpu`.
The `--preflight-only` first-step comparison must pass all outputs, gradients,
and parameters. No benchmark aggregate until all matched runs, held-out losses,
checkpoint replay and numerical parity pass. Fixed seeds, data, and learning rate;
GPU and CPU comparator are not bit-identical by assumption. Separate synchronized
step and inclusive checkpoint/validation clocks. No test-based model selection.

Known practical limitation: primitive composition, particularly device copies
and matrix-vector iteration, might be slower than stock kernels. This benchmark
is meant first to establish actual training feasibility rather than claim speed.
