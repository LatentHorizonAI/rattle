import json,os,random,struct,subprocess,time
from pathlib import Path
exe=Path(__file__).resolve().parent/'native'/'main.elf'
rng=random.Random(8192); counts={}; h=__import__('hashlib').sha256(); start=time.monotonic()
def check(mode,a,b,c,d,want,kind):
    frame=bytes([mode])+struct.pack('>IIII',a,b,c,d)
    r=subprocess.run([str(exe)],input=frame,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=2)
    expected=struct.pack('<I',want) if want is not None else b''
    assert r.returncode==(0 if want is not None else 1) and r.stdout==expected,(kind,frame.hex(),r.returncode,r.stdout.hex(),expected.hex())
    h.update(frame+bytes([r.returncode])+r.stdout);counts[kind]=counts.get(kind,0)+1
for t in range(2):
 for g in range(4):
  for l in range(256):
   for k in range(4):check(0,t,g,l,k,(((t*4+g)*256+l)*4+k),'encode')
ix=sorted(set([0,1,3,4,1023,1024,4095,4096,4097,8190,8191]+[rng.randrange(8192) for _ in range(512)]))
for i in ix:
 vals=(i//4096,i%4096//1024,i%1024//4,i%4)
 for k,x in enumerate(vals):check(1,i,k,0,0,x,'decode')
for n in [0,1,3,4,5,4095,4096,4097,4100,8191,8192]+[rng.randrange(8193) for _ in range(128)]:
 for v in sorted(set([0,n//4,max(0,n//4-1),min(2048,n//4+1),2048])):
  check(2,n,v,0,0,int(4*v+3<n),'full')
  for k in range(4):check(3,n,v,k,0,int(4*v+k<n),'scalar')
for n in [0,4095,4096,4097,4100,8191,8192,8193,0xffffffff]+[rng.randrange(9000) for _ in range(128)]:
 for stride in sorted(set([0,n,(n+3)//4*4 if n<0xfffffffc else n,8192])):
  for a in [0,1]:
   check(4,n,stride,a,0,int(4096<n<=8192 and n%4==0 and n<=stride and stride%4==0 and a==1),'dispatch')
for case in [(0,2,0,0,0),(0,0,4,0,0),(0,0,0,256,0),(0,0,0,0,4),(1,8192,0,0,0),(1,0,4,0,0),(1,0,0,1,0),(2,8193,0,0,0),(2,0,2049,0,0),(3,0,0,4,0),(4,8192,8192,2,0),(255,0,0,0,0)]:
 check(*case,None,'malformed')
frame=bytes([0])+struct.pack('>IIII',0,0,0,0)
for bad in [frame[:i] for i in range(17)]+[frame+b'X']:
 r=subprocess.run([str(exe)],input=bad,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=2);assert r.returncode==1 and r.stdout==b''
 h.update(bad+bytes([r.returncode]));counts['malformed']=counts.get('malformed',0)+1
result={'counts':counts,'frames':sum(counts.values()),'transcript_sha256':h.hexdigest(),'elapsed_seconds':time.monotonic()-start,'scope':'actual native bounded geometry/dispatch only, not GPU softmax or benchmark'}
print(json.dumps(result,indent=2))

