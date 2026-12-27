import json,subprocess,hashlib
from pathlib import Path
from fractions import Fraction as F
D=Path(__file__).resolve().parent; exe=D/'bostan_rat.elf';M=2**128-1
def mag(n):return bytes([int(n<0)])+b''.join(((abs(n)>>(16*i))&65535).to_bytes(2,'big') for i in range(8))
def raw(n,d):return mag(n)+mag(d)
def frame(k,p,q):return k.to_bytes(8,'big')+b''.join(raw(*x) for x in p+q)
def canon(x):return b'\x01'+raw(x.numerator,x.denominator)
cases=[]
for n in (1,2,8,63,127,128,129):
 for r in (F(2),F(-2),F(1,2),F(-1,2)):
  x=r**n;f=frame(n,[(1,1),(0,1),(0,1)],[(1,1),(-r.numerator,r.denominator),(0,1)])
  # Require only exact results or supported conservative rejection for fit; overflow must reject.
  cases.append(('magnitude-exponent',f,x,False))
for n in (0,1,2,127,2**64-1):
 f=frame(n,[(6,14),(0,7),(0,3)],[(6,14),(-9,21),(0,4)])
 cases.append(('raw-reducible',f,F(1),True))
records=[]
for tag,f,x,force in cases:
 p=subprocess.run([exe],input=f,capture_output=True,timeout=5)
 got=p.stdout;fits=abs(x.numerator)<=M and x.denominator<=M
 assert p.returncode==0 and ((got==canon(x) and fits) or (got==b'\x00' and not force)),(tag,f.hex(),x,got.hex())
 records.append({'tag':tag,'frame':f.hex(),'expected':str(x),'final_fits':fits,'observed':got.hex(),'rc':p.returncode})
d={'count':len(records),'accepted':sum(r['observed']!='00' for r in records),'not_representable_reject':sum(not r['final_fits'] and r['observed']=='00' for r in records),'representable_reject':sum(r['final_fits'] and r['observed']=='00' for r in records),'records':records}
(D/'targeted.json').write_text(json.dumps(d,indent=2)+'\n');print({k:v for k,v in d.items() if k!='records'})

