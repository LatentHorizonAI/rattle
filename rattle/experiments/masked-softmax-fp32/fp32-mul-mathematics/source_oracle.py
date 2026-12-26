# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
from fractions import Fraction as F
import hashlib,re,random,json,bisect
d=Path(__file__).parent
src=(d/'peer-f32_mul.rt').read_text()
assert hashlib.sha256(src.encode()).hexdigest()=='ea4585399e87cc8a0ee3b1de2a3594fe35659f02d5657ab25fb77d255ae38d13'
lead=src.split('pub fn lead(',1)[1].split('pub fn power(',1)[0]
power=src.split('pub fn power(',1)[1].split('pub fn smallpower(',1)[0]
small=src.split('pub fn smallpower(',1)[1].split('pub fn round_even(',1)[0]
assert [(int(p),int(i)) for p,i in re.findall(r'if p >= (\d+)\{return (\d+);\}',lead)]==[(1<<i,i) for i in range(47,0,-1)]
assert [(int(i),int(p)) for i,p in re.findall(r'if s==(\d+)\{return (\d+);\}',power)]==[(i,1<<i) for i in range(48)]
assert [(int(i),int(p)) for i,p in re.findall(r'if s==(\d+)\{return (\d+);\}',small)]==[(i,1<<i) for i in range(23)]
assert re.search(r'\b281474976710656\s*\n\}',power)
assert re.search(r'\b8388608\s*\n\}',small)
assert re.search(r'if p >= 2\{return 1;\}\s*0',lead)
# Exact peer branch strings; matching the source pin prevents substituting
# a differently implemented native routine. This is source mapping, not
# proof of compiled semantics of every branch.
for txt in ['if ea==255||eb==255{return 4294967296;}',
'let s=((a/2147483648)+(b/2147483648))%2;',
'if p==0{return pack(s,0,0);}',
'let E=ef(ea)+ef(eb);let l=lead(p);let t=E+l;',
'if t>427{return pack(s,255,0);}',
'if t>=174{','let be=t-173;',
'round_even(p,power(l-23))','p*smallpower(23-l)',
'if q<8388608||q>16777216{return 4294967296;}',
'if E>=151{','p*smallpower(E-151)',
'let sh=151-E;','if sh>48{0}else{round_even(p,power(sh))}',
'if q>8388608{return 4294967296;}','finish_subnormal(q,s)']:
 assert txt in src,txt
H=1<<23;U=H*2;SIGN=1<<31;INF=255*H;LIM=1<<32
def e(w):return w//H%256
def sig(w):return w%H+(H if e(w) else 0)
def eff(w):return max(1,e(w))
def decode(w):
 return F(sig(w),1)*F(2)**(eff(w)-150)
def nearest(x):
 if x>=F(2)**128:return INF
 lo=0;hi=INF
 def unit(w):
  return F(2)**128 if w==INF else decode(w)
 while hi-lo>1:
  m=(hi+lo)//2
  if unit(m)<=x:lo=m
  else:hi=m
 return min([lo,hi],key=lambda w:(abs(x-unit(w)),w%2))
def R(n,k):
 d=1<<k;q,r=divmod(n,d)
 return q+int(2*r>d or 2*r==d and q%2)
def peer(a,b):
 ea=e(a);eb=e(b)
 if ea==255 or eb==255:return LIM
 s=((a//SIGN)+(b//SIGN))%2;p=sig(a)*sig(b)
 if not p:return s*SIGN
 E=eff(a)+eff(b);l=p.bit_length()-1;t=E+l
 if t>427:return s*SIGN+INF
 if t>=174:
  be=t-173;q=R(p,l-23) if l>=23 else p*(1<<(23-l))
  assert H<=q<=U and 0<be<255
  return s*SIGN+((be+1)*H if q==U else be*H+q-H)
 q=p*(1<<(E-151)) if E>=151 else (0 if 151-E>48 else R(p,151-E))
 assert q<=H
 return s*SIGN+q # boundary H naturally encodes minimum normal
rng=random.Random(0x46503332)
cases=0
for j in range(2048):
 a=rng.randrange(LIM);b=rng.randrange(LIM)
 if j<512:
  ea=rng.choice([0,1,2,22,23,126,127,128,149,151,253,254,255])
  eb=rng.choice([0,1,2,22,23,126,127,128,149,151,253,254,255])
  a=(a//SIGN)*SIGN+ea*H+rng.choice([0,1,H//2,H-2,H-1])
  b=(b//SIGN)*SIGN+eb*H+rng.choice([0,1,H//2,H-2,H-1])
 expected=LIM if e(a)==255 or e(b)==255 else ((a//SIGN+b//SIGN)%2)*SIGN+nearest(decode(a)*decode(b))
 assert peer(a,b)==expected
 cases+=1
assert peer(0x80000000,0x3f800000)==0x80000000
assert peer(0x7f7fffff,0x40000000)==0x7f800000
assert peer(0x00800000,0x3f000000)==0x00400000
assert R(5,1)==2 and R(7,1)==4
assert R((U-1)*2+1,1)==U
assert R((1<<48)-1,48)==1 and R((1<<48)-1,49)==0
print(json.dumps({'peer_source_sha256':hashlib.sha256(src.encode()).hexdigest(),'lead_literal_rows':47,'power_rows_including_default':49,'smallpower_rows_including_default':24,'branch_string_checks':17,'independent_Fraction_pairs':cases,'wrong_controls':6,'physical_gpu':False},indent=2))
