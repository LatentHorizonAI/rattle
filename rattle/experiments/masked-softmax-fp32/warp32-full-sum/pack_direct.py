# SPDX-License-Identifier: Apache-2.0
# Standalone metadata-only wrapper, no ptxas or reference executable text.
from pathlib import Path
import hashlib,subprocess,sys
D=Path(sys.argv[1]).resolve();h=lambda b:hashlib.sha256(b).hexdigest()
sc=bytearray.fromhex((D/'zero_text_scaffold.hex').read_text())
assert len(sc)==2856 and h(sc)=='e5ee519f04b920db2cb28cce852f72b9b2ee6f95aeda9311599b7bfb63f63567'
assert sc[1536:1920]==bytes(384)
exe=D/'warp_direct.elf';assert h(exe.read_bytes())=='29d10f1e205f337e30cb21bfb30e512d1b0b053a2e2d0edebcf3e6384828740e'
r=subprocess.run([str(exe)],input=b'\0',capture_output=True,check=True,timeout=2)
assert not r.stderr and len(r.stdout)==384 and h(r.stdout)=='86f225bb27f34e8b9d07c2ba25631c0f034f22b262a4e9587ac39550bbaaeee6'
sc[1536:1920]=r.stdout
assert h(sc)=='2b65b10178cde62372b56c70c4b5744fe90c7a79b4ced07ef59f92949649255b'
(D/'direct_candidate.cubin').write_bytes(sc);print(h(sc))

