# SPDX-License-Identifier: Apache-2.0
# Pack Rattle-generated text into an independently recorded zero-text ELF scaffold.
# No ptxas/nvdisasm or executable reference text is needed at runtime.
import pathlib,subprocess,hashlib,sys
D=pathlib.Path(sys.argv[1]).resolve();scaffold=bytearray.fromhex((D/'zero_text_scaffold.hex').read_text())
h=lambda b:hashlib.sha256(b).hexdigest()
assert len(scaffold)==2984 and h(scaffold)=='5dbb2c7e562d04bb5e0c53297e9dcc548ad18e7def96843637e5e039aa7d52e5'
assert scaffold[1536:2048]==bytes(512)
exe=D/'fixed2_direct.elf';assert h(exe.read_bytes())=='eef36229c35d1ea27a4dfdb70658a7b3085632b4aad7d02608ec9321b8408e6c'
p=subprocess.run([str(exe)],input=b'\x00',capture_output=True,timeout=2,check=True);assert not p.stderr
text=p.stdout
assert len(text)==512 and h(text)=='964f4952a0e96a1834fb29edf353e80d14735092b35f5838199bfdaeb4af4096'
scaffold[1536:2048]=text
assert h(scaffold)=='c196755fa9da9fcce7728bc8953e014b4bd4b0dddf15f10f18d3e56f21b32f29'
(D/'fixed2_direct.cubin').write_bytes(scaffold)
print(h(scaffold))
