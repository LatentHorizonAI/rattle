#!/usr/bin/env python3
# Exact integer runtime oracle and independent rational Taylor enclosure.
# All real-exp conclusions conditional on the pinned standard analytic laws.
import hashlib,json,struct,subprocess,random,functools,pathlib
from fractions import Fraction as F
P=pathlib.Path('.');Q=1<<48;CAP=64*Q;K=48*Q;H=1<<192
sha=lambda b:hashlib.sha256(b).hexdigest()
assert sha((P/'ExpProof.antt').read_bytes())=='d04784b506bfcda3a8121d159a924e75fc2c15d2431d200754da87cb07601644'
assert sha((P/'replay_rows.json').read_bytes())=='9ce01aa0ce69d1f536bdb91ee70665329800c03013e799524342a0b3e68e8279'
def ceil(x):return -((-x.numerator)//x.denominator)
def down(x):return x.numerator//x.denominator
def cdiv(a,b):return (a+b-1)//b
def point(u,up):
 if u==0:return Q
 if u>=K:return 1 if up else 0
 k=0
 while u>Q*(1<<k):k+=1
 scale=1<<k
 # upper exp(-u) uses lower positive exponent and lower positive exp; lower reverses.
 a=u//scale if up else cdiv(u,scale)
 t=s=Q
 for j in range(1,18):
  t=t*a//(Q*j) if up else cdiv(t*a,Q*j)
  s+=t
 if not up:s+=2*cdiv(t*a,18*Q)
 v=cdiv(Q*Q,s) if up else Q*Q//s
 for _ in range(k):v=cdiv(v*v,Q) if up else v*v//Q
 return v
@functools.lru_cache(maxsize=8192)
def exact(u):
 if u==0:return F(1),F(1)
 # Intentional cutoff theorem: monotone exp, exp(1)>=2, exp addition.
 if u>=48:return F(0),F(1,Q)
 k=0
 while u>1<<k:k+=1
 a=u/(1<<k)
 # Wider, independent *exact rational* positive Taylor prefix and tail.
 t=s=F(1)
 for j in range(1,37):
  t=t*a/j;s+=t
 tail=2*t*a/37
 l=F(down(H/(s+tail)),H);h=F(ceil(H/s),H)
 for _ in range(k):l=F(down(l*l*H),H);h=F(ceil(h*h*H),H)
 return l,h
def bitsval(x):
 e=(x>>23)&255;f=x&0x7fffff
 assert e!=255
 a=F(f if e==0 else (1<<23)+f)
 p=-149 if e==0 else e-150
 return (-1 if x>>31 else 1)*a*(F(2)**p)
frames=[];widths=[];fallback=0
def invoke(lo,hi,good=True):
 raw=b'\0'+struct.pack('>QQ',lo%2**64,hi%2**64)
 r=subprocess.run(['./row_cert.elf'],input=raw,capture_output=True,timeout=2)
 assert (r.returncode==0)==good
 if good:
  expected=(point(hi,False),point(lo,True))
  assert r.stdout==struct.pack('<QQ',*expected),(lo,hi,expected,r.stdout.hex())
  a,b=expected;assert 0<=a<=b<=Q
  # Compare opposite ends with an independent tighter rigorous rational bound
  # unless the Q48 endpoint is the explicitly proven cutoff.
  A,B=exact(F(hi,Q)),exact(F(lo,Q))
  assert F(a,Q)<=A[0] and F(b,Q)>=B[1],(lo,hi,expected,A,B)
  widths.append(b-a)
 else:assert not r.stdout
 frames.append({'lo':lo,'hi':hi,'rc':r.returncode,'out':r.stdout.hex()})
 return expected if good else None
rows=json.loads((P/'replay_rows.json').read_bytes());captured=[]
for row in rows:
 x=[bitsval(int(v,16)) for v in row['x']];mx=max(x)
 ws=[];cuts=unit=0
 for v in x:
  u=mx-v
  # Huge input is intentionally mapped to the *proved cutoff class*, not
  # clipped to an ordinary numerical point. Its exact rational magnitude is kept.
  if u>=48:lo=hi=K;cuts+=1
  else:lo=down(u*Q);hi=ceil(u*Q)
  a,b=invoke(lo,hi)
  L,U=exact(u)
  assert F(a,Q)<=L and F(b,Q)>=U
  if not u:assert a==b==Q;unit+=1
  ws.append(b-a)
 captured.append({'row':row['id'],'lanes':len(x),'cutoff_class':cuts,'unit_exact':unit,'max_width_units':max(ws)})
primary=len(frames)
# Directed edge points around each range boundary, cutoff and tiny differences.
points={0,1,2,Q//2,Q-1,Q,Q+1,K-1,K,K+1,CAP}
for k in range(6):
 for delta in [-2,-1,0,1,2]:points.add((Q<<k)+delta)
for u in sorted(points):invoke(u,u)
rng=random.Random(48037)
for _ in range(512):
 u=rng.randrange(CAP+1);v=min(CAP,u+rng.randrange(4097));invoke(u,v)
# Input rejection: reversed, sign-bit, invalid high endpoint and mode/length.
for lo,hi in [(1,0),(-1,0),(0,-1),(0,CAP+1),(CAP+1,CAP+1)]:invoke(lo,hi,False)
malformed=[]
for raw in [b'',b'\x01'+b'\0'*16,b'\0',b'\0'+b'\0'*15,b'\0'+b'\0'*17]:
 r=subprocess.run(['./row_cert.elf'],input=raw,capture_output=True,timeout=2);assert r.returncode!=0 and not r.stdout;malformed.append(sha(raw))
data=json.dumps(frames,separators=(',',':')).encode();(P/'exp_frames.json').write_bytes(data)
print(json.dumps({'primary_captured':primary,'total_frames':len(frames),'accepted':sum(x['rc']==0 for x in frames),'rejected':sum(x['rc']!=0 for x in frames),'malformed':malformed,'max_interval_width_units':max(widths),'captured_max_interval_width_units':max(x['max_width_units'] for x in captured),'rows':captured,'frames_sha256':sha(data),'cutoff':'u>=48 gives [0,2^-48] conditional on exp monotonicity/addition/exp1>=2','analytic_assumptions':'real exp is supremum of positive Taylor partial sums; addition law; monotonicity; standard reciprocal law','independent_rational_reference':'37-term positive Taylor, upper next-term*2, directed 192-bit reciprocal and squaring'},indent=2))
