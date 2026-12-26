# SPDX-License-Identifier: Apache-2.0
import subprocess,struct,random,json,hashlib
from pathlib import Path
D=Path('.');ref=(D/'block_softmax.cubin').read_bytes();text=ref[1792:3200]
h=lambda b:hashlib.sha256(b).hexdigest();tr=[]
def call(f):
 r=subprocess.run(['./block_direct.elf'],input=f,capture_output=True,timeout=2)
 tr.append({'frame':f.hex(),'rc':r.returncode,'out':r.stdout.hex()});return r
def words(mode,*a):return bytes([mode])+b''.join(struct.pack('>I',x) for x in a)
def check(mode,args,expected,rc=0):
 r=call(words(mode,*args));assert r.returncode==rc and r.stdout==expected,(mode,args,r.returncode,r.stdout.hex(),expected.hex())
r=call(b'\0');assert r.returncode==0 and r.stdout==text and len(text)==1408
D.joinpath('direct_text.bin').write_bytes(r.stdout)
sc=bytearray(ref);sc[1792:3200]=bytes(1408);D.joinpath('zero_text_scaffold.hex').write_text(sc.hex()+'\n')
# Independent five actual LOP3/SHF references, including distinct pred/body forms.
for slot,args in [(5,[255,5,31,0,192,255,0x40fe4]),(7,[6,6,28,14,226,255,0xfe2])]:
 check(3,args,text[slot*16:(slot+1)*16])
for slot,args in [(6,[6,5,2,6,255,0xfc8]),(16,[4,255,5,278,5,0xfc8]),(17,[4,4,2,6,255,0xfe4])]:
 check(4,args,text[slot*16:(slot+1)*16])
rng=random.Random(256088)
for _ in range(400):
 rd=rng.randrange(256);rs=rng.randrange(18);im=rng.randrange(32);pr=rng.randrange(16);lut=rng.randrange(256);rhs=rng.randrange(256);ctl=rng.randrange(1<<24)
 lo=bytes([0x12,0x78,rd,rs,im,0,0,0]);hi=bytes([rhs,lut,0x80|pr,7,0])+ctl.to_bytes(3,'little')
 check(3,[rd,rs,im,pr,lut,rhs,ctl],lo+hi)
for _ in range(400):
 rd=rng.randrange(18);rs=rng.randrange(256);im=rng.randrange(32);m=rng.randrange(512);rhs=rng.randrange(256);ctl=rng.randrange(1<<24)
 lo=bytes([0x19,0x78,rd,rs,im,0,0,0]);hi=bytes([rhs,m%256,m//256,0,0])+ctl.to_bytes(3,'little')
 check(4,[rd,rs,im,m,rhs,ctl],lo+hi)
def split(n):return [n>>32,n&0xffffffff]
def allowed(x,y,b,t,m):return b==1 and t==256 and m==0xffffffff and 0<x<=2**64-2049 and 0<y<=2**64-2049 and x%8==y%8==0 and (x+2048<=y or y+2048<=x)
for i in range(500):
 if i<64:
  x=[0,1,8,128,2048,2**64-4096,2**64-2048,2**64-8][i%8];y=[8,2048,2056,4096,2**64-4096,2**64-2056,2**64-8,0x1000][(i//8)%8]
 else:x=rng.randrange(1,1<<30)*8;y=x+rng.choice([0,8,2040,2048,2056,4096])
 b,t,m=(1,256,0xffffffff) if i%5 else (rng.choice([0,1,2]),rng.choice([255,256,257]),rng.choice([0xffffffff,0xfffffffe]))
 check(1,[*split(x),*split(y),b,t,m],b'',0 if allowed(x,y,b,t,m) else 1)
for lane in range(256):
 for k in range(5):
  check(2,[k,lane,0x42000000,0x49800000],bytes([16>>k])+struct.pack('<Q',lane*8))
for k,lane,w,g in [(5,0,0,0),(0,256,0,0),(0,0,0x42000001,0),(0,0,0,0x49800001),(0,0,0x7fc00000,0),(0,0,0,0xff800000)]:
 check(2,[k,lane,w,g],b'',1)
for mode,args in [(3,[256,0,0,0,0,0,0]),(3,[0,18,0,0,0,0,0]),(3,[0,0,32,0,0,0,0]),(3,[0,0,0,16,0,0,0]),(3,[0,0,0,0,256,0,0]),(4,[18,0,0,0,0,0]),(4,[0,256,0,0,0,0]),(4,[0,0,32,0,0,0]),(4,[0,0,0,512,0,0]),(4,[0,0,0,0,256,0]),(4,[0,0,0,0,0,1<<24])]:
 check(mode,args,b'',1)
for f in (b'',b'\0\0',b'\1',b'\2',b'\xff',words(2,0,0,0,0)+b'\0'):
 r=call(f);assert r.returncode==1 and not r.stdout
# Separately enumerate logical LUT/shift addressing for all 256 TIDs.
def lut(a,b,c,code):
 return sum(((code>>((((a>>i)&1)*4)+(((b>>i)&1)*2)+((c>>i)&1)))&1)<<i for i in range(32))
for t in range(256):
 predicate=lut(t,31,0,0xc0)!=0
 reader=lut(t<<2,28,0,0xe2);writer=(t>>5)<<2
 assert predicate==(t%32!=0) and reader==(t%8)*4 and writer==(t//32)*4
raw=json.dumps(tr,separators=(',',':')).encode();D.joinpath('native_frames.json').write_bytes(raw)
print(json.dumps({'actual_external_frames':len(tr),'accepted':sum(t['rc']==0 for t in tr),'rejected':sum(t['rc']!=0 for t in tr),'mismatches':0,'new_lop3_shf_reference_slots':5,'new_parametric_fields':800,'all_lane_address_stage_frames':1280,'logical_lut_address_cases':256,'native_sha256':h(raw),'text_sha256':h(text),'cubin_sha256':h(ref),'scaffold_sha256':h(sc),'prior_identical_text_cpu_model_sha256':'0e3171f4f60bb0efe27e9b278745acf7e81e122af3830cf22341d69162f9c5c6','prior_model_not_repeated':True},indent=2))

