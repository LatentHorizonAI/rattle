# SPDX-License-Identifier: Apache-2.0
# Independent CPU model of per-stage SM75 topology, not hardware execution.
import subprocess,struct,random,json,hashlib,re
from pathlib import Path
from fp32 import *
tr=[];rng=random.Random(25632)
def call(m,*args):
 b=bytes([m])+b''.join(struct.pack('>I',a) for a in args)
 r=subprocess.run(['./block_bounds.elf'],input=b,capture_output=True,timeout=2)
 tr.append({'frame':b.hex(),'rc':r.returncode,'out':r.stdout.hex()});return r
def check(m,args,expected,rc=0):
 r=call(m,*args);assert r.returncode==rc and r.stdout==expected,(args,r.returncode,r.stdout.hex(),expected.hex())
lines=Path('block_softmax.disasm.txt').read_text().splitlines()
ref=[]
for i,l in enumerate(lines):
 m=re.search(r'@!P0 STS \[R(\d+)\], R(\d+) ;.*?0x([\da-f]+)',l)
 if not m:continue
 b=re.search(r'BAR.SYNC 0x0 ;.*?0x([\da-f]+)',lines[i+2]);assert b
 a=re.search(r'LDS.U R(\d+), \[R(\d+)\] ;.*?0x([\da-f]+)',lines[i+4]);assert a
 slots=[]
 for j,lo in [(i,int(m[3],16)),(i+2,int(b[1],16)),(i+4,int(a[3],16))]:
  hi=int(re.search(r'0x([\da-f]+)',lines[j+1])[1],16);slots.extend([lo,hi])
 args=[int(m[1]),int(m[2]),int(a[2]),int(a[1])]
 check(0,args,struct.pack('<6Q',*slots));ref.append({'args':args,'words':[f'{w:016x}' for w in slots]})
assert len(ref)==3
for i in range(400):
 a,b,c,d=[rng.randrange(18) for _ in range(4)]
 # Independent byte positions.
 lo1=bytes([0x88,0x83,0,a,b,0,0,0]);lo2=bytes.fromhex('1d7b000000000000');lo3=bytes([0x84,0x79,d,c,0,0,0,0])
 check(0,[a,b,c,d],lo1+struct.pack('<Q',0x000fe80000000800)+lo2+struct.pack('<Q',0x000fea0000000000)+lo3+struct.pack('<Q',0x000e280000001800))
writers=[]
for t in range(256):
 w=t//32*4 if t%32==0 else 256;rd=(t%8)*4;off=t*8
 check(1,[t],struct.pack('<3Q',w,rd,off))
 if w<32:writers.append(w)
assert sorted(writers)==list(range(0,32,4))
for a in range(8):
 for b in range(8):
  for p in range(3):
   for e in range(3):check(2,[a,b,p,e],bytes([int(a!=b),3*p+e]))
for n in (0,255,256,257):
 for t in (0,255,256,257):
  for a in (0,255,256,257):check(3,[n,t,a],b'',0 if n==t==a==256 else 1)
for mode,args in [(0,[18,0,0,0]),(0,[0,18,0,0]),(0,[0,0,18,0]),(0,[0,0,0,18]),(1,[256]),(2,[8,0,0,0]),(2,[0,8,0,0]),(2,[0,0,3,0]),(2,[0,0,0,3])]:check(mode,args,b'',1)
def maxword(a,b):
 if val(a)>val(b):return a
 if val(b)>val(a):return b
 return a&b
def local(xs,ds,op):
 a=xs.copy();seq=[]
 for d in ds:
  a=[op(a[i],a[i^d]) for i in range(len(a))];seq.append(a)
 assert len(set(a))==1;return a[0],seq
def twolevel(xs,op):
 p=[];ls=[]
 for w in range(8):
  v,s=local(xs[w*32:(w+1)*32],[16,8,4,2,1],op);p.append(v);ls.append(s)
 v,ss=local(p,[4,2,1],op);return v,{'warp_partials':p,'local_stages':ls,'crosswarp_stages':ss}
def adjacent(xs,op):
 a=xs.copy()
 for d in (1,2,4,8,16,32,64,128):
  for i in range(0,256,2*d):a[i]=op(a[i],a[i+d])
 return a[0],None
