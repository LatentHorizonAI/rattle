# SPDX-License-Identifier: Apache-2.0
import subprocess,struct,json,hashlib,random
from pathlib import Path
from fractions import Fraction
from fp32 import val,rne
F=Path('.');rng=random.Random(323234)
tr=[];pairs=[];expected=[];reasons={'zero_divisor':0,'nonfinite':0}
def call(b,rc,w=b''):
 r=subprocess.run(['./f32_div.elf'],input=b,capture_output=True,timeout=2)
 assert r.returncode==rc and r.stdout==w,(b.hex(),r.returncode,r.stdout.hex(),rc,w.hex())
 tr.append({'frame':b.hex(),'rc':r.returncode,'out':r.stdout.hex()})
def words(m,*a):return bytes([m])+b''.join(struct.pack('>I',x) for x in a)
def pair(a,b):
 if (a&0x7fffffff)>=0x7f800000 or (b&0x7fffffff)>=0x7f800000:
  call(words(0,a,b),1);reasons['nonfinite']+=1;return
 if (b&0x7fffffff)==0:
  call(words(0,a,b),1);reasons['zero_divisor']+=1;return
 q=rne(val(a)/val(b),bool((a^b)&0x80000000))
 call(words(0,a,b),0,struct.pack('<Q',q));pairs.append((a,b));expected.append(q)
base=[0,1,2,3,0x003fffff,0x00400000,0x007ffffe,0x007fffff,0x00800000,0x00800001,0x01000000,0x33800000,0x3effffff,0x3f000000,0x3f000001,0x3f7fffff,0x3f800000,0x3f800001,0x3ffffffe,0x3fffffff,0x40000000,0x7effffff,0x7f000000,0x7f7ffffe,0x7f7fffff,0x7f800000,0x7fc00000,0x7f800001]
for a in base:
 for b in base:
  for sa,sb in [(0,0),(0x80000000,0),(0,0x80000000),(0x80000000,0x80000000)]:pair(a^sa,b^sb)
for i in range(1800):pair(rng.getrandbits(32),rng.getrandbits(32))
for i in range(600):
 ea=rng.choice([0,1,2,125,126,127,128,129,252,253,254]);eb=rng.choice([0,1,2,125,126,127,128,129,252,253,254])
 a=(ea<<23)|rng.choice([0,1,2,0x3fffff,0x400000,0x7ffffe,0x7fffff]);b=(eb<<23)|rng.getrandbits(23);pair(a,b)
# Explicit underflow ties and minimum-normal/overflow edge.
for a,b in [(1,0x40000000),(3,0x40000000),(0x00800000,0x3f800001),(0x007fffff,0x3f7fffff),(0x7f7fffff,0x3f7fffff),(0x3f800001,0x3f800000),(0x3f800000,0x3f800001)]:
 for sa,sb in [(0,0),(0x80000000,0),(0,0x80000000),(0x80000000,0x80000000)]:pair(a^sa,b^sb)
for k in range(25):call(words(2,k),0,struct.pack('<Q',1<<k))
for k in range(24):
 for p in sorted(set([1<<k,(1<<k)+1,(1<<(k+1))-1])):
  if p<1<<24:call(words(1,p),0,struct.pack('<Q',p.bit_length()-1))
# Direct normalized quotient guard/control tests across rounding boundaries.
def fields(t):
 for rb in range(48):
  d=t-rb-254
  for ea in range(1,255):
   eb=ea-d
   if 1<=eb<=254:return rb,ea,eb
 raise AssertionError(t)
normalized=0
for t in (1,127,128,129,130,150,151,152,153,278,404,405,406,554):
 rb,ea,eb=fields(t)
 for n,d in [(1,1),(2,2),(3,2),(0x1000001,0x1000000),(0x1000003,0x1000000),(0x1ffffff,0x1000000),(0x1fffffd,0x1000000)]:
  for s in (0,1):
   q=Fraction(n,d)*Fraction(2)**(t-278)
   if s:q=-q
   z=rne(q,bool(s))
   call(words(3,n,d,rb,ea,eb,s),0,struct.pack('<Q',z));normalized+=1
for args in [(1,0,24,127,127,0),(1,2,24,127,127,0),(2,1,24,127,127,0),(1,1,48,127,127,0),(1,1,24,0,127,0),(1,1,24,127,255,0),(1,1,24,127,127,2)]:
 call(words(3,*args),1)
for f in [b'',b'\0',b'\0'+b'\0'*9,words(1,0),words(1,1<<24),words(2,25),b'\xff']:
 call(f,1)
data=b''.join(struct.pack('<II',a,b) for a,b in pairs)
r=subprocess.run(['./hardware_div'],input=data,capture_output=True,check=True,timeout=4)
assert len(r.stdout)==4*len(pairs)
got=list(struct.unpack('<%dI'%len(pairs),r.stdout))
assert got==expected,[(i,f'{got[i]:08x}',f'{expected[i]:08x}',pairs[i]) for i in range(len(got)) if got[i]!=expected[i]][:10]
raw=json.dumps(tr,separators=(',',':')).encode();F.joinpath('native_frames.json').write_bytes(raw)
F.joinpath('hardware_inputs.bin').write_bytes(data);F.joinpath('hardware_outputs.bin').write_bytes(r.stdout)
receipt={'actual_native_frames':len(tr),'accepted':sum(t['rc']==0 for t in tr),'rejected':sum(t['rc']!=0 for t in tr),'finite_nonzero_divisor_pairs':len(pairs),'hardware_divss_pairs':len(got),'direct_normalized_grid_cases':normalized,'rejection_categories':reasons,'mismatches':0,'output_zero':sum((v&0x7fffffff)==0 for v in got),'output_negative_zero':sum(v==0x80000000 for v in got),'output_subnormal':sum(0<(v&0x7fffffff)<0x00800000 for v in got),'output_overflow_inf':sum((v&0x7fffffff)==0x7f800000 for v in got),'native_sha256':hashlib.sha256(raw).hexdigest(),'hardware_input_sha256':hashlib.sha256(data).hexdigest(),'hardware_output_sha256':hashlib.sha256(r.stdout).hexdigest(),'hardware_policy':'x86 SSE binary32 divss, RNE, MXCSR FTZ/DAZ disabled, finite inputs and nonzero denominator only'}
print(json.dumps(receipt,indent=2))

