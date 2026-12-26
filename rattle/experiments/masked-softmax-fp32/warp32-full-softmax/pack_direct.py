# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
import hashlib,subprocess,sys
D=Path(sys.argv[1]).resolve();h=lambda b:hashlib.sha256(b).hexdigest()
sc=bytearray.fromhex((D/'zero_text_scaffold.hex').read_text())
assert len(sc)==3368 and h(sc)=='707c4c692cce9dbca4100d06e2391d8848d7dee63b085f1199820c393db30b34'
assert sc[1664:2432]==bytes(768)
exe=D/'warp_direct.elf';assert h(exe.read_bytes())=='331d244b4f2bb170921e17d4feb7435c02b82f7cfe50d90aac772d5bc3601089'
r=subprocess.run([str(exe)],input=b'\0',capture_output=True,check=True,timeout=2)
assert not r.stderr and len(r.stdout)==768 and h(r.stdout)=='0bbe2112de6dfe7a23bcbac7a0bcb0511757ae5d0f8427299ac2f671fe2c1b1b'
sc[1664:2432]=r.stdout
assert h(sc)=='173a24ffa7c0a4be7fe283300da58b315b43bd48d370a77f1eaefbaa81d428d9'
(D/'direct_candidate.cubin').write_bytes(sc);print(h(sc))

