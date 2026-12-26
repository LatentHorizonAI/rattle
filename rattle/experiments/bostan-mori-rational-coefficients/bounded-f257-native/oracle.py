import random,subprocess,sys,pathlib,hashlib,json
r=random.Random(628012)
elf=pathlib.Path(sys.argv[1]).resolve();P=257
raw=[];stats={'valid':0,'invalid':0,'direct_recurrence_crosschecks':0,'large_u64':0,'noncanonical_decimal':0,'q0_inverse_residues':0,'geometric_checks':0,'periodic_checks':0}
def coefficient(p,q,n):
 p=[x%P for x in p];q=[x%P for x in q]
 if q[0]==0:return None
 a=pow(q[0],-1,P);c0=p[0]*a%P;c1=(p[1]-q[1]*c0)*a%P;c2=(p[2]-q[1]*c1-q[2]*c0)*a%P
 if n==0:return c0
 if n==1:return c1
 def mul(x,y):
  return tuple(tuple(sum(x[i][k]*y[k][j] for k in range(2))%P for j in range(2)) for i in range(2))
 m=((-q[1]*a%P,-q[2]*a%P),(1,0));res=((1,0),(0,1));k=n-2
 while k:
  if k&1:res=mul(res,m)
  m=mul(m,m);k//=2
 ans=(res[0][0]*c2+res[0][1]*c1)%P
 if n<=300:
  c=[c0,c1,c2]
  for i in range(3,n+1):c.append((-q[1]*c[-1]-q[2]*c[-2])*a%P)
  assert c[n]==ans;stats['direct_recurrence_crosschecks']+=1
 return ans
def enc(x,zeros=0):
 d=[int(c) for c in '0'*zeros+str(abs(x))]
 return bytes([x<0])+len(d).to_bytes(2,'big')+bytes(d)
def frame(p,q,n,zeros=0):
 return b'\x01'+n.to_bytes(8,'big')+b''.join(enc(x,zeros) for x in p+q)
def query(f,val,label):
 y=subprocess.run([str(elf)],input=f,capture_output=True,timeout=2)
 exp=b'\x00' if val is None else b'\x01'+val.to_bytes(2,'big')
 assert y.returncode==0 and y.stdout==exp and not y.stderr,(label,f.hex()[:120],val,y.stdout.hex(),y.returncode)
 raw.append([label,f.hex(),exp.hex(),y.stdout.hex()]);stats['invalid' if val is None else 'valid']+=1
def test(p,q,n,label='row',zeros=0):
 v=coefficient(p,q,n);query(frame(p,q,n,zeros),v,label)
 if v is not None:
  stats['large_u64']+=n>=2**32
  stats['noncanonical_decimal']+=zeros>0 or any(x<0 or x>256 for x in p+q)
 return v
for q0 in range(1,257):
 test([1,0,0],[q0,0,0],0,'all_inverse');stats['q0_inverse_residues']+=1
for q0 in [0,257,-257,257*10**100]:test([1,2,3],[q0,4,5],2**64-1,'zero_denominator')
for _ in range(160):
 p=[r.randrange(-10**12,10**12) for _ in range(3)];q=[r.randrange(-10**12,10**12) for _ in range(3)]
 if q[0]%257==0:q[0]+=1
 for n in [0,1,2,3,7,r.randrange(301),2**32+r.randrange(1000),2**64-1,r.randrange(2**64)]:
  test(p,q,n,'random',r.randrange(3))
for n in [0,1,2,3,256,257,258,2**32,2**63,2**64-1]:
 for a in [0,1,2,256]:
  v=test([1,0,0],[1,-a,0],n,'geometric');assert v==pow(a,n,P);stats['geometric_checks']+=1
 # independent periodic sequence 1/(1-x^2), coefficient [even] for arbitrarily large n.
 v=test([1,0,0],[1,0,-1],n,'period-two');assert v==int(n%2==0);stats['periodic_checks']+=1
for n in [0,123,2**64-1]:
 test([10**255+7,-10**254-8,0],[10**255+11,0,-10**255-12],n,'long_decimal')
f=frame([1,-2,3],[4,5,-6],2**64-1)
for i in range(len(f)):query(f[:i],None,'truncated')
for bad in [f+b'\x00',b'\x02'+f[1:],f[:9]+b'\x02'+f[10:],f[:10]+b'\x00\x00'+f[12:],f[:10]+b'\x01\x01'+f[12:],f[:12]+b'\x0a'+f[13:]]:
 query(bad,None,'malformed')
data=json.dumps(raw,separators=(',',':')).encode();pathlib.Path('frames.json').write_bytes(data)
out={**stats,'total':len(raw),'mismatches':0,'frames_sha256':hashlib.sha256(data).hexdigest(),'elf_sha256':hashlib.sha256(elf.read_bytes()).hexdigest()}
pathlib.Path('oracle.json').write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(out))
