# SPDX-License-Identifier: Apache-2.0
# CPU exact finite binary32 add/sub/mul with RNE, high precision exponent proxy
# and conservative positive raw-word SFU neighbor envelope. NOT GPU execution.
from fractions import Fraction as F
from decimal import Decimal as D, localcontext
import struct,random,json,pathlib,math,hashlib
SIGN=0x80000000; INF=0x7f800000; ONE=0x3f800000; LOG2E=0x3fb8aa3b
def val(w):
 e=(w>>23)&255;f=w&0x7fffff
 if e==255:raise ValueError('nonfinite')
 n=f if e==0 else (1<<23)+f
 shift=-149 if e==0 else e-150
 q=F(n*(1<<shift),1) if shift>=0 else F(n,1<<(-shift))
 return -q if w&SIGN else q
def p2(k):return F(1<<k) if k>=0 else F(1,1<<(-k))
def tieeven(v):
 q,r=divmod(v.numerator,v.denominator)
 return q+int(2*r>v.denominator or (2*r==v.denominator and q%2))
def rne(v,negative_zero=False):
 if v==0:return SIGN if negative_zero else 0
 s=SIGN if v<0 else 0;v=abs(v)
 if v<p2(-126):
  q=tieeven(v*p2(149))
  return s|q
 e=v.numerator.bit_length()-v.denominator.bit_length()
 if v<p2(e):e-=1
 q=tieeven(v*p2(23-e))
 if q==(1<<24):q>>=1;e+=1
 if e>127:return s|INF
 return s|((e+127)<<23)|(q-(1<<23))
def add(a,b):
 return rne(val(a)+val(b),a==SIGN and b==SIGN)
def sub(a,b):return add(a,b^SIGN)
def mul(a,b):
 # Only negative infinity from shifted logits is admitted.
 if (a&0x7fffffff)==INF or (b&0x7fffffff)==INF:
  assert (a&0x7fffffff)!=0 and (b&0x7fffffff)!=0
  return ((a^b)&SIGN)|INF
 return rne(val(a)*val(b),bool((a^b)&SIGN))
def toword(x):return struct.unpack('>I',struct.pack('>f',x))[0]
def de(x):return D(x.numerator)/D(x.denominator)
def exp_proxy(w):
 if w==0xff800000:return 0
 if w in (0,SIGN):return ONE
 q=val(w)
 assert q<=0
 if q<-200:return 0
 with localcontext() as ctx:
  ctx.prec=110
  return rne(F(D(2)**de(q)))
def exp_interval(w):
 t=exp_proxy(w)
 if w in (0,SIGN,0xff800000):return t,t
 return max(0,t-4),t+4
def recip(w):return rne(1/val(w))
def positive_range(a,b):return a,b
def vrange(words):return min(words,key=val),max(words,key=val)
def imul(a,b):return vrange([mul(x,y) for x in a for y in b])
def iadd(a,b):return add(a[0],b[0]),add(a[1],b[1])
def isub(a,b):return sub(a[0],b[1]),sub(a[1],b[0])
def bound_contains(w,ab):return val(ab[0])<=val(w)<=val(ab[1])
def admissible(x,g,m):
 return 1<=len(x)<=256 and len(x)==len(g)==len(m) and any(t==1 for t in m) and all(t in (0,1) and (not t or ((a&0x7fffffff)<INF and (b&0x7fffffff)<=0x49800000)) for a,b,t in zip(x,g,m))

