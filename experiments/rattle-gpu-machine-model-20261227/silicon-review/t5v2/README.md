# T5v2: a stronger litmus variant of M7 T5 (sm_75, GTX 1650)

Built by the silicon review (`cc-opus55-gpu-mm-sr`, 2026-12-27). **Not run on a GPU yet.** Nothing in this
folder is evidence about silicon until a GPU run has been checked with `check_t5v2.py`. `silicon/` was not
modified: the M7 files this needs (`silicon_ref.py`, `kernels.py`, `run_gpu.py`, `check_results.py`) are
byte-identical copies, and `litmus_catalogue.json` is a copy of `shared/litmus_catalogue.json`.
`make_bundle_t5v2.py` refuses to build if any of them differs.

## Why

The M7 run `20261227T022848Z_cuda_a36477304b98_9f6d86` saw no weak outcome in any of the 15 tests. Its own
histograms show the roles rarely raced. An outcome that needs the threads' operations to interleave (SC, but
not reachable by running whole threads one after another) appeared in only:
* 3.0-5.7% of the instances of the unfenced 2-thread tests;
* 0.36% of WRC;
* 0.0096% (22 of 229,376) of IRIW.
See `../REVIEW.md`. T5v2 keeps the outcome encoding and the checker rules and changes how instances run.

| | M7 T5 | T5v2 |
|---|---|---|
| instances per launch (2-thread tests) | 3,584 (one per testing thread) | 114,688 (32 rounds x 3,584, fresh locations each round) |
| instances per test | 458,752 (128 launches) | 3,670,016 (32 launches); IRIW 1,835,008; WRC 2,359,296 |
| start alignment | per-instance counter, 4096 polls, spin inside a warp-wide BSSY/BSYNC | grid-wide arrival counter; the last warp publishes T_go = %globaltimer + 12 us; every testing warp spins on %globaltimer until T_go (all bounded) |
| skew control | none | per round class (k % 4) a programmed per-warp delay of 0..63 / 0..255 / 0..1023 cycles (or none) |
| warp make-up | testing and stress lanes share warps; mixed roles in a warp (ITS serialises them) | every testing warp runs one role for 32 instances; stress warps are separate |
| placement | roles in distinct CTAs (random) | alternates: `xcta` (distinct CTAs, %smid recorded) and `intra` (distinct warps of one CTA = same SM) |
| x-y distance | 32 words (x at +0, y at +128 B) | per launch 32, 64, 128 or 256 words (Sorensen & Donaldson 2016: weak behaviour only above a chip-specific critical distance); 32 launches cover every placement x stress x distance combination once |
| stress | random volatile RMW over 4 MB | per launch: random 4 MB RMW, targeted lines (2-16 lines, stride 128 B-1 KB, ld/st pattern), same-line stress of the unused sectors of the current x/y lines, none; pre-stress by testing warps on half the launches |
| timing | per-launch kernel time (2 of 128 launches recorded) | per role-instance: %globaltimer at release, %clock at release, cycles to first op, duration, %smid, flags |
| checker | `check_results.check_t5` | `check_t5v2.py`: same rules with check_results' own functions, plus every launch's placement regenerated against its recorded sha256, histogram sums, raw cross-checks, timeouts as WARN, strength metrics |

## Files
| file | role |
|---|---|
| `t5v2_kernels.py` | PTX of the 15 litmus kernels `t5v2_litNN` and `t5v2_gather`. No CTA barrier, no warp collective, every loop bounded. |
| `t5v2_ref.py` | Profiles, the per-launch schedule, warp-granular placement, delay hash, timing summary. |
| `run_t5v2.py` | GPU-host runner. It uses M7's `run_gpu.CudaDevice` (ctypes on libcuda) unchanged, one worker with a hard timeout, a new results folder per run, and `transfer.tar.xz`. |
| `check_t5v2.py` | geth-side checker. |
| `selftest_t5v2.py` | Shows the checker accepts a correct run and rejects 14 kinds of corruption. |
| `validate_t5v2_ptx.py` | Offline `ptxas -arch=sm_75` and SASS checks. |
| `ptx_interp_v2.py` | `silicon/ptx_interp.py` plus `%globaltimer_lo`/`%clock` (fake time) and `.maxnreg`; see `ptx_interp_v2.diff`. For harness testing only. |
| `make_bundle_t5v2.py` | Builds `bundle/t5v2_bundle_<sha12>.tar.gz`. |

## Validation done on geth (no GPU)
* `receipts/ptxas_20261227T032922Z/ptxas_receipt.json` (PTX sha256 `57be08c8036e632add0081f1c2a7970651e2dbe16478a03e82223a73a22bc49a`): all 16 kernels assemble with ptxas 12.8 (triton build) and use 14-34 registers. They have no spills, no stack, 0 barriers, and no BAR/WARPSYNC instruction. Litmus accesses are `LDG/STG.E.STRONG.GPU`. `fence.sc` gives `MEMBAR.SC.GPU`, acquire gives `CCTL.IVALL`, and release or `fence.acq_rel` give `MEMBAR.ALL.GPU`. The `%globaltimer` and `%clock` reads are present, and within each role the litmus ops keep program order.
* Interpreter runs from the extracted bundle (profile `mini`: 4 CTAs x 256 threads, 4 rounds, 8 launches covering the 8 placement x stress combinations). All 15 tests completed with no deadlock, out-of-bounds or misaligned access, or uninitialised register. `check_t5v2.py` gave PASS (with the non-silicon WARN). See `selftest_runs/bundle_test_d7b93bae577e/`. Both x-y distances of the mini profile and pre-stress on and off were exercised.
* `receipts/selftest_t5v2_bundle_d7b93bae577e.json`: 16/16 checker cases as expected. Forbidden outcome injected: FINDINGS, also via the catalogue fallback without oracles. Allowed weak outcome: PASS. Histogram, instance-count, config, placement-sha, thread-count and invalid-register tampering: FAIL. Flipped or missing raw data, or an incomplete worker: INCOMPLETE. Timeouts: WARN.
* The CUDA (ctypes) path was run against M7's stub libcuda (`selftest_runs/stub_run_d7b93bae577e/`). The PTX was accepted and the gather launch was marshalled correctly (stub log: grid 1, block 64, u32 args `64 256 128`). The stub executes no kernel, so the smoke check failed, the worker reported `error`, and the checker returned exit 3.

