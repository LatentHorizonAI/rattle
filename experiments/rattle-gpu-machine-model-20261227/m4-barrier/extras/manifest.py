# Writes receipts/v2/frozen_sha256.txt (the frozen files still have the sha256 values that the original README and
# receipts certify) and receipts/v2/manifest_sha256.txt (sha256 of every file the review added, caches excluded).
import hashlib, pathlib, os
M = pathlib.Path("/mnt/geth-vol1/cc-gpu-machine-model-20261227/m4-barrier")
EXPECT = {
 "GpuBarrier.antt": "d2f05d97a65eceeea12fce9858918748730fedb20371f15f89164600e28e8d1b",
 "barrier.rt": "54a4532d06b7516dd880c497954c18d643df0ade4f5f1a03b6db3315bf14a54a",
 "SpecLib.antt": "a6a0c51091626709017b4468e278d7327debf3b65fb497e7ad3e8147ff1399d0",
 "Lib.antt": "1bf218a6362d36c4f46c6d7a69db9fd6a07f463f7ce9509c79ed5b8aed5491ab",
 "crate.json": "a8da7d1a932679661f316c493ca22a8f5abe7aeecbfdd7ba4849cc5605ca32df",
 "receipts/dual_kernel.txt": "0329da9c52537aa2c6bc5794e033fe12d27f76256e08b4afb4fa9ce03d7d85fb",
 "runs/final/build_receipt.json": "8510ab94e51b88cbaf6798648800aad9bf4044cf3e46bdc3caf1e2455c678ca0",
 "runs/final/gpu_mm_barrier_proved.so": "52a879ac99c051c0b0c8a4a9124fdf2ed58941ada60a41fca7c23e9222fdc4c4",
 "receipts/mutants.json": "ba7870c2f79aa4a720375368ead1378843e88fd8bd8d737d01ab3cda1fe82318",
 "receipts/native_test.json": "1ed8534bb18285f3e63deb5e60cfcbdde1c1f0658c97b4dfb6f26037c56638cf",
 "mutants.py": "8eec2a9e8a814099ec3fc975087295182d1cd213cdaa6e6d1a5c9628f24714ab",
 "test_native.py": "0e1dd31a87d4ba1184c9ac70c9ccec913e42937d11064b281221a47809070a0c",
 "extras/exit-release/src/GpuBarrier.antt": "d2f05d97a65eceeea12fce9858918748730fedb20371f15f89164600e28e8d1b",
 "extras/exit-release-refutations/src/GpuBarrier.antt": "d2f05d97a65eceeea12fce9858918748730fedb20371f15f89164600e28e8d1b",
}
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
lines, ok = [], True
for rel, want in EXPECT.items():
    got = sha(M / rel); ok &= got == want
    lines.append(f"{got}  {rel}  {'OK' if got == want else 'CHANGED (expected ' + want + ')'}")
for d in sorted((M / "extras/exit-release-mutants").glob("m*/src/GpuBarrier.antt")):
    got = sha(d); ok &= got == EXPECT["GpuBarrier.antt"]
    lines.append(f"{got}  {d.relative_to(M)}  {'OK' if got == EXPECT['GpuBarrier.antt'] else 'DIFFERENT'}")
lines.append(f"ALL_MATCH={ok}")
(M / "receipts/v2/frozen_sha256.txt").write_text("\n".join(lines) + "\n")
skip = ("cache",)
out = []
for root in ["extras", "receipts/v2"]:
    for p in sorted((M / root).rglob("*")):
        if p.is_file() and not any(part.startswith(skip) for part in p.relative_to(M).parts) and p.name != "manifest_sha256.txt":
            out.append(f"{sha(p)}  {p.relative_to(M)}")
out.append(f"{sha(M / 'README.md')}  README.md")
(M / "receipts/v2/manifest_sha256.txt").write_text("\n".join(out) + "\n")
print("ALL_MATCH", ok, "manifest entries", len(out))
