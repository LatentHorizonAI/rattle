#!/usr/bin/env python3
# Independent order-d recurrence and companion matrix exponentiation;
# no Bostan-Mori halving in the oracle.
import hashlib,json,pathlib,random,subprocess
F=257;N=9;MAX=(1<<64)-1
R=random.Random(25708);frames=[];seen=set();stats={'quotient':0,'signed_product':0,'denominator_product':0,'valid':0,'invalid':0,'direct_recurrence':0,'matrix_huge':0,'periodic_huge':0,'odd_cancel':0,'beyond_support':0,'high_degree':0}
def direct(p,q,n):
 inv=pow(q[0],-1,F);a=[]
 for i in range(n+1):
  a.append(((p[i] if i<N else 0)-sum(q[j]*a[i-j] for j in range(1,min(i,N-1)+1)))*inv%F)
 return a
def mm(A,B):
 d=len(A);return [[sum(A[i][k]*B[k][j] for k in range(d))%F for j in range(d)] for i in range(d)]
def mv(A,v):return [sum(a*b for a,b in zip(row,v))%F for row in A]
def coefficient(p,q,n):
 p=[a%F for a in p];q=[a%F for a in q]
 if not q[0]:return None
 if n<9:return direct(p,q,n)[-1]
 d=max(i for i,x in enumerate(q) if x)
 if d==0:return 0
 initial=direct(p,q,8);vec=[initial[8-i] for i in range(d)]
 inv=pow(q[0],-1,F);T=[[(-q[j+1]*inv)%F for j in range(d)]]+[[int(j==i-1) for j in range(d)] for i in range(1,d)]
 e=n-8
 while e:
  if e&1:vec=mv(T,vec)
  e>>=1
  if e:T=mm(T,T)
 return vec[0]
def signed(p,q,k):
 if q[0]%F==0:return None
 return sum(a*b*((-1)**j) for i,a in enumerate(p) for j,b in enumerate(q) if i+j==k)%F
def enc(x,zeros=0):
 d=[0]*zeros+[int(t) for t in str(abs(x))]
 assert 1<=len(d)<=256
 return bytes([int(x<0)])+len(d).to_bytes(2,'big')+bytes(d)
def frame(p,q,n,op=1,zeros=0):return bytes([op])+n.to_bytes(8,'big')+b''.join(enc(x,zeros) for x in p+q)
def query(f,y,label):
 if f in seen:return False
 seen.add(f);r=subprocess.run(['./bostan_mod_native.elf'],input=f,capture_output=True,timeout=2)
 expected=b'\0' if y is None else b'\1'+y.to_bytes(2,'big')
 assert r.returncode==0 and r.stdout==expected and not r.stderr,(label,f.hex()[:80],y,r.returncode,r.stdout.hex(),r.stderr)
 frames.append([label,f.hex(),expected.hex(),r.stdout.hex()]);stats['valid' if y is not None else 'invalid']+=1
 return True
def test(p,q,n,label,op=1,zeros=0):
 y=coefficient(p,q,n) if op==1 else signed(p if op==2 else q,q,n)
 added=query(frame(p,q,n,op,zeros),y,label)
 if added and y is not None:
  stats[{1:'quotient',2:'signed_product',3:'denominator_product'}[op]]+=1
  if op==1:
   stats['high_degree']+=p[-1]%F!=0 or q[-1]%F!=0
   if n<=256:assert y==direct([a%F for a in p],[a%F for a in q],n)[-1];stats['direct_recurrence']+=1
   if n>=2**32:stats['matrix_huge']+=1
  elif n>16:assert y==0;stats['beyond_support']+=1
  elif op==3 and n%2:assert y==0;stats['odd_cancel']+=1
 return y
# Eight-degree dense random signed polynomials: small direct recurrence and
# huge companion exponentiation, full u64 incl max.
for z in range(90):
 p=[R.randrange(-10**12,10**12) for _ in range(N)];q=[R.randrange(-10**12,10**12) for _ in range(N)]
 if q[0]%F==0:q[0]+=1
 for n in [0,1,7,8,9,17,R.randrange(257),2**32+R.randrange(1000),R.randrange(2**64),MAX]:
  test(p,q,n,'dense-random',zeros=R.randrange(2))
 # all 17 physical signed product degrees for both operands + zero support.
 if z<24:
  for k in [*range(17),17,MAX]:
   test(p,q,k,'numerator-convolution',2)
   test(p,q,k,'denominator-convolution',3)
# Degenerate degree patterns and numerator degree greater than denominator.
for d in range(9):
 p=[R.randrange(-1000,1000) for _ in range(N)];q=[R.randrange(1,257)]+[R.randrange(-1000,1000) for _ in range(d)]+[0]*(8-d)
 for n in [0,8,9,31,256,MAX]:test(p,q,n,'degree-'+str(d))
# Independent periodic / geometric-sparse closed form: q=q0*(1-a*x^d).
for d in range(1,9):
 for a in [1,2,256]:
  q0=R.randrange(1,257);q=[q0]+[0]*8;q[d]=-q0*a
  p=[R.randrange(-1000,1000) for _ in range(N)]
  for n in [0,1,8,9,256,2**32,2**63,MAX]:
   y=test(p,q,n,'sparse-periodic-'+str(d))
   ref=pow(q0,-1,F)*sum(p[j]*pow(a,(n-j)//d,F) for j in range(min(8,n)+1) if (n-j)%d==0)%F
   assert y==ref
   if n>=2**32:stats['periodic_huge']+=1
# Ensure high coefficient is semantically used, not just padding.
for n in [0,1,7,8,9,16,17,MAX]:
 p=[0]*8+[1];q=[1]+[0]*7+[-1]
 y=test(p,q,n,'degree-eight-anchor');assert y==int(n>=8 and n%8==0)
# Full 256-digit signed integer normalization; q0 divisible by 257 fails.
p=[10**255+7,-10**254-8]+[0]*6+[10**255+11];q=[10**255+13]+[0]*7+[-10**255-17]
if q[0]%F==0:q[0]+=1
for n in [0,8,123,MAX]:test(p,q,n,'long-decimal')
for q0 in [0,257,-257,257*10**100]:
 for op in [1,2,3]:test([1]+[0]*8,[q0]+[0]*8,MAX,'zero-denominator',op)
# Check malformed framing and coefficient record bounds. All returned 00.
p=list(range(9));q=[1]+list(range(1,9));raw=frame(p,q,MAX)
for i in range(len(raw)):query(raw[:i],None,'truncated')
for f in [raw+b'\0',b'\0'+raw[1:],b'\x04'+raw[1:],raw[:9]+b'\x02'+raw[10:],raw[:10]+b'\0\0'+raw[12:],raw[:10]+b'\x01\x01'+raw[12:],raw[:12]+b'\x0a'+raw[13:]]:
 query(f,None,'malformed')
raw=json.dumps(frames,separators=(',',':')).encode();pathlib.Path('frames.json').write_bytes(raw)
out={**stats,'frames':len(frames),'mismatches':0,'degree_cap':8,'field':F,'frames_sha256':hashlib.sha256(raw).hexdigest(),'elf_sha256':hashlib.sha256(pathlib.Path('bostan_mod_native.elf').read_bytes()).hexdigest()}
print(json.dumps(out,indent=2))
