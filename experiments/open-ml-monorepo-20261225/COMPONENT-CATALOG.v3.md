# Open ML component catalogue v3 — 27 December 2026

This add-only pointer catalogue extends [v2](COMPONENT-CATALOG.v2.md) from seven to nine components. The original seven entries, separate license notices, reference manifest and gitlinks are unchanged. See [machine-readable catalogue](COMPONENT-CATALOG.v3.json).

| Added capability | Evidence | Limitation |
|---|---|---|
| [Binary loop GPU suite](https://github.com/Marxist-Leninist/rattle/tree/62637fc63687adc2f040aaffe905819618323c05/experiments/rattle-905b-loop-gpu-20261227) | Actual GTX1650 75.5M hybrid looped Transformer, 24 steps per arm; K1 891.8→1,019.2 tok/s, K2 784.2→885.1, K4 624.2→694.5; bit-exact packed N16 path. | K1/K2 validation worse, K4 better; N1 slower; no equal-quality multi-seed proof, no live 905B changes, not an all-Rattle trainer. |
| [AGILLM-3 CPU speculative engine](https://github.com/Marxist-Leninist/rattle/tree/bd2c54b949417a3de787c1d4dc14e92c940932bb/experiments/rattle-700m-cpu-infer-20261227) | Eight-thread FP32 50.21 tok/s vs 13.10 serial (3.83×), six reasoning prompt exact token parity; F16C chat 40.33 tok/s, eight exact prompts. | CPU hybrid C/AVX/Rattle gates/Torch refiner; not a whole proof or general quality claim. Q8 faster but earlier 180-item synthetic reasoning accuracy 24 vs 28/180. |

The independent selected GPU checker remains hard-blocked pending exact native verified DSO and zero-verdict receipts, plus device admission. This catalogue adds references, not runtime imports or production deployment. Do not pool incompatible benchmark protocols or infer 905B/GPU performance from the 700M CPU results. Existing v2 source pins remain in effect.
