# SPDX-License-Identifier: Apache-2.0
import subprocess,struct,json,hashlib,random
from pathlib import Path
from fp32 import val,rne
F=Path('.');rng=random.Random(323233)
tr=[];pairs=[];expected=[];counts={'add':0,'sub':0,'far':0,'cancel':0}
def call(b,rc,w=b''):
 r=subprocess.run(['./f32_add.elf'],input=b,capture_output=True,timeout=2)
 assert r.returncode==rc and r.stdout==w,(b.hex(),r.returncode,r.stdout.hex(),rc,w.hex())
 tr.append({'frame':b.hex(),'rc':r.returncode,'out':r.stdout.hex()})
def words(m,*a):return bytes([m])+b''.join(struct.pack('>I',x) for x in a)
def pair(m,a,b):
 if (a&0x7fffffff)>=0x7f800000 or (b&0x7fffffff)>=0x7f800000:
  call(words(m,a,b),1);return
 z=b^(0x80000000 if m else 0)
 v=val(a)+val(z)
 q=rne(v,a==z==0x80000000)
 call(words(m,a,b),0,struct.pack('<Q',q));pairs.append((m,a,b));expected.append(q)
 counts['sub' if m else 'add']+=1
 counts['far']+=int(abs(max(1,(a>>23)&255)-max(1,(b>>23)&255))>31)
 counts['cancel']+=int(v==0 and ((a|b)&0x7fffffff)!=0)
base=[0,1,2,3,0x007ffffe,0x007fffff,0x00800000,0x00800001,0x01000000,0x2f000000,0x33800000,0x3f000000,0x3f7fffff,0x3f800000,0x3f800001,0x3fffffff,0x40000000,0x4f000000,0x7f000000,0x7f7ffffe,0x7f7fffff,0x7f800000,0x7fc00000,0x7f800001]
for a in base:
 for b in base:
  for sa,sb in [(0,0),(0x80000000,0),(0,0x80000000),(0x80000000,0x80000000)]:
   for m in (0,1):pair(m,a^sa,b^sb)
for i in range(1800):pair(i%2,rng.getrandbits(32),rng.getrandbits(32))
# Deliberately near equal exponents, severe cancellation, guard/sticky/tie
# gaps, subnormal boundary, signed zero, overflow and far exponent branch.
for i in range(700):
 ea=rng.choice([0,1,2,30,31,32,125,126,127,128,129,252,253,254]);eb=max(0,min(254,ea+rng.choice([-33,-32,-31,-25,-24,-23,-1,0,1,23,24,25,31,32,33])))
 a=(ea<<23)|rng.choice([0,1,2,0x3fffff,0x400000,0x7ffffe,0x7fffff]);b=(eb<<23)|rng.choice([0,1,2,0x7ffffe,0x7fffff,rng.getrandbits(23)])
 pair(i%2,a^(rng.randrange(2)<<31),b^(rng.randrange(2)<<31))
for a,b in [(0x3f800000,0x33800000),(0x3f800001,0x33800000),(0x3f800000,0x33000000),(0x3f800000,0x2f800000),(0x00800000,1),(0x007fffff,1),(0x7f7fffff,0x7f7fffff),(0x3f800001,0x3f800000)]:
 for m in (0,1):pair(m,a,b)
for k in range(57):call(words(2,k),0,struct.pack('<Q',1<<k))
for k in range(32):
 for a in [0,1,0x7fffff,0x800000,0xffffff,rng.randrange(1<<24)]:
  call(words(3,a,k),0,struct.pack('<Q',a<<k))
for f in [b'',b'\0',b'\0'+b'\0'*9,b'\1',words(2,57),words(3,1<<24,0),words(3,0,32),b'\xff']:
 call(f,1)
data=b''.join(struct.pack('<III',m,a,b) for m,a,b in pairs)
r=subprocess.run(['./hardware_add'],input=data,capture_output=True,check=True,timeout=4)
assert len(r.stdout)==4*len(pairs)
got=list(struct.unpack('<%dI'%len(pairs),r.stdout))
assert got==expected,[(i,f'{got[i]:08x}',f'{expected[i]:08x}',pairs[i]) for i in range(len(got)) if got[i]!=expected[i]][:10]
raw=json.dumps(tr,separators=(',',':')).encode();F.joinpath('native_frames.json').write_bytes(raw)
F.joinpath('hardware_inputs.bin').write_bytes(data);F.joinpath('hardware_outputs.bin').write_bytes(r.stdout)
receipt={'actual_native_frames':len(tr),'accepted':sum(t['rc']==0 for t in tr),'rejected':sum(t['rc']!=0 for t in tr),'finite_add_sub_pairs':len(pairs),'hardware_addss_subss_pairs':len(got),'mismatches':0,'categories':counts,'output_zero':sum((v&0x7fffffff)==0 for v in got),'output_negative_zero':sum(v==0x80000000 for v in got),'output_subnormal':sum(0<(v&0x7fffffff)<0x00800000 for v in got),'output_overflow_inf':sum((v&0x7fffffff)==0x7f800000 for v in got),'native_sha256':hashlib.sha256(raw).hexdigest(),'hardware_input_sha256':hashlib.sha256(data).hexdigest(),'hardware_output_sha256':hashlib.sha256(r.stdout).hexdigest(),'hardware_policy':'x86 SSE binary32 addss/subss, RN ties-even, MXCSR FTZ/DAZ disabled, finite input only'}
print(json.dumps(receipt,indent=2))

