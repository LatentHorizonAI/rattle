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
def domain(x,g,m):
 if not admissible(x,g,m):return None
 j=max((i for i,t in enumerate(m) if t),key=lambda i:val(x[i]))
 ex=[mul(sub(a,x[j]),LOG2E) if t else None for a,t in zip(x,m)]
 re=[exp_interval(a) if t else (0,0) for a,t in zip(ex,m)]
 ss=(0,0)
 for t,ab in zip(m,re):
  if t:ss=iadd(ss,ab)
 assert val(ss[0])>=1 and val(ss[1])<=257
 ri=(max(0,recip(ss[1])-2),recip(ss[0])+2)
 pi=[imul(ab,ri) if t else (0,0) for ab,t in zip(re,m)]
 dot=(0,0)
 for t,ab,b in zip(m,pi,g):
  if t:dot=iadd(dot,imul(ab,(b,b)))
 vi=[imul(ab,isub((b,b),dot)) if t else (0,0) for ab,b,t in zip(pi,g,m)]
 return ex,re,ss,ri,pi,vi
def model(x,g,m,mode):
 ex,re,_,ri,pi,vi=domain(x,g,m)
 def ftz(w):return w&SIGN if (w&0x7f800000)==0 else w
 e=[(0 if not t else exp_proxy(a) if mode in ('ideal','ftz') else ab[0 if mode=='low' or (mode=='alternate' and i%2==0) else 1]) for i,(a,ab,t) in enumerate(zip(ex,re,m))]
 if mode=='ftz':e=[ftz(w) for w in e]
 s=0
 for t,w in zip(m,e):
  if t:s=add(s,w)
 inv=recip(s)
 if mode=='high':inv+=2
 if mode=='low':inv=max(0,inv-2)
 if mode=='alternate':inv+=1
 p=[mul(w,inv) if t else 0 for w,t in zip(e,m)]
 if mode=='ftz':p=[ftz(w) for w in p]
 dot=0
 for a,b,t in zip(p,g,m):
  if t:dot=add(dot,mul(a,b))
 v=[mul(a,sub(b,dot)) if t else 0 for a,b,t in zip(p,g,m)]
 if mode=='ftz':v=[ftz(w) for w in v]
 if mode!='ftz':
  assert all(bound_contains(w,ab) for w,ab in zip(p,pi))
  assert all(bound_contains(w,ab) for w,ab in zip(v,vi))
 return p,v
def high(x,g,m):
 with localcontext() as ctx:
  ctx.prec=100
  xx=[de(val(w)) if t else None for w,t in zip(x,m)];mm=max(a for a in xx if a is not None)
  es=[D(0) if a is None or a-mm < -1000 else (a-mm).exp() for a in xx]
  s=sum(es);p=[a/s for a in es];gg=[de(val(w)) if t else D(0) for w,t in zip(g,m)]
  dot=sum(a*b for a,b in zip(p,gg));v=[a*(b-dot) if t else D(0) for a,b,t in zip(p,gg,m)]
  return p,v
r=random.Random(6382033)
rows=[]
def case(x,g,m):rows.append((x,g,m))
case([0,0x80000000,1,0x80000001],[0,0x80000000,1,0x80000001],[1]*4)
case([0x7f7fffff,0xff7fffff,0,0x80000000],[0x49800000,0xc9800000,1,0x80000001],[1]*4)
case([toword(-100),0,toword(-90),toword(-104),toword(-105)],[toword(1)]*5,[1]*5)
case([0x3f800000,0x3f800001,0x3f7fffff],[toword(-1),toword(1),0],[1]*3)
case([0x7fc00000,0x7f800000,0xff800000,0],[0x7fc00000,0xffffffff,0x7f800000,0],[0,0,0,1])
case([0x7fc00000,0],[0,0],[1,1]);case([0,0],[0x7f800000,0],[1,1]);case([0],[0x49800001],[1]);case([0,0],[0,0],[0,0]);case([0],[0],[2]);case([],[],[])
case([0x007fffff,0x00800000,0x807fffff,0x80800000],[0x007fffff,0x00800000,0x807fffff,0x80800000],[1]*4)
for n in [1,2,3,7,8,31,32,33,63,64,127,128,255,256]:
 for mode in range(4):
  if mode==0:x=[toword(r.uniform(-110,110)) for _ in range(n)]
  elif mode==1:x=[toword(0.01*r.randrange(-2,3)) for _ in range(n)]
  elif mode==2:x=[r.choice([0,1,SIGN,SIGN|1,0x7f7fffff,0xff7fffff,toword(-100),toword(10)]) for _ in range(n)]
  else:x=[toword(0)]*n
  g=[r.choice([0,SIGN,1,SIGN|1,toword(r.uniform(-2**20,2**20))]) for _ in range(n)]
  m=[int(r.randrange(4)!=0) for _ in range(n)];m[0]=1
  case(x,g,m)
