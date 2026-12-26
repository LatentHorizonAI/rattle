#!/usr/bin/env python3
# Independent Python arbitrary-size integers, no limb algorithm replay.
import hashlib,json,pathlib,random,struct,subprocess
M=(1<<128)-1;B=1<<16;R=random.Random(12816)
frames=[];seen=set();stats={'add':0,'subtract':0,'multiply':0,'accepted':0,'overflow_rejected':0,'malformed_rejected':0,'carry_edges':0,'borrow_edges':0,'cancellation':0,'multiplication_edges':0,'max_magnitude':0,'zero_results':0}
def integer(x):
 assert abs(x)<=M
 return bytes([int(x<0)])+b''.join(struct.pack('>H',(abs(x)>>(16*i))&65535) for i in range(8))
def frame(op,a,b):return bytes([op])+integer(a)+integer(b)
def expected(op,a,b):
 z=a+b if op==1 else a-b if op==2 else a*b
 return b'\1'+integer(z) if abs(z)<=M else b'\0'
def query(raw,out,label,op=None,a=None,b=None):
 if raw in seen:return
 seen.add(raw);r=subprocess.run(['./limb128.elf'],input=raw,capture_output=True,timeout=2)
 assert r.returncode==0 and r.stdout==out and not r.stderr,(label,raw.hex(),out.hex(),r.returncode,r.stdout.hex(),r.stderr)
 frames.append([label,raw.hex(),out.hex(),r.stdout.hex()])
 if op is None:stats['malformed_rejected']+=1;return
 stats[{1:'add',2:'subtract',3:'multiply'}[op]]+=1
 if out==b'\0':stats['overflow_rejected']+=1
 else:
  stats['accepted']+=1;stats['zero_results']+=out==b'\1'+integer(0)
 stats['max_magnitude']+=abs(a)==M or abs(b)==M
 if label in ['carry_edges','borrow_edges','cancellation','multiplication_edges']:stats[label]+=1
def test(op,a,b,label='random'):query(frame(op,a,b),expected(op,a,b),label,op,a,b)
# Cross all extreme signs/limb positions and maximum values.
edges={0,1,-1,M,-M,M-1,1-M,1<<127,-(1<<127),(1<<64)-1,-((1<<64)-1)}
for k in range(1,8):
 for z in [1<<(16*k),(1<<(16*k))-1,(1<<(16*k))+1]:edges|={z,-z}
edges=sorted(edges)
for a in edges:
 for b in edges:
  for op in [1,2,3]:test(op,a,b,'edge-grid')
# Carry and borrow across every possible number of limbs, all signs, exact cancellation.
for k in range(1,9):
 a=(1<<(16*k))-1
 for s in [-1,1]:
  test(1,s*a,s,'carry_edges');test(2,s*a,-s,'carry_edges')
  if k<8:test(2,s*(a+1),s,'borrow_edges');test(1,s*(a+1),-s,'borrow_edges')
  test(1,s*a,-s*a,'cancellation');test(2,s*a,s*a,'cancellation')
# Multiplication near exact 128-bit overflow boundary; all carries.
for k in range(1,128):
 a=(1<<k)-1;b=M//a
 for s in [-1,1]:
  test(3,s*a,b,'multiplication_edges')
  if b<M:test(3,s*a,b+1,'multiplication_edges')
# Dense mixed bit widths and maximal carry/overflow.
for _ in range(1000):
 a=R.getrandbits(R.randrange(129));b=R.getrandbits(R.randrange(129))
 if R.randrange(2):a=-a
 if R.randrange(2):b=-b
 for op in [1,2,3]:test(op,a,b)
# Canonical sign rejection and exact wire length.
f=frame(1,1,-2)
for i in range(len(f)):query(f[:i],b'\0','truncated')
for raw in [f+b'\0',b'\0'+f[1:],b'\4'+f[1:],f[:1]+b'\2'+f[2:],f[:18]+b'\2'+f[19:],b'\1\1'+b'\0'*16+integer(1),b'\1'+integer(1)+b'\1'+b'\0'*16]:
 query(raw,b'\0','malformed')
data=json.dumps(frames,separators=(',',':')).encode();pathlib.Path('frames.json').write_bytes(data)
print(json.dumps({**stats,'frames':len(frames),'mismatches':0,'magnitude_bits':128,'limbs':8,'radix':B,'frames_sha256':hashlib.sha256(data).hexdigest(),'elf_sha256':hashlib.sha256(pathlib.Path('limb128.elf').read_bytes()).hexdigest()},indent=2))
