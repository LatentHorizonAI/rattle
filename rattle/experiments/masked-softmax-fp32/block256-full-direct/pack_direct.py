# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
import hashlib,subprocess,sys
D=Path(sys.argv[1]).resolve();h=lambda b:hashlib.sha256(b).hexdigest()
sc=bytearray.fromhex((D/'zero_text_scaffold.hex').read_text())
assert len(sc)==4256 and h(sc)=='9fb75f342133a74d1c4d1f18f73e089022926cd8fca4b00a9adfd9c8c8d76a13'
assert sc[1792:3200]==bytes(1408)
exe=D/'block_direct.elf';assert h(exe.read_bytes())=='2ca9542e4328e7d51368fb2053c926711b8535ef5dca9da150eaf5b5dea4a118'
r=subprocess.run([str(exe)],input=b'\0',capture_output=True,check=True,timeout=2)
assert not r.stderr and len(r.stdout)==1408 and h(r.stdout)=='b75bf73f5b3f1a4d6c3c68b48641c63033553fe7211de9c64945a2cc5f027be8'
sc[1792:3200]=r.stdout
assert h(sc)=='408e3117afe993325eb9f1397751607fed7db50eea4d50b7b37fb8be97406a36'
(D/'direct_candidate.cubin').write_bytes(sc);print(h(sc))

