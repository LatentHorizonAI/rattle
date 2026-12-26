import pathlib,subprocess,hashlib,json,sys
elf=pathlib.Path(sys.argv[1]).resolve()
def enc(x):
 d=bytes(int(c) for c in str(x));return b'\x00'+len(d).to_bytes(2,'big')+d
raw=[]
for q0 in range(1,257):
 f=b'\x01'+(1).to_bytes(8,'big')+b''.join(enc(x) for x in (0,1,0,q0,0,0))
 e=b'\x01'+pow(q0,-1,257).to_bytes(2,'big')
 p=subprocess.run([str(elf)],input=f,capture_output=True,timeout=2)
 assert p.returncode==0 and p.stdout==e and not p.stderr
 raw.append([f.hex(),e.hex(),p.stdout.hex()])
b=json.dumps(raw,separators=(',',':')).encode()
pathlib.Path('release/square_frames.json').write_bytes(b)
out={'actual_frames':256,'nonzero_q0_one_halving':256,'mismatches':0,'frames_sha256':hashlib.sha256(b).hexdigest(),'elf_sha256':hashlib.sha256(elf.read_bytes()).hexdigest()}
pathlib.Path('release/square_oracle.json').write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(out))