## Safety
* There are no CTA barriers, so no divergent barrier is possible. Every control decision of a testing warp is uniform across its lanes.
* Every wait is bounded:
  * go-word poll: at most 16,384 polls;
  * timer spin: at most 65,536 reads;
  * delay: at most 1,023 cycles, iteration cap 8,192;
  * stress: at most 32,768 iterations, and it stops early when the done flag is seen.
* Launch deadline 10 s. The worker starts no new launch after 120 s and is killed at 140 s, which destroys its context. Wrap the command in `timeout 175`.
* Expected run time is about 1.5 min: about 480 launches at roughly 0.1-0.17 s of host work each, plus JIT and packing. That is an estimate from geth timings, not yet measured on the GPU. It is hard-capped below 3 minutes.
* Device memory is at most about 250 MB (235 MB of locations at the 256-word distance). Each run writes a new folder `<root>/<run_id>/` (os.mkdir).

## GPU window: commands (GTX 1650, Vast 67907896, `/usr/bin/python3`)
`<...>` marks a value returned by the previous step. The bundle is `bundle/t5v2_bundle_d7b93bae577e.tar.gz`
(79,978 bytes, sha256 `d7b93bae577e5a03127f9dc64e9cc46ac9bdb38a0b0846f173ca0daae4d5fbe1`). Older bundles in `bundle/` are superseded.
1. geth: SG `file_export(server=geth, path=/mnt/geth-vol1/cc-gpu-machine-model-20261227/silicon-review/t5v2/bundle/t5v2_bundle_d7b93bae577e.tar.gz)` gives `<URL1>`.
2. GPU host: `mkdir -p /tmp/cc-gpu-mm-t5v2 && cd /tmp/cc-gpu-mm-t5v2 && curl -fsSL -o t5v2_d7b93bae577e.tgz '<URL1>' && echo 'd7b93bae577e5a03127f9dc64e9cc46ac9bdb38a0b0846f173ca0daae4d5fbe1  t5v2_d7b93bae577e.tgz' | sha256sum -c - && mkdir -p b_d7b93bae577e && tar xzf t5v2_d7b93bae577e.tgz -C b_d7b93bae577e && cd b_d7b93bae577e && sha256sum -c MANIFEST.sha256`
3. GPU host (check the GPU is idle): `nvidia-smi --query-gpu=name,driver_version,compute_cap,memory.used,utilization.gpu --format=csv; nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv`
4. GPU host (the run): `cd /tmp/cc-gpu-mm-t5v2/b_d7b93bae577e && nohup timeout 175 /usr/bin/python3 -I -B run_t5v2.py --root /tmp/cc-gpu-mm-t5v2/results > /tmp/cc-gpu-mm-t5v2/run_$(date -u +%Y%m%dT%H%M%SZ).log 2>&1 &`
5. GPU host (poll until a line `[t5v2] done:` appears): `tail -n 6 $(ls -t /tmp/cc-gpu-mm-t5v2/run_*.log | head -1)`. The line before it prints `<run_dir>/transfer.tar.xz`, its size and its sha256. `done: all launches completed` is the normal end.
6. Copy back: SG `file_export(instance_id=67907896, path=<run_dir>/transfer.tar.xz)` gives `<URL2>`. Then on geth: `mkdir -p /mnt/geth-vol1/cc-gpu-machine-model-20261227/silicon-review/t5v2/results && cd /mnt/geth-vol1/cc-gpu-machine-model-20261227/silicon-review/t5v2/results && curl -fsSL -o <run_id>.transfer.tar.xz '<URL2>' && sha256sum <run_id>.transfer.tar.xz`. The sha256 must equal the one from step 5.
7. Check on geth: `python3 -I -B /mnt/geth-vol1/cc-gpu-machine-model-20261227/silicon-review/t5v2/check_t5v2.py /mnt/geth-vol1/cc-gpu-machine-model-20261227/silicon-review/t5v2/results/<run_id>.transfer.tar.xz --out /mnt/geth-vol1/cc-gpu-machine-model-20261227/silicon-review/t5v2/results/<run_id>.check_report.json`
   * Exit 0: PASS.
   * Exit 1: FAIL.
   * Exit 2: FINDINGS (an observed outcome the m6 model forbids).
   * Exit 3: incomplete or integrity problem.

   The report's `litmus_table` gives per test the weak count and the `interleaved_fraction`, with breakdowns by placement, stress and delay class. `timing_by_placement_stress` gives the aligned, same-SM and overlap fractions and the skew quantiles.

Fallback if `file_export` is unavailable: the M7 README's base64 line-by-line method. The bundle is about 106 KB of base64 (18 lines of 6000 characters). The transfer is expected to be a few MB, which is too large for that method, so use `file_export` for the copy-back.

## How to read the result
* An observed outcome that m6 forbids is a FINDING about the model or the hardware.
* Allowed weak outcomes are fine whether or not they are observed.
* If no weak outcome appears again, the `interleaved_fraction` and timing sections say whether that means anything. A large interleaved fraction, aligned skews near 0 and a large overlap fraction make "0 weak" informative. Small values mean the test is still too weak to tell.
