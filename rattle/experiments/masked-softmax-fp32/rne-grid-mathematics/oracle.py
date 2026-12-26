# SPDX-License-Identifier: Apache-2.0
from fractions import Fraction as F
import json,random
def candidate(n,k):
 d=1<<k;q,r=divmod(n,d)
 return q+int(2*r>d or (2*r==d and q%2))
def independent(n,k):
 d=1<<k
 x=F(n,d)
 lower=n//d
 return min(range(max(0,lower-1),lower+3),key=lambda z:(abs(x-z),z%2))
def encode(q,e,sign):
 # e is unbiased exponent, using e=-126 for subnormal effective grid.
 h=1<<23;l=h*2
 if not(-126<=e<=127 and 0<=q<=l and sign in [0,1]):return 'reject'
 if q==l:
  if e==127:return 'overflow'
  q=h;e+=1
 if q<h:
  if e!=-126:return 'reject'
  return sign<<31|q
 return sign<<31|(e+127)<<23|(q-h)
rng=random.Random(0x524e45)
counts=dict(exhaustive=0,boundary=0,ties=0,exact=0,signed=0,tick_scaled=0)
def check(n,k,edge):
 d=1<<k;q,r=divmod(n,d);z=candidate(n,k)
 assert z==independent(n,k)
 x=F(n,d)
 assert abs(x-z)<=F(1,2)
 # independent signed error under exact arbitrary nonnegative tick
 tick=F(rng.randrange(1000),rng.randrange(1,101))
 exact_tick=n*tick; rounded_tick=z*d*tick
 assert abs(rounded_tick-exact_tick)<=d*tick/2
 assert (-rounded_tick)-(-exact_tick)==-(rounded_tick-exact_tick)
 assert abs(-x+z)==abs(x-z)
 if r==0:assert z==q;counts['exact']+=1
 if 2*r==d:assert z%2==0;counts['ties']+=1
 counts['boundary' if edge else 'exhaustive']+=1
 counts['tick_scaled']+=1;counts['signed']+=1
for k in range(10):
 for n in range(64*(1<<k)+1):check(n,k,False)
for k in [0,1,2,23,24,25,52,53,127,149,150,253,512,1024]:
 d=1<<k
 for q in [0,1,2,(1<<23)-1,1<<23,(1<<23)+1,(1<<24)-2,(1<<24)-1,1<<24,(1<<53)-1]:
  for r in sorted({0,1,d//2-1,d//2,d//2+1,d-1}):
   if 0<=r<d:check(q*d+r,k,True)
assert encode(0,-126,0)==0
assert encode(0,-126,1)==0x80000000
assert encode((1<<23)-1,-126,0)==0x007fffff
assert encode(1<<23,-126,0)==0x00800000
assert encode(1<<24,-126,0)==0x01000000
assert encode((1<<24)-1,127,0)==0x7f7fffff
assert encode(1<<24,127,0)=='overflow'
assert encode(3,0,0)=='reject'
assert encode(1<<23,128,0)=='reject'
assert candidate(5,1)==2 and (5+1)//2==3 # ties-up wrong
assert candidate(7,1)==4 and 7//2==3      # ties-down wrong
assert candidate(7,2)==2 and 7//4==1      # floor wrong
assert candidate(9,2)==2 and (9+3)//4==3  # ceil wrong
assert abs(F(1,2)-candidate(1,1))>F(1,4) # quarter ULP wrong
assert encode(1<<24,127,0)=='overflow'    # finite carry unsupported
counts['cases']=counts['exhaustive']+counts['boundary'];counts['encoding_fixtures']=9;counts['wrong_controls']=6
print(json.dumps(counts,indent=2))
