# Shared memory exchange on a GeForce RTX 2060

Two single-launch tests ran on the same Windows GPU with driver 610.88 on 27 December 2026 UTC. The standard-library Python runner passed PTX directly to the CUDA driver for JIT compilation. Both launches used 64 thread blocks with 256 threads each. Each thread produced eight output words. The second launch used a distinct, instrumented kernel.

| Run | Correct words | Unchanged guard words | SM observations |
| --- | ---:| ---:| --- |
| Baseline | 131,072 / 131,072 | 128 / 128 | No sampling |
| Instrumented | 131,072 / 131,072 | 192 / 192 | IDs 0 through 29 |

Each epoch writes one distinct shared word per thread, synchronises the thread block with `bar.sync 0`, reads the slot 33 threads ahead modulo 256 and stores that value to the output. A second block barrier precedes reuse. The host oracle maps each producer to its consumer by subtracting 33 modulo 256. Output matches are for one unique set of expected words repeated across both runs. The baseline runner also altered three payload words and two guard words on a private host copy and detected all five changes.

The diagnostic kernel adds a read of `%smid` and a separate global store per output. Four SM IDs appeared 6,144 times each and 26 appeared 4,096 times each. The SM count reported by the driver was 30. These samples describe the instant of the diagnostic read. They cannot establish uninterrupted residency, simultaneous operation, baseline scheduling, coverage of all units within an SM, or correctness under other schedules. See the [PTX ISA reference on SM identifiers](https://docs.nvidia.com/cuda/parallel-thread-execution/index.html#special-registers-smid).

## Reproduction

Run these commands from this directory using 64-bit little-endian Python 3.8 or later. The first two commands work offline.

```sh
python -B verify_receipts.py
python -B check_device.py --cpu
```

On an idle CUDA device 0 with compute capability 7.5 or higher and a driver supporting PTX 7.0, run each once.

```sh
python -B check_device.py --device
python -B probe_smid.py
```

The two JSON receipts preserve stdout with prelaunch readings from nvidia-smi and the process exit code added. They exclude private host metadata. Payload hashes cover only the little-endian output words. PTX hashes cover the exact bytes passed to the JIT, excluding the C string terminator. The instrumented histogram can change on another launch. The offline validator checks these stored reports against the PTX, expected payload and observed device configuration. It cannot authenticate the records, recover the actual JIT machine code or verify the GPU implementation.
