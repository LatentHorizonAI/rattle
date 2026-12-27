from fractions import Fraction as F
from pathlib import Path
import random,subprocess,sys,json,hashlib
D=Path(__file__).resolve().parent
M=(1<<128)-1
rng=random.Random(261227)
def mag(n):return bytes([int(n<0)])+b''.join(((abs(n)>>(16*i))&65535).to_bytes(2,'big') for i in range(8))
def rat(a,b=None):
 if b is None:a,b=a.numerator,a.denominator
 return mag(a)+mag(b)
def frame(k,p,q):return k.to_bytes(8,'big')+b''.join(rat(x) for x in p+q)
def recurrence(k,p,q):
 if q[0]==0:raise ZeroDivisionError
 out=[]
 for i in range(k+1):
  z=p[i] if i<3 else F(0)
  for j in range(1,min(i,2)+1):z-=q[j]*out[i-j]
  out.append(z/q[0])
 return out[-1]
def linear(k,p,r): # Q=1-r*x
 return sum((p[j]*r**(k-j) for j in range(min(k,2)+1)),F(0))
def period(k,p,r): # Q=1-r*x^2
 return sum((p[j]*r**((k-j)//2) for j in range(min(k,2)+1) if (k-j)%2==0),F(0))
def repeated(k,p,r): # Q=(1-r*x)^2
 return sum((p[j]*(k-j+1)*r**(k-j) for j in range(min(k,2)+1)),F(0))
def encode(x):return b'\x01'+rat(x)
cases={}
def add(tag,k,p,q,x=None,force=False):
 p=tuple(map(F,p));q=tuple(map(F,q));f=frame(k,p,q)
 if x is None:
  if k>1000:raise ValueError('huge needs closed form')
  x=recurrence(k,p,q)
 cases.setdefault(f,(tag,x,force))
for k in [0,1,2,3,4,7,8,15,16,31,32,63,64,127,128,255,256,(1<<32)-1,1<<32,(1<<63)-1,1<<63,(1<<64)-1]:
 for r in [-1,0,1]:
  for p in [(F(3,7),F(-2,5),F(1,3)),(F(1),F(0),F(0)),(F(-2),F(2),F(0))]:
   for typ,q,f in [('linear',(1,-r,0),linear),('periodic',(1,0,-r),period),('repeated',(1,-2*r,r*r),repeated)]:
    add(typ,k,p,q,f(k,p,r),True)
for i in range(220):
 p=tuple(F(rng.randrange(-6,7),rng.randrange(1,8)) for _ in range(3))
 q=(F(rng.choice([-3,-2,-1,1,2,3]),rng.randrange(1,5)),F(rng.randrange(-4,5),rng.randrange(1,5)),F(rng.randrange(-4,5),rng.randrange(1,5)))
 k=rng.randrange(0,18)
 add('random-recurrence',k,p,q)
for k in [0,1,2,3,7,16,31]:
 for a,b in [(M,1),(M,M-1),(1,M),(-M,1),(2**127,1)]:
  p=(F(a,b),F(0),F(0));q=(F(1),F(0),F(0))
  add('boundary',k,p,q,F(a,b) if k==0 else F(0),True)
# Exact final zero despite sufficient intermediate growth to overflow; rejection is allowed and tracked.
for k in [127,128,129,255,256,511,512,(1<<64)-1]:
 for r in [2,3,-2]:
  p=(F(1),F(-r),F(0));q=p
  add('cancellation-fit',k,p,q,F(0))
# Negative Q0 / reducible raw frame: scaled P and Q represents same rational.
for k in [0,1,7,31,255,(1<<64)-1]:
 for t in [F(-3,7),F(7,5)]:
  p=(t,F(0),F(0));q=(t,-t,F(0));add('scaled-q0',k,p,q,F(1),True)
# Invalid zero constant or denominator, canonical input and shape.
good=frame(2,(F(1),F(0),F(0)),(F(1),F(-1),F(0)))
for i in range(len(good)):cases.setdefault(good[:i],('truncated',None,False))
for off,b in [(8,2),(25,1),(59,1),(110,2)]:
 bad=good[:off]+bytes([b])+good[off+1:]
 if bad!=good:cases[bad]=('invalid-sign',None,False)
cases[good+b'\x00']=('trailing',None,False)
cases[frame(0,(F(1),F(0),F(0)),(F(0),F(1),F(0)))]=('zero-q0',None,False)
# denominator of q2 (last number) zero, even unused at coefficient 0.
bad=good[:-17]+mag(0);cases[bad]=('zero-den',None,False)
# p1 negative zero
bad=good[:42]+b'\x01'+good[43:];cases[bad]=('negative-zero',None,False)
exe=Path(sys.argv[1]) if len(sys.argv)>1 else D/'bostan_rat.elf'
records=[];stats={};errors=[];reject_fit=0;required=0;maxk=0
for f,(tag,want,force) in cases.items():
 p=subprocess.run([exe],input=f,capture_output=True,timeout=5);got=p.stdout
 valid=want is not None;fits=valid and abs(want.numerator)<=M and want.denominator<=M
 if force:required+=1
 accepted=got[:1]==b'\x01'
 if p.returncode or (accepted and (not fits or got!=encode(want))) or (not accepted and got!=b'\x00') or (force and not accepted):
  errors.append((tag,f.hex(),str(want),got.hex(),p.returncode))
 if fits and not accepted:reject_fit+=1
 if accepted:maxk=max(maxk,int.from_bytes(f[:8],'big'))
 st=stats.setdefault(tag,dict(total=0,accepted=0,rejected=0,fit_rejected=0))
 st['total']+=1;st['accepted']+=int(accepted);st['rejected']+=int(not accepted);st['fit_rejected']+=int(fits and not accepted)
 records.append({'tag':tag,'frame':f.hex(),'expected':None if want is None else str(want),'observed':got.hex(),'rc':p.returncode,'required_accept':force,'final_fits':fits})
 if len(errors)>10:break
raw=json.dumps(records,separators=(',',':')).encode()
(D/'frames.json').write_bytes(raw)
d={'count':len(records),'classes':stats,'required_accept':required,'final_fit_rejected':reject_fit,'max_accepted_index':maxk,'errors':errors,'frames_sha256':hashlib.sha256(raw).hexdigest(),'elf_sha256':hashlib.sha256(exe.read_bytes()).hexdigest()}
(D/'oracle.json').write_text(json.dumps(d,indent=2)+'\n');print(json.dumps(d));assert not errors

