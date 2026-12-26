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
# Fixed two-element direct instruction order (no initial zero add to dot).
def fixed2(row,mode):
 x,g=row
 assert all((w&0x7fffffff)<=0x42000000 for w in x)
 assert all((w&0x7fffffff)<=0x49800000 for w in g)
 m=max(x,key=val)
 t=[mul(sub(w,m),LOG2E) for w in x]
 assert all(val(w)>=-126 for w in t)
 # SFU FTZ input. All exp outputs normal with bounded logits.
 ft=[w&SIGN if (w&0x7f800000)==0 else w for w in t]
 er=[exp_interval(w) for w in ft]
 e=[exp_proxy(w) if mode=='ideal' else er[i][0 if mode=='low' or (mode=='alternate' and i==0) else 1] for i,w in enumerate(ft)]
 assert all(0x00800000<=w<=0x3f800004 for w in e)
 ss=add(e[0],e[1]);inv=recip(ss)
 if mode=='low':inv=max(0,inv-2)
 if mode=='high':inv+=2
 if mode=='alternate':inv+=1
 p=[mul(w,inv) for w in e]
 dot=add(mul(p[0],g[0]),mul(p[1],g[1]))
 v=[mul(w,sub(d,dot)) for w,d in zip(p,g)]
 # interval propagation, same fixed direct instruction ordering.
 si=iadd(er[0],er[1]);ri=(max(0,recip(si[1])-2),recip(si[0])+2)
 pi=[imul(a,ri) for a in er]
 di=iadd(imul(pi[0],(g[0],g[0])),imul(pi[1],(g[1],g[1])))
 vi=[imul(P,isub((d,d),di)) for P,d in zip(pi,g)]
 assert all(bound_contains(w,ab) for w,ab in zip(p,pi))
 assert all(bound_contains(w,ab) for w,ab in zip(v,vi))
 return p,v,pi,vi,t
r=random.Random(908127)
xs=[0,SIGN,1,SIGN|1,0x007fffff,0x00800000,0x807fffff,0x80800000,toword(-32),toword(32),toword(1),toword(1)+1,toword(1)-1]
gs=[0,SIGN,1,SIGN|1,0x007fffff,0x807fffff,toword(2**20),toword(-2**20),toword(1),toword(-1)]
rows=[]
for a in xs:
 for b in xs:
  rows.append(([a,b],[r.choice(gs),r.choice(gs)]))
for _ in range(320):
 rows.append(([toword(r.uniform(-32,32)),toword(r.uniform(-32,32))],[toword(r.uniform(-2**20,2**20)),toword(r.uniform(-2**20,2**20))]))
for g in gs:
 for h in gs:rows.append(([toword(-32),toword(32)],[g,h]))
stats={'rows':len(rows),'components':0,'interval_checks':0,'underflow_correction_active':0,'subnormal_shift_ftz':0,'max_abs_probability_error':0.,'max_abs_vjp_error_scaled':0.,'max_probability_sum_error':0.,'max_vjp_sum_error_scaled':0.,'min_shifted_exponent':0.}
receipt=[]
for x,g in rows:
 pp,vv=high(x,g,[1,1]);G=max(1.,max(abs(float(val(w))) for w in g))
 row={'x':x,'g':g,'model':{},'reference_p':[str(q) for q in pp],'reference_v':[str(q) for q in vv]}
 for mode in ['ideal','low','high','alternate']:
  p,v,pi,vi,t=fixed2((x,g),mode)
  row['model'][mode]=[p,v];row['prob_intervals']=pi;row['vjp_intervals']=vi
  stats['interval_checks']+=4
  stats['max_abs_probability_error']=max(stats['max_abs_probability_error'],max(abs(float(val(w))-float(q)) for w,q in zip(p,pp)))
  stats['max_abs_vjp_error_scaled']=max(stats['max_abs_vjp_error_scaled'],max(abs(float(val(w))-float(q))/G for w,q in zip(v,vv)))
  stats['max_probability_sum_error']=max(stats['max_probability_sum_error'],abs(float(sum(map(val,p),F(0)))-1))
  stats['max_vjp_sum_error_scaled']=max(stats['max_vjp_sum_error_scaled'],abs(float(sum(map(val,v),F(0))))/G)
  if mode=='ideal':
   stats['underflow_correction_active']+=int(val(t[1])<-126)
   stats['subnormal_shift_ftz']+=sum(0<(w&0x7fffffff)<0x00800000 for w in t)
   stats['min_shifted_exponent']=min(stats['min_shifted_exponent'],min(float(val(w)) for w in t))
 stats['components']+=2;receipt.append(row)
data=json.dumps(receipt,separators=(',',':')).encode();pathlib.Path('release/fixed2_model_rows.json').write_bytes(data)
stats['rows_sha256']=hashlib.sha256(data).hexdigest()
pathlib.Path('release/fixed2_model.json').write_text(json.dumps(stats,indent=2)+'\n');print(json.dumps(stats))
