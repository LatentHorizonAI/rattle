# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
from fractions import Fraction as F
import hashlib,re,random,json
d=Path(__file__).parent;src=(d/'peer-f32_div.rt').read_text()
assert hashlib.sha256(src.encode()).hexdigest()=='30c72f36d46e9e5e3f92d6b21eb448496e43aa7a5d1627fcf5cc92111163a5bf'
lead=src.split('pub fn lead(',1)[1].split('pub fn power(',1)[0]
power=src.split('pub fn power(',1)[1].split('pub fn scale(',1)[0]
assert [(int(p),int(i)) for p,i in re.findall(r'if p >= (\d+)\{return (\d+);\}',lead)]==[(1<<i,i) for i in range(23,0,-1)]
assert [(int(i),int(p)) for i,p in re.findall(r'if s==(\d+)\{return (\d+);\}',power)]==[(i,1<<i) for i in range(24)]
assert re.search(r'\b16777216\s*\n\}',power)
snippets=['if ea==255||eb==255{return 4294967296;}','if B==0{return 4294967296;}','if A==0{return pack(s,0,0);}',
'let D=scale(B,k);','if A>=D{return finish_div(A,D,k+24,E,F,s);}','if k==0{return finish_div(2*A,B,23,E,F,s);}',
'return finish_div(A,D/2,k+23,E,F,s);','let N=scale(A,k);','if N>=B{return finish_div(N,B,24-k,E,F,s);}',
'finish_div(2*N,B,23-k,E,F,s)','let t=rb+ea+254-eb;','if t>=406{return pack(s,255,0);}','if t>=152{',
'let q=quotient_normal(n,d);','return finish_normal(q,t-151,s);','if t<128{return pack(s,0,0);}',
'if t==128{round_even(n,2*d)}else{round_even(n*power(t-129),d)}','if q>8388608{return 4294967296;}','finish_subnormal(q,s)']
for snippet in snippets:assert snippet in src,snippet
H=1<<23;U=1<<24;SIGN=1<<31;INF=255*H;LIM=1<<32
def e(w):return w//H%256
def sig(w):return w%H+(H if e(w) else 0)
def eff(w):return max(1,e(w))
def value(w):return F(sig(w))*F(2)**(eff(w)-150)
def R(n,d):
 q,r=divmod(n,d);return q+int(2*r>d or 2*r==d and q%2)
def peer(a,b):
 if e(a)==255 or e(b)==255 or sig(b)==0:return LIM
 sg=(a//SIGN+b//SIGN)%2;A=sig(a);B=sig(b)
 if not A:return sg*SIGN
 l=A.bit_length()-1;r=B.bit_length()-1
 if l>=r:
  k=l-r;D=B<<k
  if A>=D:n,d,rb=A,D,k+24
  elif k==0:n,d,rb=2*A,B,23
  else:n,d,rb=A,D//2,k+23
 else:
  k=r-l;N=A<<k
  if N>=B:n,d,rb=N,B,24-k
  else:n,d,rb=2*N,B,23-k
 assert 0<d<=n<2*d and d<1<<25 and n<1<<25 and 0<=rb<48
 assert F(n,d)*F(2)**(rb-24)==F(A,B)
 t=rb+eff(a)+254-eff(b)
 assert F(n,d)*F(2)**(t-278)==value(a)/value(b)
 if t>=406:return sg*SIGN+INF
 if t>=152:
  q=R(n*H,d);assert H<=q<=U
  return sg*SIGN+((t-150)*H if q==U else (t-151)*H+q-H)
 if t<128:return sg*SIGN
 q=R(n,2*d) if t==128 else R(n*(1<<(t-129)),d)
 assert q<=H
 return sg*SIGN+q
def nearest(x):
 if x>=F(2)**128:return INF
 lo=0;hi=INF
 def v(w):return F(2)**128 if w==INF else value(w)
 while hi-lo>1:
  m=(lo+hi)//2
  if v(m)<=x:lo=m
  else:hi=m
 return min([lo,hi],key=lambda w:(abs(x-v(w)),w%2))
rng=random.Random(0x46503344)
cases=0
for i in range(2048):
 a=rng.randrange(LIM);b=rng.randrange(LIM)
 if i<1024:
  ea=rng.choice([0,1,2,22,23,126,127,128,149,151,253,254,255])
  eb=rng.choice([0,1,2,22,23,126,127,128,149,151,253,254,255])
  a=a//SIGN*SIGN+ea*H+rng.choice([0,1,3,H//2,H-1]);b=b//SIGN*SIGN+eb*H+rng.choice([0,1,H//2,H-1])
 expect=LIM if e(a)==255 or e(b)==255 or not sig(b) else ((a//SIGN+b//SIGN)%2)*SIGN+nearest(value(a)/value(b))
 assert peer(a,b)==expect
 cases+=1
assert peer(0x00000003,0x40800000)==1
assert peer(0x00000001,0x40000000)==0
assert peer(0x80000000,0x3f800000)==0x80000000
assert peer(0x3f800000,0)==LIM
assert peer(0x7f7fffff,0x3f000000)==INF
assert R(5,2)==2 and R(7,2)==4
# Reciprocal error and independent rounding delta as supplied exact rationals.
for j in range(256):
 a=F(rng.randrange(0,257),17);b=F(rng.randrange(1,257),19)
 eps=F(rng.randrange(0,129),400);delta=F(rng.randrange(0,129),500)
 r=1/b+(-eps if j%2 else eps);y=a*r+(-delta if j%3 else delta)
 assert abs(y-a/b)<=a*eps+delta
assert abs(F(5,4)-F(1))>0 # zero reciprocal error alone doesn't cover nonzero multiply error.
print(json.dumps({'source_sha256':hashlib.sha256(src.encode()).hexdigest(),'lead_thresholds':23,'power_values':25,'branch_checks':len(snippets),'independent_Fraction_pairs':cases,'reciprocal_supplied_error_cases':256,'t128_control':True,'physical_gpu':False},indent=2))
