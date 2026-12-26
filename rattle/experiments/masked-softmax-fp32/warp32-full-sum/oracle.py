# SPDX-License-Identifier: Apache-2.0
import subprocess,struct,random,json,hashlib
from pathlib import Path
from fp32 import add,val,toword
def h(b):return hashlib.sha256(b).hexdigest()
D=Path('.');ref=(D/'warp_sum.cubin').read_bytes();text=ref[1536:1920]
tr=[]
def call(f):
 r=subprocess.run(['./warp_direct.elf'],input=f,capture_output=True,timeout=2)
 tr.append({'frame':f.hex(),'rc':r.returncode,'out':r.stdout.hex()});return r
def words(mode,*a):return bytes([mode])+b''.join(struct.pack('>I',x) for x in a)
r=call(b'\0');assert r.returncode==0 and r.stdout==text and len(text)==384
D.joinpath('direct_text.bin').write_bytes(r.stdout)
sc=bytearray(ref);sc[1536:1920]=bytes(384);D.joinpath('zero_text_scaffold.hex').write_text(sc.hex()+'\n')
rgen=random.Random(32321)
def split(n):return [n>>32,n&0xffffffff]
def allowed(x,y,b,t,m):return b==1 and t==32 and m==0xffffffff and 0<x<=2**64-129 and 0<y<=2**64-129 and x%4==y%4==0 and (x+128<=y or y+128<=x)
for i in range(600):
 if i<80:
  x=[0,1,4,128,0xfffffffffffffe00,0xffffffffffffff80,0xffffffffffffff84,0xfffffffffffffffc][i%8];y=[4,128,132,256,0xfffffffffffffe80,0xfffffffffffffefc,0xfffffffffffffff8,0x1000][(i//8)%8]
 else:x=rgen.randrange(1,1<<30)*4;y=x+rgen.choice([0,4,124,128,132,256])
 b,t,m=(1,32,0xffffffff) if i%5 else (rgen.choice([0,1,2]),rgen.choice([31,32,33]),rgen.choice([0xffffffff,0xfffffffe]))
 r=call(words(1,*split(x),*split(y),b,t,m));assert r.returncode==(0 if allowed(x,y,b,t,m) else 1) and not r.stdout
for k in range(6):
 for lane in range(34):
  for w in (0,0x80000000,1,0x49800000,0xc9800000,0x49800001,0x7fc00000):
   good=k<5 and lane<32 and w&0x7fffffff<=0x49800000
   r=call(words(2,k,lane,w));assert r.returncode==(0 if good else 1) and r.stdout==(bytes([16>>k,lane*4]) if good else b'')
for f in (b'',b'\0\0',b'\1',b'\2',b'\xff',words(2,0,0,0)+b'\0'):
 r=call(f);assert r.returncode==1 and not r.stdout
rows=[]
def tree(x,ds):
 a=x.copy();s=[{i} for i in range(32)];stages=[]
 for d in ds:
  for i in range(32):assert not s[i]&s[i^d]
  a,s=[add(a[i],a[i^d]) for i in range(32)],[s[i]|s[i^d] for i in range(32)]
  stages.append([f'{w:08x}' for w in a])
 assert all(z==set(range(32)) for z in s);return a,stages
for i in range(80):
 x=[toword(rgen.uniform(-2**20,2**20)) for _ in range(32)]
 if i==0:x=[0x49800000]+[0x3d000000]*30+[0xc9800000]
 if i==1:x=[1]*32
 if i==2:x=[0x49800000]*32
 if i==3:x=[0x80000000]*32
 if i==4:x=[0x49800000,0xc9800000]*16
 a,st=tree(x,[16,8,4,2,1]);alt,_=tree(x,[1,2,4,8,16])
 exact=float(sum(map(val,x)));assert len(set(a))==1
 rows.append({'name':i,'inputs':[f'{w:08x}' for w in x],'stages':st,'exact_represented_sum':exact,'output':f'{a[0]:08x}','ascending_output':f'{alt[0]:08x}','absolute_error':abs(float(val(a[0]))-exact)})
raw=json.dumps(tr,separators=(',',':')).encode();D.joinpath('native_frames.json').write_bytes(raw)
D.joinpath('numeric_rows.json').write_text(json.dumps(rows,separators=(',',':')))
print(json.dumps({'native_frames':len(tr),'accepted':sum(t['rc']==0 for t in tr),'rejected':sum(t['rc']!=0 for t in tr),'raw_sha256':h(raw),'zero_mismatch':True,'text_sha256':h(text),'cubin_sha256':h(ref),'scaffold_sha256':h(sc),'numeric_rows':len(rows),'numeric_RN_additions':len(rows)*32*5,'ascending_descending_different':sum(r['ascending_output']!=r['output'] for r in rows),'max_absolute_error':max(r['absolute_error'] for r in rows)},indent=2))