def sequential(xs,op):
 a=xs[0]
 for w in xs[1:]:a=op(a,w)
 return a,None
def model(x,g,reduce):
 m,ms=reduce(x,maxword);t=[mul(sub(a,m),LOG2E) for a in x]
 z=[(a&SIGN if 0<(a&0x7fffffff)<0x800000 else a) for a in t];exp=[exp_proxy(a) for a in z]
 s,ss=reduce(exp,add);p=[mul(a,recip(s)) for a in exp]
 terms=[mul(a,b) for a,b in zip(p,g)];dot,ds=reduce(terms,add)
 v=[mul(a,sub(b,dot)) for a,b in zip(p,g)]
 return {'max':m,'max_stages':ms,'exp':exp,'sum':s,'sum_stages':ss,'p':p,'dot':dot,'dot_stages':ds,'v':v}
def ideal(x,g):
 with localcontext() as c:
  c.prec=90;m=max(map(val,x));a=[de(val(w)-m).exp() for w in x];s=sum(a);p=[w/s for w in a];dot=sum(q*de(val(w)) for q,w in zip(p,g));return p,[q*(de(val(w))-dot) for q,w in zip(p,g)]
rows=[]
for i in range(18):
 x=[toword(rng.uniform(-32,32)) for _ in range(256)];g=[toword(rng.uniform(-2**20,2**20)) for _ in range(256)]
 if i==0:x=[0]+[0xc1902cb3]*255;g=[0]*256
 if i==1:x=[0xc1902cb3]*255+[0];g=[0]*256
 if i==2:x=[0]*256;g=[0x49800000]+[0x3d000000]*254+[0xc9800000]
 if i==3:x=[0x42000000,0xc2000000]*128;g=[0x49800000,0xc9800000]*128
 if i==4:x=[0,1,0x80000000,0x80000001]*64;g=[1,0x80000001,0,0x80000000]*64
 if i==5:x=[0]*256;g=[0]*256
 if i==6:x=[0x3f800000]*256;g=[0x49800000]*256
 ip,iv=ideal(x,g);scale=max(1,max(abs(float(val(w))) for w in g));row={'id':i,'x':x,'g':g}
 for name,fn in [('multiwarp',twolevel),('adjacent',adjacent),('sequential',sequential)]:
  a=model(x,g,fn);p=a['p'];v=a['v'];a['error']={'p_abs':max(abs(float(val(w))-float(q)) for w,q in zip(p,ip)),'vjp_abs':max(abs(float(val(w))-float(q)) for w,q in zip(v,iv)),'p_sum':abs(float(sum(map(val,p)))-1),'vjp_sum_abs':abs(float(sum(map(val,v))))}
  a['error']['vjp_scaled']=a['error']['vjp_abs']/scale;a['error']['vjp_sum_scaled']=a['error']['vjp_sum_abs']/scale
  row[name]=a
 rows.append(row)
assert val(rows[0]['sequential']['sum'])==1
assert float(val(rows[0]['adjacent']['sum']))==1.0000038146972656
assert float(val(rows[2]['sequential']['dot']))==0
assert float(val(rows[2]['adjacent']['dot']))==0.030517578125
raw=json.dumps(tr,separators=(',',':')).encode();Path('native_frames.json').write_bytes(raw)
nr=json.dumps(rows,separators=(',',':')).encode();Path('numeric_rows.json').write_bytes(nr)
print(json.dumps({'native_frames':len(tr),'accepted':sum(r['rc']==0 for r in tr),'rejected':sum(r['rc']!=0 for r in tr),'zero_mismatch':True,'reference_exchange_slots':ref,'native_sha256':hashlib.sha256(raw).hexdigest(),'numeric_rows':len(rows),'numeric_components_each_topology':len(rows)*256,'numeric_sha256':hashlib.sha256(nr).hexdigest(),'controls':[{name:{'sum':float(val(r[name]['sum'])),'dot':float(val(r[name]['dot'])),'error':r[name]['error']} for name in ('multiwarp','adjacent','sequential')} for r in rows[:3]],'scope':'CPU exact elementary binary32 RNE + high precision EX2/RCP proxy, not actual SFU/device model or timing'},indent=2))