stats={'valid_rows':0,'invalid_rows':0,'components':0,'envelope_component_checks':0,'ftz_changed_prob':0,'ftz_changed_vjp':0,'extreme_subtraction_overflow':0,'subnormal_prob':0,'max_abs_probability_error':0.,'max_abs_vjp_error_scaled':0.,'max_probability_sum_error':0.,'max_vjp_sum_error_scaled':0.,'largest_probability_interval_width':0.,'largest_vjp_interval_width_scaled':0.}
receipt=[]
for x,g,m in rows:
 b=domain(x,g,m)
 if b is None:
  stats['invalid_rows']+=1;receipt.append({'x':x,'g':g,'m':m,'status':0});continue
 stats['valid_rows']+=1;stats['components']+=len(x)
 ex,re,s,ri,pi,vi=b;stats['extreme_subtraction_overflow']+=sum(w==0xff800000 for w in ex)
 pp,vv=high(x,g,m);scale=max(1.,max(abs(float(val(w))) for w,t in zip(g,m) if t))
 ideal=model(x,g,m,'ideal');pv={}
 for mode in ['ideal','low','high','alternate']:
  p,v=model(x,g,m,mode);pv[mode]=[p,v];stats['envelope_component_checks']+=2*len(x)
  stats['max_abs_probability_error']=max(stats['max_abs_probability_error'],max(abs(float(val(w))-float(q)) for w,q in zip(p,pp)))
  stats['max_abs_vjp_error_scaled']=max(stats['max_abs_vjp_error_scaled'],max(abs(float(val(w))-float(q))/scale for w,q in zip(v,vv)))
  stats['max_probability_sum_error']=max(stats['max_probability_sum_error'],abs(float(sum(map(val,p),F(0)))-1))
  stats['max_vjp_sum_error_scaled']=max(stats['max_vjp_sum_error_scaled'],abs(float(sum(map(val,v),F(0))))/scale)
 ft=model(x,g,m,'ftz')
 stats['ftz_changed_prob']+=sum(a!=b for a,b in zip(ft[0],ideal[0]));stats['ftz_changed_vjp']+=sum(a!=b for a,b in zip(ft[1],ideal[1]))
 stats['subnormal_prob']+=sum(0<w<0x00800000 for w in ideal[0])
 stats['largest_probability_interval_width']=max(stats['largest_probability_interval_width'],max(float(val(hi)-val(lo)) for lo,hi in pi))
 stats['largest_vjp_interval_width_scaled']=max(stats['largest_vjp_interval_width_scaled'],max(float(val(hi)-val(lo))/scale for lo,hi in vi))
 receipt.append({'x':x,'g':g,'m':m,'status':1,'prob_intervals':pi,'vjp_intervals':vi,'model':pv,'ref_p':[str(q) for q in pp],'ref_v':[str(q) for q in vv]})
# Independent midpoint/overflow/underflow binary32 rounding controls.
assert rne(F(1)+p2(-24))==ONE
assert rne(F(1)+3*p2(-24))==ONE+2
assert rne(p2(-150))==0 and rne(3*p2(-150))==2
assert rne(-p2(-150))==SIGN
assert rne(val(0x7f7fffff)+p2(103))==INF
stats['rne_named_controls']=6
data=json.dumps(receipt,separators=(',',':')).encode();pathlib.Path('release/model_rows.json').write_bytes(data)
stats['rows_sha256']=hashlib.sha256(data).hexdigest()
pathlib.Path('release/model_oracle.json').write_text(json.dumps(stats,indent=2)+'\n');print(json.dumps(stats))
