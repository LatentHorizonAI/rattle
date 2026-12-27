"""Independent CPU oracle. Synthetic records are NOT GPU captures."""
import json,random,subprocess,struct,hashlib
from pathlib import Path
D=Path(__file__).resolve().parent
E=D/'sfu_admission.elf'
A=json.loads((D/'published-report-data.json').read_text())['sfu_silicon_characterization']
T=[int(x[i:i+8],16) for x in ('7388cce78a21b41455792679b549ceb1cffe4f5fe08fa2b346ffb342532b4a7e','902a08870be7b10292546c627d1d4cd497439921816d8d8adeb15ce09e5102ce') for i in range(0,64,8)]
Z=[0]*16;M=0xffffffff
rng=random.Random(261227)
specials={int(s['in_hex'],16):tuple(int(s[k],16)for k in ('ex2_hex','rcp_approx_hex','rcp_rn_hex')) for s in A['specials']}
def f(w):return struct.unpack('>f',w.to_bytes(4,'big'))[0]
def cls(w):
 a=f(w)
 import math
 if math.isnan(a):return 4
 if math.isinf(a):return 3
 if a==0:return 0
 return 1 if abs(a)<2**-126 else 2
def ref(v):
 if len(v)!=24:return 0
 mode,scope,arch,ftz,x,g,r,u,*tag=v
 if arch!=75 or ftz!=1:return 0
 if scope==1 and tag==Z:
  if mode==7:return 6 if cls(x)==g and r==u==0 else 0
  if mode==3:return 2 if -150<=f(x)<-126 and g==0 and 0<=f(r)<2**-126 and not r>>31 and u==r else 0
  if not (g>>31==r>>31==0 and cls(g)==cls(r)==2 and abs(g-r)==u):return 0
  if mode==1:
   if not(-126<=f(x)<=0 and f(r)<=1 and u<=2):return 0
   if f(x)==0 and (f(g)!=1 or f(r)!=1):return 0
   return 1
  if mode==2:return 1 if 1<=f(x)<=4096 and 1/4096<=f(r)<=1 and u<=1 else 0
 if scope==2 and tag==T:
  if mode==4:return 3 if specials.get(x)==(g,r,u) else 0
  if mode==5:return 4 if (x,g,r,u) in [(1,524288,2,0),(2,524288,1,0),(3,131072,131071,0)] else 0
 if scope==3 and tag==Z and mode==6 and x in (1,2,3) and g==r==u==0:return 5
 return 0
cases={}
def frame(v):return b''.join(struct.pack('>I',x) for x in v)
def add(tag,mode,scope,x,g,r,u,provenance=Z,arch=75,ftz=1):
 v=[mode,scope,arch,ftz,x,g,r,u,*provenance];b=frame(v)
 cases.setdefault(b,(tag,ref(v)))
# Real report tuples only; adversarial changes are synthetic control rows.
for x,(g,r,u) in specials.items():
 add('published-special',4,2,x,g,r,u,T)
 for j in range(3):
  w=[g,r,u];w[j]^=1;add('special-mutation',4,2,x,*w,T)
 for j in range(16):
  a=T.copy();a[j]^=1;add('provenance-mutation',4,2,x,g,r,u,a)
 add('special-universal',4,4,x,g,r,u,T)
for x,g,r,u in [(1,524288,2,0),(2,524288,1,0),(3,131072,131071,0)]:
 add('published-aggregate',5,2,x,g,r,u,T)
 for j in range(4):
  w=[x,g,r,u];w[j]^=1;add('aggregate-mutant',5,2,*w,T)
 add('sample-to-universal',5,4,x,g,r,u,T)
 add('sample-to-vendor',5,3,x,g,r,u,T)
for x in (1,2,3,4):
 add('vendor-conditional',6,3,x,0,0,0)
 add('vendor-as-universal',6,4,x,0,0,0)
# independent floating point decoded classification.
for x in [0,1,0x007fffff,0x00800000,0x7f7fffff,0x7f800000,0x7f800001,0x7fffffff,0x80000000,0x80000001,0xff800000,0xffc00000]+[rng.getrandbits(32) for _ in range(1800)]:
 add('class',7,1,x,cls(x),0,0)
 add('wrong-class',7,1,x,(cls(x)+1)%5,0,0)
# synthetic numerical witnesses, deliberately not claims about observed silicon.
for _ in range(1400):
 mode=rng.choice([1,2]);x=rng.randint(0x80000001,0xc2fc0000) if mode==1 else rng.randint(0x3f800000,0x45800000)
 r=rng.randint(0x00800000 if mode==1 else 0x39800000,0x3f800000)
 delta=rng.choice([-3,-2,-1,0,1,2,3]);g=max(0,min(M,r+delta));u=abs(g-r)
 add('synthetic-ulp',mode,1,x,g,r,u)
 add('wrong-ulp',mode,1,x,g,r,u^1)
 if _%20==0:
  add('not-raw-observation',mode,2,x,g,r,u,T)
  add('universal-promotion',mode,4,x,g,r,u)
for x in [0,0x80000000,0x00000001,0x80000001,0xc2fbffff,0xc2fc0000,0xc2fc0001,0xc315ffff,0xc3160000,0xc3160001,0x7f800000,0xff800000,0x7fc00000]:
 for g,r in [(0,0),(1,1),(0x00800000,0x00800000),(0x3f800000,0x3f800000),(0,0x007fffff),(0x80000000,0),(0x00800000,0x007fffff)]:
  for m in [1,2,3]:
   add('boundary',m,1,x,g,r,abs(g-r))
for x in [0x3f7fffff,0x3f800000,0x3f800001,0x457fffff,0x45800000,0x45800001]:
 add('rcp-boundary',2,1,x,0x39800000,0x39800000,0)
for _ in range(200):
 x=rng.randint(0xc2fc0001,0xc3160000);r=rng.randint(0,0x007fffff)
 add('cliff',3,1,x,0,r,r)
 add('wrong-ftz',3,1,x,1,r,r)
# explicit unsupported target, ftz, and tag.
for arch,ftz in [(0,1),(86,1),(75,0),(75,2)]:
 add('wrong-target-ftz',1,1,0,0x3f800000,0x3f800000,0,Z,arch,ftz)
good=frame([1,1,75,1,0,0x3f800000,0x3f800000,0,*Z])
for i in range(len(good)):cases[good[:i]]=('truncated',0)
cases[good+b'\x00']=('trailing',0)
records=[];counts={};bad=[]
for b,(tag,want) in cases.items():
 p=subprocess.run([E],input=b,capture_output=True,timeout=3)
 got=p.stdout
 if p.returncode or got!=bytes([want]):bad.append((tag,b.hex(),want,got.hex(),p.returncode))
 st=counts.setdefault(tag,{'count':0,'accepted':0});st['count']+=1;st['accepted']+=int(want!=0)
 records.append({'tag':tag,'frame':b.hex(),'want':want,'got':got.hex(),'rc':p.returncode})
 if len(bad)>10:break
raw=json.dumps(records,separators=(',',':')).encode();(D/'frames.json').write_bytes(raw)
d={'count':len(records),'classes':counts,'mismatches':bad,'frame_sha256':hashlib.sha256(raw).hexdigest(),'elf_sha256':hashlib.sha256(E.read_bytes()).hexdigest(),'new_gpu_measurements':0}
(D/'oracle.json').write_text(json.dumps(d,indent=2)+'\n');print(json.dumps(d));assert not bad

