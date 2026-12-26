import sys,random,subprocess,json,hashlib,math
from fractions import Fraction as F
from pathlib import Path
D=Path(__file__).resolve().parent
M=(1<<128)-1
rng=random.Random(261226)
def mag(n):return bytes([int(n<0)])+b''.join(((abs(n)>>(16*i))&65535).to_bytes(2,'big') for i in range(8))
def frame(op,a,b,c,d):return bytes([op])+mag(a)+mag(b)+mag(c)+mag(d)
def policy(op,a,b,c,d):
 if b<=0:return None
 x=F(a,b)
 if op==1:return x
 if d<=0:return None
 y=F(c,d)
 if op in (4,5):
  if op==5:
   if y==0:return None
   y=1/y
  result=x*y
  # cross-cancelled products of canonical operands fit iff final reduced fits
  return result if abs(result.numerator)<=M and result.denominator<=M else None
 if op==3:y=-y
 a,b=x.numerator,x.denominator;c,d=y.numerator,y.denominator
 g=math.gcd(b,d);b1=b//g;d1=d//g
 u=a*d1;v=c*b1
 if abs(u)>M or abs(v)>M or abs(u+v)>M:return None
 n=u+v
 if n==0:return F(0)
 h=math.gcd(n,g);den=b1*(d//h)
 if den>M:return None
 return x+y
def encode(z):return b'\x00' if z is None else b'\x01'+mag(z.numerator)+mag(z.denominator)
cases={}
def add(tag,op,a,b,c,d):
 f=frame(op,a,b,c,d)
 if f not in cases:cases[f]=(tag,(op,a,b,c,d),encode(policy(op,a,b,c,d)))
vals=[0,1,-1,2,-2,3,-3,65535,65536,-65536,2**64-1,-(2**64-1),M,-M,M-1,-(M-1),2**127,-2**127]
for op in range(1,6):
 for a in vals:
  for b in [1,2,3,65536,2**64-1,M]:
   add('edge',op,a,b,(-a if op==2 else a),b)
 for _ in range(360):
  def randmag():
   n=rng.getrandbits(rng.choice([0,1,8,16,32,64,96,127,128]));return -n if rng.randrange(2) else n
  a=randmag();b=abs(randmag());c=randmag();d=abs(randmag())
  add('random',op,a,b,c,d)
 for _ in range(100):
  b=rng.randrange(1,M+1);d=rng.randrange(1,M+1)
  add('cross-cancel',op,b,d,d,b)
  add('reducible',op,b,b,d,d)
  add('exact-cancel',op,b,d,-b,d)
for op in range(2,6):
 for a,b,c,d in [(M,1,1,1),(M,1,M,1),(1,M,1,M),(M,M-1,M-1,M),(M,M-1,-M,M-1),(0,M,M,M-1),(M,1,0,1),(1,0,1,1),(1,1,1,0),(-1,1,1,1),(M,M-1,1,M)]:
  add('targeted',op,a,b,c,d)
good=frame(2,1,2,1,3)
for i in range(len(good)):cases.setdefault(good[:i],('truncated',None,b'\x00'))
for i,v in [(0,0),(0,6),(1,2),(18,1),(35,2),(52,1)]:
 bad=good[:i]+bytes([v])+good[i+1:];cases[bad]=('malformed',None,b'\x00')
for bad in [good+b'\x00',frame(2,0,1,1,1)[:1]+b'\x01'+frame(2,0,1,1,1)[2:],frame(4,1,1,0,1)[:35]+b'\x01'+frame(4,1,1,0,1)[36:]]:cases[bad]=('malformed',None,b'\x00')
records=[];counts={};accepted=0;rejected=0;conservative=0;zero=0;err=[]
exe=Path(sys.argv[1]) if len(sys.argv)>1 else D/'rational128.elf'
for f,(tag,inp,want) in cases.items():
 p=subprocess.run([exe],input=f,capture_output=True,timeout=5)
 got=p.stdout;counts[tag]=counts.get(tag,0)+1
 if p.returncode or got!=want:err.append((f.hex(),want.hex(),got.hex(),p.returncode))
 if got[:1]==b'\x01':
  accepted+=1
  assert len(got)==35
  if inp:
   op,a,b,c,d=inp;x=F(a,b);y=F(c,d) if op!=1 else None
   z=[None,x][0] if False else (x if op==1 else x+y if op==2 else x-y if op==3 else x*y if op==4 else x/y)
   if got!=encode(z):err.append(('fraction mismatch',f.hex()))
   zero+=int(z==0)
 else:
  rejected+=1
  if inp:
   op,a,b,c,d=inp
   try:
    x=F(a,b);y=F(c,d) if op!=1 else None
    z=x if op==1 else x+y if op==2 else x-y if op==3 else x*y if op==4 else x/y
    conservative+=int(abs(z.numerator)<=M and z.denominator<=M)
   except ZeroDivisionError:pass
 records.append({'tag':tag,'frame':f.hex(),'expected':want.hex(),'observed':got.hex(),'rc':p.returncode})
 if len(err)>10:break
raw=json.dumps(records,separators=(',',':')).encode()
(D/'frames.json').write_bytes(raw)
receipt={'count':len(records),'case_classes':counts,'accepted':accepted,'rejected':rejected,'conservative_fit_rejected':conservative,'accepted_zero':zero,'errors':err,'frames_sha256':hashlib.sha256(raw).hexdigest(),'elf_sha256':hashlib.sha256(exe.read_bytes()).hexdigest()}
(D/'oracle.json').write_text(json.dumps(receipt,indent=2)+'\n');print(json.dumps(receipt));assert not err

