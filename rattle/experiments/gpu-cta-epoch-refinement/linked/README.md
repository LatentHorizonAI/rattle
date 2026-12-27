# Linked launch and SASS provenance

This was a third, separate launch on the idle GeForce RTX 2060. Driver 610.88 linked the baseline PTX via `cuLinkCreate`, `cuLinkAddData` and `cuLinkComplete`. The runner hashed a copy of the resulting ELF, extracted its executable section and passed the original image pointer directly to `cuModuleLoadData` before destroying the link state. It launched `exchange` once. All 131,072 output words matched the reference and all 128 guard words stayed intact. This identifies the image submitted to the module loader for this launch. The earlier two PTX launches used a different loading route.

| Item | Bytes | SHA-256 |
|---|---:|---|
| Linked cubin | 4,384 | `5c1cc6e52e0eba5d7856acfdf627ce49231a02e897c8dd6f37c9f8344aaef15f` |
| .text.exchange | 1,152 | `1de3502d29e5812c327dae492798eb302807c813cefc662d954de23361076162` |
| nvdisasm stdout, LF | 17,140 | `71326abfdf707b6faa5924d67da2d2f9ab7ad4ed0b28f7bc530d8088d36648a4` |

The launch used Python 3 on Windows with the baseline definitions supplied inline. The standalone runner imports the same definitions from the adjacent silicon directory. The JSON combines the emitted results, prelaunch nvidia-smi readings and the exit code. A compressed copy of the image was transferred to the Linux disassembly host and its full SHA-256 was checked before invoking `nvdisasm -c -hex` from CUDA 12.8 V12.8.55. The tool warned that converting between standard and old ELF formats was unsupported, switched to standard format and disabled dataflow analysis. The listing preserves stdout, including hexadecimal encodings. Reconstructing all 72 instruction slots from those encodings reproduced the recorded section digest. The slots include control flow and padding after EXIT.

The file `exchange.cubin.hex` contains the complete image exported by this launch, represented as 137 lines of 32 bytes each. Run `python -B verify_listing.py` from this directory to check the decoded image against its recorded SHA-256. The script parses the CUDA ELF header and section table, extracts the unique executable `.text.exchange` section and compares every byte with the instruction encodings in the disassembly. It also checks the listing digest, static memory and barrier order, PTX identity and output receipt.

To obtain a fresh result on an idle compatible device, run `python -B run_linked.py --export`. The second output line contains the zlib-compressed cubin in base64 after the space. JIT output can vary by driver and target. No device instruction memory readback or hardware attestation was performed.
