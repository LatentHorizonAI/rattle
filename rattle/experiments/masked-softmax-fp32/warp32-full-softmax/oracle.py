# SPDX-License-Identifier: Apache-2.0
import subprocess,struct,random,json,hashlib
from pathlib import Path
from fp32 import *
D=Path('.');ref=(D/'warp_softmax.cubin').read_bytes();text=ref[1664:2432]
h=lambda b:hashlib.sha256(b).hexdigest()
tr=[]
def call(f):
 r=subprocess.run(['./warp_direct.elf'],input=f,capture_output=True,timeout=2)
 tr.append({'frame':f.hex(),'rc':r.returncode,'out':r.stdout.hex()});return r
def words(mode,*a):return bytes([mode])+b''.join(struct.pack('>I',x) for x in a)
r=call(b'\0');assert r.returncode==0 and r.stdout==text and len(text)==768
D.joinpath('direct_text.bin').write_bytes(r.stdout)
sc=bytearray(ref);sc[1664:2432]=bytes(768);D.joinpath('zero_text_scaffold.hex').write_text(sc.hex()+'\n')
rng=random.Random(32632)
def split(n):return [n>>32,n&0xffffffff]
def allowed(x,y,b,t,m):return b==1 and t==32 and m==0xffffffff and 0<x<=2**64-257 and 0<y<=2**64-257 and x%8==y%8==0 and (x+256<=y or y+256<=x)
for i in range(500):
 if i<64:
  x=[0,1,8,128,256,2**64-512,2**64-256,2**64-8][i%8];y=[8,256,264,512,2**64-512,2**64-264,2**64-8,0x1000][(i//8)%8]
 else:x=rng.randrange(1,1<<30)*8;y=x+rng.choice([0,8,248,256,264,512])
 b,t,m=(1,32,0xffffffff) if i%5 else (rng.choice([0,1,2]),rng.choice([31,32,33]),rng.choice([0xffffffff,0xfffffffe]))
 r=call(words(1,*split(x),*split(y),b,t,m));assert r.returncode==(0 if allowed(x,y,b,t,m) else 1) and not r.stdout
for k in range(6):
 for lane in range(33):
  for w,g in [(0,0),(0x80000000,0x80000000),(1,1),(0x42000000,0x49800000),(0xc2000000,0xc9800000),(0x42000001,0),(0,0x49800001),(0x7fc00000,0)]:
   good=k<5 and lane<32 and w&0x7fffffff<=0x42000000 and g&0x7fffffff<=0x49800000
   r=call(words(2,k,lane,w,g));assert r.returncode==(0 if good else 1) and r.stdout==(bytes([16>>k,lane*8]) if good else b'')
for f in (b'',b'\0\0',b'\1',b'\2',b'\xff',words(2,0,0,0,0)+b'\0'):
 r=call(f);assert r.returncode==1 and not r.stdout
def mx(a,b):
 if val(a)>val(b):return a
 if val(b)>val(a):return b
 return a&b
def tree(xs,op):
 a=xs.copy();st=[]
 for d in [16,8,4,2,1]:
  a=[op(a[i],a[i^d]) for i in range(32)];st.append(a)
 assert len(set(a))==1
 return a[0],st
def ideal(x,g):
 with localcontext() as ctx:
  ctx.prec=95
  xmax=max(map(val,x))
  mass=[de(val(w)-xmax).exp() for w in x];s=sum(mass);p=[m/s for m in mass]
  dot=sum(a*de(val(b)) for a,b in zip(p,g))
  return p,[a*(de(val(b))-dot) for a,b in zip(p,g)]
def model(x,g,variant=0):
 m,ms=tree(x,mx);shift=[mul(sub(a,m),LOG2E) for a in x]
 # EX2.ftz input, normal output guaranteed by |x|<=32. CPU proxy, not hardware SFU.
 z=[(a&SIGN if 0<(a&0x7fffffff)<0x800000 else a) for a in shift]
 e=[exp_proxy(a) for a in z]
 if variant:
  e=[w if a in (0,SIGN) else (w+4 if variant==1 else w-4 if variant==2 else w+(-4 if i%2 else 4)) for i,(a,w) in enumerate(zip(z,e))]
 s,ss=tree(e,add);ri=recip(s)+(0 if variant==0 else 2 if variant==1 else -2 if variant==2 else 1)
 p=[mul(a,ri) for a in e];terms=[mul(a,b) for a,b in zip(p,g)];dot,ds=tree(terms,add)
 v=[mul(a,sub(b,dot)) for a,b in zip(p,g)]
 assert all(val(a)>=0 for a in p) and 1<=val(s)<=33
 return {'m':m,'max_stages':ms,'shift':shift,'exp':e,'sum_stages':ss,'sum':s,'recip':ri,'p':p,'dot_terms':terms,'dot_stages':ds,'dot':dot,'v':v}
rows=[]
stats={'max_abs_p':0,'max_abs_vjp':0,'max_scaled_vjp':0,'sum_p_error':0,'sum_vjp_abs':0,'sum_vjp_scaled':0}
for i in range(48):
 x=[toword(rng.uniform(-32,32)) for _ in range(32)];g=[toword(rng.uniform(-2**20,2**20)) for _ in range(32)]
 if i==0:x=[0]*32;g=[0x49800000]+[0x3d000000]*30+[0xc9800000]
 if i==1:x=[0]*32;g=[0]*32
 if i==2:x=[0x42000000,0xc2000000]*16;g=[0x49800000,0xc9800000]*16
 if i==3:x=[0,1,0x80000000,0x80000001]*8;g=[1,0x80000001,0,0x80000000]*8
 if i==4:x=[0x42000000-i for i in range(32)];g=[0x49800000]*32
 if i==5:x=[0]+[0xc1902cb3]*31;g=[0]*32
 if i==6:x=[0x3f800000]*32;g=[0x49800000,0xc9800000]*16
 ip,iv=ideal(x,g);scale=max(1,max(abs(float(val(w))) for w in g));r={'id':i,'x':x,'g':g,'variants':[]}
 for z in range(4):
  a=model(x,g,z);p=a['p'];v=a['v']
  e={'max_abs_p':max(abs(float(val(w))-float(q)) for w,q in zip(p,ip)),'max_abs_vjp':max(abs(float(val(w))-float(q)) for w,q in zip(v,iv)),'sum_p_error':abs(float(sum(map(val,p)))-1),'sum_vjp_abs':abs(float(sum(map(val,v))))}
  e['max_scaled_vjp']=e['max_abs_vjp']/scale;e['sum_vjp_scaled']=e['sum_vjp_abs']/scale
  for k,w in e.items():stats[k]=max(stats[k],w)
  a['error']=e;r['variants'].append(a)
 rows.append(r)
raw=json.dumps(tr,separators=(',',':')).encode();D.joinpath('native_frames.json').write_bytes(raw)
numeric=json.dumps(rows,separators=(',',':')).encode();D.joinpath('numeric_rows.json').write_bytes(numeric)
print(json.dumps({'native_frames':len(tr),'accepted':sum(t['rc']==0 for t in tr),'rejected':sum(t['rc']!=0 for t in tr),'zero_mismatch':True,'native_raw_sha256':h(raw),'text_sha256':h(text),'cubin_sha256':h(ref),'scaffold_sha256':h(sc),'numeric_rows':len(rows),'numeric_components':len(rows)*32,'proxy_variants':4,'numeric_raw_sha256':h(numeric),'error_maxima':stats,'scope':'finite-domain CPU exact binary32 elementary ops and high-precision proxy with arbitrary diagnostic ±4 EX2 / ±2 RCP raw neighbors (not certified bounds or GPU behavior)'},indent=2))

