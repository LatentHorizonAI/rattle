# x86-64 host leaf verification

Run `python3 -B x86/check.py` from the experiment root with GNU objdump and
the Python `z3-solver` package. To bind the fixture to the original image
again, add `--image path/to/exchange.so`. This option requires a byte-identical
file, including its build metadata.

## Evidence

The audited build is identified by the SHA-256 values in `result.json`.
In this image the section `.rattle.text` starts at virtual address and file
offset 0x9000. The following commands were used to inspect the image and check
the contiguous 176-byte extract, including the inter-function and tail padding.

```sh
sha256sum exchange.rt b02/exchange.so
objdump -h b02/exchange.so
objdump -d -M intel --start-address=0x9010 --stop-address=0x90c0 b02/exchange.so
dd if=b02/exchange.so bs=1 skip=36880 count=176 status=none | sha256sum
```

The source digest and extracted byte digest matched those read directly from
the build host. The recorded rerun used only the local hex fixture, hence
`elf_rechecked=false`. The checker decodes those bytes afresh with GNU objdump.
It enters `cta_exchange::exchange_word` at 0x9010 and
`cta_exchange::exchange_state` at 0x9060. It explores both edges of every
conditional branch and models signed and unsigned comparisons separately,
including conditional moves, zero extension from EAX and partial AL writes.

## Claim and limitations

Inputs are all triples of 64-bit register values in RDI, RSI and RDX.
For each function, two counterexample queries rule out any uncovered inputs
and any return path with the wrong RAX. Paths include all syntactic branches.
The reference functions manually transcribe the signed input guards and
result rules in `rattle/exchange.rt`. Arithmetic within the accepted guards
fits 64 signed bits. The word reference uses a modular peer index independently
of the emitted conditional move. Each of six single-byte modifications must
produce a concrete input that violates its reference function. Witnesses can
vary across solver versions.

The trust boundary includes GNU objdump, the subset interpreter, the reference
transcription and Z3. The property concerns register results at the two leaf
returns under normal execution. It excludes the entry thunks, caller, stack,
dynamic linking, memory faults, ABI compliance, compiler correctness for
other code, the CPU implementation and the GPU.
