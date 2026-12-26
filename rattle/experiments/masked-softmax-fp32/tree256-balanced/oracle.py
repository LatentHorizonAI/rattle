# SPDX-License-Identifier: Apache-2.0
from fractions import Fraction as F
from decimal import Decimal as D,localcontext
from pathlib import Path
import subprocess,random,json,math,hashlib
from fp32 import *
def reduce_words(xs,tree):
 if not tree:
  v=0
  for x in xs:v=add(v,x)
  return v
 a=xs.copy()
 for d in (1,2,4,8,16,32,64,128):
  for t in range(0,256,2*d):a[t]=add(a[t],a[t+d])
 return a[0]
def model(x,g,m,tree):
 if not admissible(x,g,m):return None
 mx=max((v for v,t in zip(x,m) if t),key=val)
 e=[exp_proxy(mul(sub(a,mx),LOG2E)) if t else 0 for a,t in zip(x,m)]
 s=reduce_words(e,tree); inv=recip(s)
 p=[mul(a,inv) if t else 0 for a,t in zip(e,m)]
 terms=[mul(a,b) if t else 0 for a,b,t in zip(p,g,m)]
 dot=reduce_words(terms,tree)
 v=[mul(a,sub(b,dot)) if t else 0 for a,b,t in zip(p,g,m)]
 return e,s,p,terms,dot,v
def ideal(x,g,m):
 with localcontext() as ctx:
  ctx.prec=80
  mx=max(val(a) for a,t in zip(x,m) if t)
  a=[de(val(w)-mx).exp() if t and val(w)-mx>-400 else D(0) for w,t in zip(x,m)]
  s=sum(a);p=[q/s for q in a];dot=sum(q*de(val(w)) for q,w,t in zip(p,g,m) if t)
  return p,[q*(de(val(w))-dot) if t else D(0) for q,w,t in zip(p,g,m)]
def h(w):return f'{w:08x}'
def case(name,x,g,m):
 out={'id':name,'logits':[h(a) for a in x],'upstream':[h(a) for a in g],'mask':m}
 outputs=[model(x,g,m,t) for t in (False,True)]
 if outputs[0] is None:assert outputs[1] is None;out['valid']=False;return out
 out['valid']=True;ip,iv=ideal(x,g,m);scale=max(1,max(abs(float(val(w))) for w,t in zip(g,m) if t))
 for label,a in zip(('sequential','tree'),outputs):
  e,s,p,terms,dot,v=a
  out[label]={'sum_word':h(s),'sum':float(val(s)),'dot_word':h(dot),'dot':float(val(dot)),'p':[h(w) for w in p],'v':[h(w) for w in v],
    'max_abs_p':max(abs(float(val(w))-float(b)) for w,b in zip(p,ip)),
    'max_abs_vjp':max(abs(float(val(w))-float(b)) for w,b in zip(v,iv)),
    'max_scaled_vjp':max(abs(float(val(w))-float(b))/scale for w,b in zip(v,iv)),
    'sum_p_error':abs(float(sum(map(val,p)))-1),'sum_vjp_abs':abs(float(sum(map(val,v))))}
  assert all(p[i]==v[i]==0 for i,t in enumerate(m) if not t)
 out['exact_proxy_mass_sum']=float(sum(map(val,outputs[0][0])))
 out['exact_tree_rounded_term_sum']=float(sum(map(val,outputs[1][3])))
 return out
rng=random.Random(262626)
ones=[1]*256;z=[0]*256
rows=[case('forward-anchor-first',[0]+[0xc1902cb3]*255,z,ones),case('forward-anchor-last',[0xc1902cb3]*255+[0],z,ones),case('backward-cancellation',z,[0x49800000]+[0x3d000000]*254+[0xc9800000],ones)]
for n in (1,2,3,7,16,31,63,128,255,256):
 x=[toword(rng.uniform(-120,20)) for _ in range(256)];g=[toword(rng.uniform(-1e6,1e6)) for _ in range(256)]
 m=[int(i in set()) for i in range(256)]
 for i in rng.sample(range(256),n):m[i]=1
 rows.append(case('random-'+str(n),x,g,m))
rows.append(case('nonfinite-masked',[0x7fc00000]+z[1:],[0x7f800000]+z[1:],[0]+ones[1:]))
rows.append(case('nonfinite-visible',[0x7fc00000]+z[1:],z,ones))
rows.append(case('all-hidden',z,z,z))
rows.append(case('bad-mask',z,z,[2]+ones[1:]))
rows.append(case('extreme-finite',[0x7f7fffff,0xff7fffff]+z[2:],z,ones))
assert rows[0]['sequential']['sum']==1 and rows[0]['tree']['sum']==1.0000038146972656
assert rows[1]['sequential']['sum']==rows[1]['tree']['sum']==1.0000038146972656
assert rows[2]['sequential']['dot']==0 and rows[2]['tree']['dot']==0.030517578125
assert rows[2]['exact_tree_rounded_term_sum']==0.031005859375
# Exact independent set coverage and external runtime, all byte pairs.
paths=[]
for s in range(8):
 d=1<<s;intervals=[]
 for p in range(256//(2*d)):
  l=p*2*d;rr=l+d;intervals.extend(range(l,l+2*d));paths.append((s,p,l,rr))
 assert intervals==list(range(256))
trace=[]
for s in range(9):
 for p in range(130):
  b=bytes([s,p]);r=subprocess.run(['./tree_bounds.elf'],input=b,capture_output=True)
  ok=s<8 and p*(2<<s)+(1<<s)<256
  expected=bytes([p*(2<<s),p*(2<<s)+(1<<s)]) if ok else b''
  assert r.returncode==(0 if ok else 1) and r.stdout==expected,(s,p,r.returncode,r.stdout)
  trace.append({'frame':b.hex(),'rc':r.returncode,'out':r.stdout.hex()})
for b in [b'',b'\x00',b'\x00\x00\x00',b'\xff\xff']:
 r=subprocess.run(['./tree_bounds.elf'],input=b,capture_output=True);assert r.returncode==1 and not r.stdout
 trace.append({'frame':b.hex(),'rc':r.returncode,'out':r.stdout.hex()})
raw=json.dumps(rows,separators=(',',':')).encode();Path('rows.json').write_bytes(raw)
fr=json.dumps(trace,separators=(',',':')).encode();Path('native_frames.json').write_bytes(fr)
print(json.dumps({'rows':len(rows),'valid':sum(r['valid'] for r in rows),'components':sum(r['valid'] for r in rows)*256,'native_frames':len(trace),'valid_pair_frames':len(paths),'mismatches':0,'rows_sha256':hashlib.sha256(raw).hexdigest(),'native_sha256':hashlib.sha256(fr).hexdigest(),'controls':[{k:v for k,v in r.items() if k not in ('logits','upstream','mask','sequential','tree')}|{l:{k:v for k,v in r[l].items() if k not in ('p','v')} for l in ('sequential','tree')} for r in rows[:3]]},indent=2))

