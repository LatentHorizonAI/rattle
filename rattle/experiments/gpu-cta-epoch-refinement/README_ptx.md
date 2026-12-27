# Symbolic audit of the exchange kernel

Run `python3 -B ptx_audit.py` from this directory with Python 3 and the
`z3-solver` Python package. This offline check needs no GPU. Use
`--receipt PATH` to check a different baseline device receipt.

The checker reads the PTX byte literal in `silicon/check_device.py` via
Python's AST without executing the launcher. It requires the exact entry,
declarations, instruction sequence, barriers and loop structure. It decodes
operands and symbolically executes the actual arithmetic, register accesses
and branch predicate using fixed-width bit vectors. A separate pinned SHA-256
check restricts the result to the baseline PTX. The instrumented SM-ID probe
is outside this audit.

## Assumptions

- Launch a one-dimensional grid of 64 blocks, each with 256 threads and
  32-thread warps. Use the declared shared array in each block and one
  contiguous global payload. The shared and global bases must be four-byte
  aligned and admit their complete 1,024-byte and 524,288-byte ranges within
  their respective 32-bit and 64-bit address spaces.
- The subset interpreter implements the integer and control operations of
  [NVIDIA PTX ISA](https://docs.nvidia.com/cuda/parallel-thread-execution/),
  including low-half multiply-add, wide unsigned multiplication and
  unsigned comparison. PTX special registers, parameter passing, valid
  allocations, execution of instructions as specified and progress past
  barriers are external assumptions.

## Claims checked

For epoch `e`, block `b`, thread `t`, let `i = 256 * (64 * e + b) + t` and
`q = (t + 33) mod 256`. The shared write puts `i` in slot `t`. The shared read
addresses slot `q` in a different warp's portion of the array. The global
write to word `i` carries exactly this read's value. Each load is a **fresh
unconstrained word**. A separate memory-ordering argument is needed to
conclude it observes the current epoch's write by thread `q`.

There are 34 counterexample queries. The checker verifies the branch,
shared write, shared read and global write in each of eight iterations,
plus uniqueness of the shared producer and injectivity of global byte
addresses. Address checks include alignment and the final byte of each
word. The only backedge is taken in iterations 0 through 6 for all launched
threads. Each iteration has two unconditional `bar.sync 0` instructions,
with no early exit. These checks concern the sequence of barrier requests,
not the implementation of barrier release or scheduler fairness.

A satisfiable launch domain is required. Each counterexample query must
return unsatisfiable. The 12 negative controls bypass the SHA-256 pin.
Four changes violate the supported syntax or fixed launch contract and
eight produce semantic counterexamples. Rejection of a different barrier
ID means it differs from this contract, without implying all such programs
are unsafe.

The audit compares recorded launch fields and the PTX digest against
`silicon/rtx2060.json`. It regenerates the expected payload digest assuming
current-epoch visibility, checks both recorded digests and requires zero
reported payload and guard errors. This checks receipt consistency. It
cannot authenticate the measurement or prove the launcher, JIT compiler,
native instructions, GPU design, Python interpreter or Z3 implementation.
