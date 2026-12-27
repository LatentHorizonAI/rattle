# Per-block barrier circuit

This original SystemVerilog circuit models a single block of eight 32-thread warps. Each of eight exchange rounds has two barriers. The 16 successive releases use generation numbers 0 through 15. Generation 16 remains idle until synchronous reset.

The standalone `cta_barrier.sv` accepts eight complete-warp reports. The composed `lane_barrier.sv` accepts a 256-bit thread mask, collects partial arrivals and feeds the original eight-warp circuit. All reports in a cycle share one tag. Each thread must report only after its required memory actions complete. Old reports must be discarded across reset. Separate blocks need separate state. The interface assumes truthful reports and does not implement memory visibility or scheduling.

## All 256 threads

`lane_contract.sv` checks release against a flat set of all 256 threads. The invariant ties each saved warp bit to its 32 saved thread bits. It requires a proper subset of threads in active generations and an empty set at terminal generation 16. A reset edge from arbitrary bits must restore the invariant. Every other edge from a legal state must preserve it, accept exactly the fresh matching threads and newly complete warps, and advance once if and only if the entire set is present. The SAT check leaves all 256 arrival bits and all five tag bits symbolic.

Both the combined RTL and generic gate checks passed. A separate trace in `lanes.json` starts with 255 arrivals, rejects duplicates and a future tag, releases on the missing thread, ignores the stale generation and releases again on 256 fresh arrivals. All six collector mutations produced counterexamples.

## Eight-warp board

The checker in `contract.sv` derives each owed bit independently, counts occupied slots to decide release and checks the edge against `cta_barrier.sv`. Each SAT step models a rising edge in two-state synchronous logic. Step 1 has arbitrary initial state, and step 2 checks the effects of the first edge. This proves the induction base and step together.

- Reset from any raw state must clear the generation and mask and suppress both output signals.
- From any legal state, only fresh bits for the current active generation count. Old, future and duplicate reports add nothing. All accumulated bits persist until release.
- Release occurs exactly when all eight warps have arrived. It increments the generation once and clears the mask. The resulting state is legal.
- Between resets, `8 × generation + popcount(seen)` increases by exactly the number of fresh bits. Reaching 128 requires all 16 releases. A missing warp can stall progress indefinitely.

There are 4,081 legal states, comprising 255 incomplete masks for each active generation and one terminal state. The proof covers all 32 tags and 256 masks on every such edge, plus reset from all 8,192 raw states. The same contract passes after generic logic synthesis without ABC. A separate SAT witness reaches the terminal state in 17 edges including reset. Nine circuit mutations each produced a counterexample. For example, ignoring warp 7 let a faulty circuit release with only the low seven bits set.

## Reproduce

Run both checks from this directory with Python 3.10 or later and Yosys. The recorded run used Yosys 0.72 via the `yowasp-yosys` Python package.

```sh
python3 -m pip install yowasp-yosys==0.72.0.0.post1310
python3 verify.py && python3 verify_lanes.py
```

Each script prefers an installed native `yosys` when available. It fails on a proof error, missing completion trace or undetected mutant. See `receipt.json` and `lanes.json` for source hashes, SAT sizes and failing edges. Solver versions can produce different witnesses. These checks concern the reference logic under a clocked Boolean model. Timing, physical faults, compiler correctness and equivalence to a commercial GPU implementation remain outside the result.
