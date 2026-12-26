# SPDX-License-Identifier: Apache-2.0
import subprocess,struct,json,hashlib,random
from pathlib import Path
from fp32 import val,rne
F=Path('.');rng=random.Random(323232)
tr=[];pairs=[];expected=[]
def call(b,rc,w=b''):
 r=subprocess.run(['./f32_mul.elf'],input=b,capture_output=True,timeout=2)
 assert r.returncode==rc and r.stdout==w,(b.hex(),r.returncode,r.stdout.hex(),rc,w.hex())
 tr.append({'frame':b.hex(),'rc':r.returncode,'out':r.stdout.hex()})
def words(m,*a):return bytes([m])+b''.join(struct.pack('>I',x) for x in a)
def pair(a,b):
 if (a&0x7fffffff)>=0x7f800000 or (b&0x7fffffff)>=0x7f800000:
  call(words(0,a,b),1);return
 q=rne(val(a)*val(b),bool((a^b)&0x80000000))
 call(words(0,a,b),0,struct.pack('<Q',q));pairs.append((a,b));expected.append(q)
# Cross-product boundaries: signed zeros, subnormals, normal carry, largest
# finite, rounding ties, overflow, and explicit nonfinite rejection.
base=[0,1,2,3,0x003fffff,0x00400000,0x007ffffe,0x007fffff,0x00800000,0x00800001,0x01000000,0x33800000,0x3effffff,0x3f000000,0x3f000001,0x3f7fffff,0x3f800000,0x3f800001,0x3ffffffe,0x3fffffff,0x40000000,0x7effffff,0x7f000000,0x7f7ffffe,0x7f7fffff,0x7f800000,0x7fc00000,0x7f800001]
for i,a in enumerate(base):
 for j,b in enumerate(base):
  for sa,sb in [(0,0),(0x80000000,0),(0,0x80000000),(0x80000000,0x80000000)]:
   pair(a^sa,b^sb)
for i in range(1800):
 a=rng.getrandbits(32);b=rng.getrandbits(32);pair(a,b)
# Deliberately exponent-stratified edge cases.
for i in range(600):
 ea=rng.choice([0,1,2,125,126,127,128,129,252,253,254]);eb=rng.choice([0,1,2,125,126,127,128,129,252,253,254])
 a=(ea<<23)|rng.choice([0,1,2,0x3fffff,0x400000,0x7ffffe,0x7fffff]);b=(eb<<23)|rng.getrandbits(23);pair(a,b)
# Explicit normal rounding carry, overflow carry, subnormal carry.
for a,b in [(0x3f800001,0x3ffffffe),(0x7f000001,0x3ffffffe),(0x007fffff,0x3f800001),(0x00800000,0x3f7fffff),(0x00000001,0x3f000000),(0x00000003,0x3f000000)]:
 for sa,sb in [(0,0),(0x80000000,0),(0,0x80000000),(0x80000000,0x80000000)]:pair(a^sa,b^sb)
# Exact product grid boundaries and powers.
def halves(n):return [n>>32,n&0xffffffff]
for k in range(49):call(words(2,k),0,struct.pack('<Q',1<<k))
for k in range(48):
 for p in sorted(set([1<<k,(1<<k)+1,(1<<(k+1))-1])):
  if p<1<<48:call(words(1,*halves(p)),0,struct.pack('<Q',p.bit_length()-1))
for _ in range(700):
 d=rng.randrange(1,1<<24)
 q=rng.randrange(0,1<<23);p=q*d+rng.choice([0,d//2,max(0,d//2-1),min(d-1,d//2+1),d-1])
 if p>=1<<48:continue
 a,b=divmod(p,d);want=a+int(2*b>d or (2*b==d and a%2==1))
 call(words(3,*halves(p),*halves(d)),0,struct.pack('<Q',want))
for f in [b'',b'\0',b'\0'+b'\0'*9,words(1,65536,0),words(1,0,0),words(2,49),words(3,0,0,0,0),b'\xff']:
 call(f,1)
data=b''.join(struct.pack('<II',a,b) for a,b in pairs)
r=subprocess.run(['./hardware_mul'],input=data,capture_output=True,check=True,timeout=4)
assert len(r.stdout)==4*len(pairs)
got=list(struct.unpack('<%dI'%len(pairs),r.stdout))
assert got==expected,[(i,f'{got[i]:08x}',f'{expected[i]:08x}',pairs[i]) for i in range(len(got)) if got[i]!=expected[i]][:10]
raw=json.dumps(tr,separators=(',',':')).encode();F.joinpath('native_frames.json').write_bytes(raw)
F.joinpath('hardware_inputs.bin').write_bytes(data);F.joinpath('hardware_outputs.bin').write_bytes(r.stdout)
receipt={'actual_native_frames':len(tr),'accepted':sum(t['rc']==0 for t in tr),'rejected':sum(t['rc']!=0 for t in tr),'finite_mul_pairs':len(pairs),'hardware_mulss_pairs':len(got),'mismatches':0,'output_zero':sum((v&0x7fffffff)==0 for v in got),'output_negative_zero':sum(v==0x80000000 for v in got),'output_subnormal':sum(0<(v&0x7fffffff)<0x00800000 for v in got),'output_overflow_inf':sum((v&0x7fffffff)==0x7f800000 for v in got),'native_sha256':hashlib.sha256(raw).hexdigest(),'hardware_input_sha256':hashlib.sha256(data).hexdigest(),'hardware_output_sha256':hashlib.sha256(r.stdout).hexdigest(),'hardware_policy':'CPU x86 SSE binary32 round-to-nearest/ties-even, MXCSR FTZ and DAZ disabled, no fast math; finite input only'}
print(json.dumps(receipt,indent=2))

