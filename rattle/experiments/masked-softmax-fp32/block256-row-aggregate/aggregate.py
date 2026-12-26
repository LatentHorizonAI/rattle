#!/usr/bin/env python3
# Actual 256-lane streaming witness verification. Host proposes arithmetic
# values, native rederives and checks all totals/means and each lane witness.
import hashlib,json,struct,subprocess,random,functools,pathlib,copy
from fractions import Fraction as F
from fp32 import val
P=pathlib.Path('.');Q=1<<48;L=1<<24;B=1<<54;GM=1<<44;CAP=1<<58;H=1<<192
sha=lambda b:hashlib.sha256(b).hexdigest()
PINS={'ComplementProof.antt':'81ae4db91f7c0f2da54fcdf178ea09cdf2f9b36b7bd0a700e9f9f4438c6c776f','chain_certificates.json':'16f585c70d7ebcc11b826f553f690f253d7847da317493103c4dce1df51c2fc7','replay_rows.json':'9ce01aa0ce69d1f536bdb91ee70665329800c03013e799524342a0b3e68e8279','sharp.elf':'b74ceb1ae682f4d1f9f10622e827bed472fe45ab5297a00f81e8097f4322ed65','row_cert.elf':'1deb49da39d648aaab55d87aec6cfdec654c4843a514d16127cd9207964e6b55','row_cert.rt':'38284723215184817460a1cb11c591a4d1aba54472be755902b618e3b54220d6'}
for name,h in PINS.items():assert sha((P/name).read_bytes())==h,name
def ceil(x):return -((-x.numerator)//x.denominator)
def floor(x):return x.numerator//x.denominator
def cdiv(a,b):return (a+b-1)//b
@functools.lru_cache(maxsize=8192)
def exact(u):
 if u==0:return F(1),F(1)
 if u>=192:return F(0),F(1,H)
 k=0
 while u>1<<k:k+=1
 a=u/(1<<k);t=s=F(1)
 for j in range(1,37):t=t*a/j;s+=t
 tail=2*t*a/37;l=F(floor(H/(s+tail)),H);h=F(ceil(H/s),H)
 for _ in range(k):l=F(floor(l*l*H),H);h=F(ceil(h*h*H),H)
 return l,h
def norm(w):
 sl=sum(a for a,b in w);su=sum(b for a,b in w)
 return [(a/(a+su-b),b/(b+sl-a)) for a,b in w]
def mul_interval(a,b):
 v=[x*y for x in a for y in b];return min(v),max(v)
def dist(v,ab):return max(abs(v-ab[0]),abs(v-ab[1]))
def input_lane(l,u,g):
 return [l,u,int(g<0),floor(abs(g)*L),ceil(abs(g)*L)]
def witness(inputs,mass=None,mean=None):
 assert len(inputs)==256
 SL,SU=mass if mass is not None else (sum(x[0] for x in inputs),sum(x[1] for x in inputs))
 ps=[];lo=hi=0;G=max(x[4] for x in inputs)
 for l,u,s,a,b in inputs:
  ol,ou=SL-l,SU-u
  pl=l*Q//(l+ou);pu=cdiv(u*Q,u+ol)
  x=pl*a//Q;y=cdiv(pu*b,Q)
  if s:lo-=y;hi-=x
  else:lo+=x;hi+=y
  ps.append([ol,ou,pl,pu])
 ml,mu=mean if mean is not None else (B+max(-G,lo),B+min(G,hi))
 result=[]
 for rec,(l,u,s,a,b) in zip(ps,inputs):
  ga,gb=(B-b,B-a) if s else (B+a,B+b)
  c=max(abs(ga-mu),abs(gb-ml))
  # Independent exact four-corner signed interval, no sign-branch replay.
  vals=[F(p*(g-m),Q) for p in rec[2:] for g,m in [(ga,mu),(gb,ml)]]
  vl=B+floor(min(vals));vu=B+ceil(max(vals))
  result.append(rec+[c,vl,vu])
 return [SL,SU,ml,mu],result
records=[]
def encode(inputs,head,w):
 return b'\1'+b''.join(struct.pack('>Q',z%2**64) for z in head+[z for a,b in zip(inputs,w) for z in a+b])
def test(label,inputs,head,w,ok=True,raw=None):
 if raw is None:raw=encode(inputs,head,w)
 r=subprocess.run(['./row_cert.elf'],input=raw,capture_output=True,timeout=3)
 assert (r.returncode==0)==ok,(label,r.returncode,r.stdout.hex())
 assert r.stdout==(struct.pack('<QQQQ',*head) if ok else b''),(label,r.stdout.hex())
 records.append({'label':label,'input_hex':raw.hex(),'rc':r.returncode,'output_hex':r.stdout.hex()})
def sharp(m,a):
 # Only final coordinate arithmetic rerun, with native-verified new center.
 C,q,E,D,es,em=a
 assert 0<=C<=2**45 and 0<=q<=2*Q and 0<=E<=2**40 and all(0<=x<=CAP for x in [D,es,em])
 z=em+cdiv(q*es,Q)+cdiv(C*E,L)+cdiv(q*D,Q);assert z<=CAP
 raw=bytes([m])+b''.join(struct.pack('>Q',x) for x in a+[CAP])
 r=subprocess.run(['./sharp.elf'],input=raw,capture_output=True,timeout=2);assert r.returncode==0 and r.stdout==struct.pack('<Q',z)
 return z,{'args':a,'out':r.stdout.hex()}
def oracle(w,g,head,cert):
 p=norm(w);G=max(map(abs,g));ml=sum(min(a*v,b*v) for (a,b),v in zip(p,g));mu=sum(max(a*v,b*v) for (a,b),v in zip(p,g));ml=max(-G,ml);mu=min(G,mu)
 assert F(head[2]-B,L)<=ml<=mu<=F(head[3]-B,L)
 ideals=[]
 for (a,b),gg,rec in zip(p,g,cert):
  assert F(rec[2],Q)<=a<=b<=F(rec[3],Q)
  assert F(rec[4],L)>=dist(gg,(ml,mu))
  ideal=mul_interval((a,b),(gg-mu,gg-ml));assert F(rec[5]-B,L)<=ideal[0]<=ideal[1]<=F(rec[6]-B,L)
  ideals.append(ideal)
 return ideals
rows=json.loads((P/'replay_rows.json').read_bytes());prev=json.loads((P/'chain_certificates.json').read_bytes());panels=[];calls=[];saved=[]
for row,prior in zip(rows,prev):
 assert row['id']==prior['row']
 x=list(map(lambda x:val(int(x,16)),row['x']));g=list(map(lambda x:val(int(x,16)),row['g']));mx=max(x)
 raw=prior['native_exp'];inputs=[input_lane(l,u,gg) for (l,u),gg in zip(raw,g)]
 wide=[exact(mx-t) for t in x]
 assert all(F(l,Q)<=a<=b<=F(u,Q) for (l,u),(a,b) in zip(raw,wide))
 head,witnesses=witness(inputs)
 for rec,old in zip(witnesses,prior['native_normalization']):assert rec[:4]==old[2:4]+old[4:6]
 test('captured-'+str(row['id']),inputs,head,witnesses)
 ideals=oracle(wide,g,head,witnesses)
 V=[val(int(z,16)) for z in row['replay']['v']]
 bounds=[];direct=[]
 for old,rec,v,ideal in zip(prior['gradient'],witnesses,V,ideals):
  a=old[:-1].copy();a[0]=rec[4];z,receipt=sharp(5,a);calls.append(receipt)
  assert F(z,Q)>=dist(v,ideal)
  bounds.append(z);direct.append(dist(v,(F(rec[5]-B,L),F(rec[6]-B,L))))
 panels.append({'id':row['id'],'native_mean_width_Q24':head[3]-head[2],'max_center_Q24':max(x[4] for x in witnesses),'max_native_vjp_width_Q24':max(x[6]-x[5] for x in witnesses),'prior_sharp_max':max(a[-1] for a in prior['gradient'])/Q,'new_center_sharp_max':max(bounds)/Q,'native_direct_vjp_error_upper':float(max(direct)),'independent_true_error_upper':float(max(dist(v,i) for v,i in zip(V,ideals)))})
 saved.append((inputs,head,witnesses))
# Synthetic adversarial rows with exact sample inside all raw/gradient intervals.
rng=random.Random(25624)
for k in range(24):
 if k==0:raw=[(Q,Q)]*256;g=[F(0)]*256
 elif k==1:raw=[(Q,Q)]*256;g=[F(1<<20) if i%2 else -F(1<<20) for i in range(256)]
 elif k==2:raw=[(Q,Q)]+[(0,1)]*255;g=[F(1<<20)]+[-F(1<<20)]*255
 elif k==3:raw=[(Q,Q)]*256;g=[F(1,1<<40) if i%2 else -F(1,1<<40) for i in range(256)]
 else:
  raw=[(Q,Q)]
  for _ in range(255):
   a=rng.randrange(Q+1);raw.append((a,min(Q,a+rng.randrange(1024))))
  g=[F(rng.randrange(-GM,GM+1),L) for _ in range(256)]
 inputs=[input_lane(a,b,v) for (a,b),v in zip(raw,g)];head,w=witness(inputs);test('synthetic-'+str(k),inputs,head,w)
 oracle([(F(a,Q),F(b,Q)) for a,b in raw],g,head,w)
# Wrong internally consistent mass/mean: recalculate *all* proposed lanes;
# only final whole-row consistency must reject. Distinct single-field controls.
inputs,head,w=saved[7]
hh,ww=witness(inputs,mass=(head[0]+1,head[1]+1));test('coherent-wrong-mass',inputs,hh,ww,False)
hh,ww=witness(inputs,mean=(head[2]+1,head[3]+1));test('coherent-wrong-mean',inputs,hh,ww,False)
for k in range(7):
 ww=copy.deepcopy(w);ww[127][k]^=1;test('wrong-lane-witness-'+str(k),inputs,head,ww,False)
for k,value in [(0,Q+1),(1,Q+1),(2,2),(3,GM+1),(4,GM+1)]:
 aa=copy.deepcopy(inputs);aa[255][k]=value;test('invalid-input-'+str(k),aa,head,w,False)
raw=encode(inputs,head,w)
# Nonfinite/out-of-range is fail closed at input representation; truncation and extra bytes reject.
for n,b in [('empty',b''),('truncated',raw[:-1]),('extra',raw+b'\0'),('bad-mode',b'\xff'+raw[1:]),('missing-lane',raw[:-96])]:test(n,inputs,head,w,False,b)
data=json.dumps(records,separators=(',',':')).encode();(P/'row_frames.json').write_bytes(data)
sdata=json.dumps(calls,separators=(',',':')).encode();(P/'sharp_center_frames.json').write_bytes(sdata)
print(json.dumps({'pins':PINS,'captured_rows':12,'captured_lanes':3072,'synthetic_rows':24,'row_frames':len(records),'accepted_rows':sum(r['rc']==0 for r in records),'rejected_rows':sum(r['rc']!=0 for r in records),'sharp_center_calls':len(calls),'rows':panels,'row_frames_sha256':sha(data),'sharp_center_frames_sha256':sha(sdata)},indent=2))
