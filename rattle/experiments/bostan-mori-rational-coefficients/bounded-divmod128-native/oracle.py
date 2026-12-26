#!/usr/bin/env python3
# Python arbitrary integer divmod/gcd independent of restoring algorithm.
import hashlib,json,math,pathlib,random,struct,subprocess
M=(1<<128)-1;R=random.Random(128257);seen=set();frames=[];stats={'valid_divmod':0,'valid_gcd':0,'zero_divisor_reject':0,'malformed_reject':0,'division_identity':0,'exact_division':0,'max_magnitude':0,'fibonacci_cases':0,'gcd_reduction_divisions':0,'large_divisor':0}
def mag(x):
 assert 0<=x<=M
 return b'\0'+b''.join(struct.pack('>H',(x>>(16*i))&65535) for i in range(8))
def frame(op,a,b):return bytes([op])+mag(a)+mag(b)
def query(raw,want,label,op=None,a=None,b=None):
 if raw in seen:return False
 seen.add(raw);r=subprocess.run(['./div128.elf'],input=raw,capture_output=True,timeout=2)
 assert r.returncode==0 and r.stdout==want and not r.stderr,(label,raw.hex(),want.hex(),r.returncode,r.stdout.hex(),r.stderr)
 frames.append([label,raw.hex(),want.hex(),r.stdout.hex()])
 if op is None:stats['malformed_reject']+=1;return True
 if a==M or b==M:stats['max_magnitude']+=1
 if op==1:
  if b==0:stats['zero_divisor_reject']+=1
  else:
   q,rem=divmod(a,b);assert q*b+rem==a and 0<=rem<b
   stats['valid_divmod']+=1;stats['division_identity']+=1;stats['exact_division']+=rem==0;stats['large_divisor']+=b>=1<<127
   if label=='gcd-reduction':stats['gcd_reduction_divisions']+=1
 else:stats['valid_gcd']+=1;stats['fibonacci_cases']+=label=='fibonacci'
 return True
def test(op,a,b,label='random'):
 if op==1:
  want=b'\0' if b==0 else b'\1'+mag(a//b)+mag(a%b)
 else:want=b'\1'+mag(math.gcd(a,b))
 return query(frame(op,a,b),want,label,op,a,b)
edges={0,1,2,3,M,M-1,1<<127,(1<<127)+1,(1<<127)-1}
for k in range(1,8):
 for a in [1<<(16*k),(1<<(16*k))-1,(1<<(16*k))+1]:edges.add(a)
for a in sorted(edges):
 for b in sorted(edges):
  for op in [1,2]:test(op,a,b,'edge-grid')
# Every bit-boundary divisor and neighboring numerator, exact quotient/remainder.
for k in range(1,128):
 b=1<<k
 for a in [b-1,b,b+1,M]:
  test(1,a,b,'bit-boundary')
# Consecutive Fibonacci pairs (near-worst Euclidean chains) including maximum fit.
fib=[0,1]
while fib[-1]+fib[-2]<=M:fib.append(fib[-1]+fib[-2])
for i in range(2,len(fib)):
 if i>=20 or i%4==0:
  test(2,fib[i],fib[i-1],'fibonacci')
  test(2,fib[i-1],fib[i],'fibonacci')
  test(1,fib[i],fib[i-1],'fibonacci-div')
for k in range(600):
 a=R.getrandbits(R.randrange(129));b=R.getrandbits(R.randrange(129))
 for op in [1,2]:test(op,a,b)
 g=math.gcd(a,b)
 if g>0:
  assert a%g==b%g==0
  test(1,a,g,'gcd-reduction');test(1,b,g,'gcd-reduction')
# Multiples with planted common divisor, varied high bits.
for _ in range(100):
 g=R.getrandbits(R.randrange(1,100)) or 1
 a=g*R.randrange(M//g+1);b=g*R.randrange(M//g+1)
 test(2,a,b,'common-factor')
 d=math.gcd(a,b)
 if d:test(1,a,d,'gcd-reduction');test(1,b,d,'gcd-reduction')
# Malformed sign/mode/length rejects including signed zero.
f=frame(1,M,3)
for i in range(len(f)):query(f[:i],b'\0','truncated')
for raw in [f+b'\0',b'\0'+f[1:],b'\3'+f[1:],f[:1]+b'\1'+f[2:],f[:18]+b'\1'+f[19:],b'\2\1'+b'\0'*16+mag(0),f[:1]+b'\2'+f[2:]]:
 query(raw,b'\0','malformed')
data=json.dumps(frames,separators=(',',':')).encode();pathlib.Path('frames.json').write_bytes(data)
print(json.dumps({**stats,'frames':len(frames),'mismatches':0,'max_fibonacci_pair_bits':[fib[-1].bit_length(),fib[-2].bit_length()],'max_fibonacci_index':len(fib)-1,'frames_sha256':hashlib.sha256(data).hexdigest(),'elf_sha256':hashlib.sha256(pathlib.Path('div128.elf').read_bytes()).hexdigest()},indent=2))
