# SPDX-License-Identifier: Apache-2.0
import re,struct,subprocess,json,random,hashlib
from pathlib import Path
from fp32 import add,val,toword
def call(m,*args):
 b=bytes([m])+b''.join(struct.pack('>I',a) for a in args)
 r=subprocess.run(['./warp_bounds.elf'],input=b,capture_output=True)
 traces.append({'frame':b.hex(),'rc':r.returncode,'out':r.stdout.hex()});return r
def check_bytes(m,args,w):
 r=call(m,*args);assert r.returncode==0 and r.stdout==w,(args,r.stdout.hex(),w.hex())
traces=[]
lines=Path('warp_pair.disasm.txt').read_text().splitlines();matched=[]
for i,l in enumerate(lines):
 m=re.search(r'SHFL.BFLY PT, R(\d+), R(\d+), 0x([\da-f]+), 0x1f ;.*?0x([\da-f]+)',l)
 if not m:continue
 rd,rs,d,lo=int(m[1]),int(m[2]),int(m[3],16),int(m[4],16)
 hi=int(re.search(r'0x([\da-f]+)',lines[i+1])[1],16);control=hi>>40
 check_bytes(0,[rd,rs,d,control,0xffffffff,32],struct.pack('<QQ',lo,hi))
 matched.append({'rd':rd,'rs':rs,'delta':d,'control':control,'lo':hex(lo),'hi':hex(hi)})
 if (rd,rs)==(7,2):
  q=re.search(r'FADD R7, R2, R7 ;.*?0x([\da-f]+)',lines[i+2]);assert q
  fhi=int(re.search(r'0x([\da-f]+)',lines[i+3])[1],16)
  check_bytes(2,[d],struct.pack('<QQQQ',lo,hi,int(q[1],16),fhi))
assert len(matched)==9
rng=random.Random(32)
for _ in range(600):
 rd,rs=rng.randrange(255),rng.randrange(255);d=rng.randrange(32);c=rng.randrange(1<<24)
 # Independent byte fields (not arithmetic sums).
 lo=bytearray.fromhex('897f0000001f000c');lo[2]=rd;lo[3]=rs
 lo[6]=(d&7)<<5;lo[7]|=d>>3
 hi=(c<<40)|0xe0000
 check_bytes(0,[rd,rs,d,c,0xffffffff,32],bytes(lo)+struct.pack('<Q',hi))
for d in [1,2,4,8,16]:
 for lane in range(32):
  base=(lane//(2*d))*2*d;o=lane%d;s=(lane//d)%2
  check_bytes(1,[base,o,d,s],bytes([lane^d]))
  assert (lane^d)^d==lane
for a in [(7,2,1,20004,0xfffffffe,32),(7,2,1,20004,0xffffffff,31),(255,2,1,20004,0xffffffff,32),(7,255,1,20004,0xffffffff,32),(7,2,32,20004,0xffffffff,32),(7,2,1,1<<24,0xffffffff,32)]:
 r=call(0,*a);assert r.returncode==1 and r.stdout==b''
for a in [(32,0,1,0),(0,1,1,0),(0,0,0,0),(28,0,4,0),(0,0,1,2)]:
 r=call(1,*a);assert r.returncode==1 and r.stdout==b''
for d in [0,3,31,32]:
 r=call(2,d);assert r.returncode==1 and r.stdout==b''
# Independent set coverage plus exact binary32 butterflies.
numerical=[]
for i in range(64):
 x=[toword(rng.uniform(-1000,1000)) for _ in range(32)]
 if i==0:x=[0x49800000]+[0x3d000000]*30+[0xc9800000]
 a=x.copy();sets=[{j} for j in range(32)]
 for d in (1,2,4,8,16):
  b=[];ss=[]
  for lane in range(32):
   partner=lane^d
   assert not sets[lane]&sets[partner]
   ss.append(sets[lane]|sets[partner]);b.append(add(a[lane],a[partner]))
  a,sets=b,ss
 assert all(s==set(range(32)) for s in sets)
 assert len(set(a))==1
 exact=float(sum(map(val,x)));actual=float(val(a[0]))
 numerical.append({'id':i,'inputs':[f'{w:08x}' for w in x],'output':f'{a[0]:08x}','exact_sum':exact,'absolute_error':abs(actual-exact)})
data=json.dumps(traces,separators=(',',':')).encode();Path('native_frames.json').write_bytes(data)
Path('numeric_rows.json').write_text(json.dumps(numerical,separators=(',',':')))
print(json.dumps({'actual_external_frames':len(traces),'valid':sum(t['rc']==0 for t in traces),'mismatches':0,'assembler_shuffle_witnesses':matched,'two_instruction_subgraphs':5,'numeric_rows':len(numerical),'numeric_additions':len(numerical)*32*5,'max_absolute_error':max(r['absolute_error'] for r in numerical),'raw_sha256':hashlib.sha256(data).hexdigest()},indent=2))

