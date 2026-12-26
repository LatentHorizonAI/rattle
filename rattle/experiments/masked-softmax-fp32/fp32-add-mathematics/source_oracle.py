# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
from fractions import Fraction as F
import hashlib,re,random,json
d=Path(__file__).parent;s=(d/'peer-f32_add.rt').read_text()
assert hashlib.sha256(s.encode()).hexdigest()=='5208c33954aff87dd71d273af2529ffb57905815f9d24cb303b5eb8c6a71840d'
lead=s.split('pub fn lead(',1)[1].split('pub fn power(',1)[0]
power=s.split('pub fn power(',1)[1].split('pub fn smallpower(',1)[0]
small=s.split('pub fn smallpower(',1)[1].split('pub fn align(',1)[0]
assert [(int(p),int(i)) for p,i in re.findall(r'if p >= (\d+)\{return (\d+);\}',lead)]==[(1<<i,i) for i in range(55,0,-1)]
assert [(int(i),int(p)) for i,p in re.findall(r'if s==(\d+)\{return (\d+);\}',power)]==[(i,1<<i) for i in range(56)]
assert [(int(i),int(p)) for i,p in re.findall(r'if s==(\d+)\{return (\d+);\}',small)]==[(i,1<<i) for i in range(31)]
assert re.search(r'\b72057594037927936\s*\n\}',power)
assert re.search(r'\b2147483648\s*\n\}',small)
for code in ['if d>31{return a;}','if d>31{return b;}','return add_aligned(align(sig(a),d),sig(b),B,sa,sb);','add_aligned(sig(a),align(sig(b),d),A,sa,sb)','let z=magnitude(p,q,sa,sb);let s=sign_result(p,q,sa,sb);','if z==0{return pack(s,0,0);}','if t>277{return pack(s,255,0);}','if t>=24 {','let be=t-23;','round_even(z,power(l-23))','z*smallpower(23-l)','let q=z*smallpower(E-1);','if q>8388608{return 4294967296;}','finish_subnormal(q,s)','if mode==1{flip(b)}else{b}']:
 assert code in s,code
H=1<<23;U=2*H;SIGN=1<<31;INF=255*H;LIM=1<<32
def exp(w):return w//H%256
def sig(w):return w%H+(H if exp(w) else 0)
def ef(w):return max(1,exp(w))
def val(w):return F(sig(w))*F(2)**(ef(w)-150)
def signed(w):return -val(w) if w//SIGN else val(w)
def round_even(p,k):
 d=1<<k;q,r=divmod(p,d);return q+int(2*r>d or 2*r==d and q%2)
def candidate(a,b,cutoff):
 if exp(a)==255 or exp(b)==255:return LIM
 A=ef(a);B=ef(b);d=abs(A-B);sa=a//SIGN;sb=b//SIGN
 if d>cutoff:return a if A>=B else b
 E=min(A,B);x=sig(a)<<(A-E);y=sig(b)<<(B-E)
 z=x+y if sa==sb else abs(x-y);sg=sa if sa==sb or x>y else sb if x<y else 0
 if z==0:return sg*SIGN
 l=z.bit_length()-1;t=E+l
 if t>277:return sg*SIGN+INF
 if t>=24:
  be=t-23;q=round_even(z,l-23) if l>=23 else z<<(23-l)
  return sg*SIGN+((be+1)*H if q==U else be*H+q-H)
 return sg*SIGN+(z<<(E-1))
def nearest(x):
 if x>=F(2)**128:return INF
 lo=0;hi=INF
 def v(w):return F(2)**128 if w==INF else val(w)
 while hi-lo>1:
  m=(lo+hi)//2
  if v(m)<=x:lo=m
  else:hi=m
 return min([lo,hi],key=lambda w:(abs(x-v(w)),w%2))
def independent(a,b):
 if exp(a)==255 or exp(b)==255:return LIM
 x=signed(a)+signed(b)
 if x==0:return SIGN if a//SIGN and b//SIGN else 0
 return (SIGN if x<0 else 0)+nearest(abs(x))
rng=random.Random(0x46503341)
cases=0
for i in range(2048):
 a=rng.randrange(LIM);b=rng.randrange(LIM)
 if i<1024:
  A=rng.randrange(27,255);B=A-rng.choice([23,24,25,26,27,31,32]);B=max(0,B)
  a=a//SIGN*SIGN+A*H+rng.choice([0,1,H//2,H-1]);b=b//SIGN*SIGN+B*H+rng.choice([0,1,H//2,H-1])
 for c in [b,b^SIGN]:
  want=independent(a,c);assert candidate(a,c,31)==want and candidate(a,c,25)==want;cases+=1
assert independent(0x3f800001,0x33800000)==0x3f800002
assert candidate(0x3f800001,0x33800000,23)==0x3f800001
assert independent(0x3f800000,0xb37fffff)==0x3f7fffff
assert candidate(0x3f800000,0xb37fffff,24)==0x3f800000
assert independent(0x80000000,0x80000000)==0x80000000
assert independent(0x3f800000,0xbf800000)==0
assert independent(0x00800000,0x807fffff)==1
assert independent(0x7f7fffff,0x7f7fffff)==INF
print(json.dumps({'source_sha256':hashlib.sha256(s.encode()).hexdigest(),'lead_rows':55,'power_rows':57,'smallpower_rows':32,'branch_checks':15,'Fraction_operations':cases,'cutoffs_tested':[31,25],'exact_bad_gap24_and_gap25':True,'physical_gpu':False},indent=2))
