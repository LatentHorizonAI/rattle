#!/usr/bin/env python3
# Trusted host provenance and composition of three actual bounded native
# executables. Exact rational endpoints; no Decimal midpoint or GPU claim.
import hashlib,json,struct,subprocess,random,functools,pathlib,copy
from fractions import Fraction as F
from fp32 import val
P=pathlib.Path('.');Q=1<<48;L=1<<24;CAP=1<<58;K=48*Q;H=1<<192
sha=lambda b:hashlib.sha256(b).hexdigest()
PINS={'exp.elf':'a878bdcc3eaf2a0cb0e5d0e1bc489f2ec73aa1dd685c2f8090cc0e15fcf6da69','sharp.elf':'b74ceb1ae682f4d1f9f10622e827bed472fe45ab5297a00f81e8097f4322ed65','ExpRefine.antt':'0b748050978d8990b0442189a06b899b2716a7567aa986794f3c17a4ec7d7cf8','SharpGrid.antt':'39bf9a8e8c5e0af43fa51cd09fa164cbc8791e2468fb0c47f809bebff9de7cc2','prior_replay.py':'d42ac21e4f09dbe7b7e681dc7572186bb6034aa4820ef543d1e4dda18b232885','replay_rows.json':'9ce01aa0ce69d1f536bdb91ee70665329800c03013e799524342a0b3e68e8279'}
for f,h in PINS.items():assert sha((P/f).read_bytes())==h,f
ns={};exec((P/'prior_replay.py').read_text().split('rng=random.Random(25688);rows=[]')[0],ns)
def pure(op,a,b,allow_inf=False):
 if len(a)!=256 or len(b)!=256 or not all(map(ns['finite'],a+b)):raise ValueError('invalid arithmetic')
 out=[ns['ops'][op](x,y) for x,y in zip(a,b)]
 if not allow_inf and not all(map(ns['finite'],out)):raise ValueError('nonfinite intermediate')
 return out
ns['native']=pure
def ceil(x):return -((-x.numerator)//x.denominator)
def down(x):return x.numerator//x.denominator
def up(x):return ceil(x*Q)
def gu(x):return ceil(x*L)
def cdiv(a,b):return (a+b-1)//b
def grid(x):return F(x,Q)
@functools.lru_cache(maxsize=8192)
def exact(u):
 if u<0:raise ValueError('negative shifted magnitude')
 if u==0:return F(1),F(1)
 if u>=192:return F(0),F(1,H)
 k=0
 while u>1<<k:k+=1
 a=u/(1<<k);t=s=F(1)
 for j in range(1,37):t=t*a/j;s+=t
 tail=2*t*a/37;l=F(down(H/(s+tail)),H);h=F(ceil(H/s),H)
 for _ in range(k):l=F(down(l*l*H),H);h=F(ceil(h*h*H),H)
 return l,h
frames=[]
def call(which,m,args,expected=None,valid=True):
 raw=bytes([m])+b''.join(struct.pack('>Q',x%2**64) for x in args)
 r=subprocess.run(['./'+which],input=raw,capture_output=True,timeout=2)
 assert (r.returncode==0)==valid,(which,m,args,r.returncode,r.stdout.hex())
 if valid:
  out=struct.unpack('<'+'Q'*(2 if which in ['exp.elf','row_cert.elf'] else 1),r.stdout)
  if expected is not None:assert out==expected,(which,args,out,expected)
 else:assert not r.stdout;out=None
 frames.append({'bin':which,'m':m,'args':args,'rc':r.returncode,'out':r.stdout.hex()})
 return out
def norm_expected(a):
 l,u,ol,ou=a
 if not(0<=l<=u<=Q and 0<=ol<=ou<=255*Q and l+ol>=Q):return None
 return (l*Q//(l+ou),cdiv(u*Q,u+ol))
def norm(a):
 z=norm_expected(a)
 return call('row_cert.elf',0,a,z,z is not None)
def sharp_expected(m,a):
 if m==3:
  S,T,v,pl,pu,d,O,er,em=a
  if not(0<S<=2**32 and L//2<=T<=2**32 and 0<=v<=2*Q and 0<=pl<=pu<=Q and all(0<=x<=2**54 for x in [d,O,er]) and 0<=em<=Q):return None
  vt=cdiv(v*er,Q);x=cdiv((Q-pl)*d,Q);y=cdiv(pu*O,Q)
  if vt>Q or x>2**54 or y>2**54:return None
  z=em+vt+cdiv((x+y)*L,T)
  return z if z<=Q else None
 if m==4:
  G,E,acc=a
  if not(0<=G<=2**45 and 0<=E<=2**40 and 0<=acc<=CAP):return None
  z=acc+cdiv(G*E,L);return z if z<=CAP else None
 if m==5:
  C,q,E,D,es,em=a
  if not(0<=C<=2**45 and 0<=q<=2*Q and 0<=E<=2**40 and all(0<=x<=CAP for x in [D,es,em])):return None
  z=em+cdiv(q*es,Q)+cdiv(C*E,L)+cdiv(q*D,Q);return z if z<=CAP else None
 raise ValueError(m)
def sharp(m,a,claim=CAP):
 z=sharp_expected(m,a);ok=z is not None and 0<=claim<=CAP and z<=claim
 out=call('sharp.elf',m,a+[claim],(z,) if ok else None,ok)
 return out[0] if out else None
def ninterval(w):
 sl=sum(l for l,h in w);sh=sum(h for l,h in w)
 if sl<=0:raise ValueError('zero ideal mass')
 return [(l/(l+sh-h),h/(h+sl-l)) for l,h in w]
def mu_interval(p,g):
 return sum(min(l*v,h*v) for (l,h),v in zip(p,g)),sum(max(l*v,h*v) for (l,h),v in zip(p,g))
def vinterval(p,mu,g):
 l,h=p;lo,hi=mu
 z=[x*y for x in (l,h) for y in (g-hi,g-lo)]
 return min(z),max(z)
def dist(x,ab):return max(abs(x-ab[0]),abs(x-ab[1]))
def row_certificate(row):
 x=[int(v,16) for v in row['x']];gword=[int(v,16) for v in row['g']]
 expected=ns['reference'](x,gword);actual=ns['replay'](x,gword,expected)
 if row['replay']!=json.loads(json.dumps(actual)) or row['sfus']!={'EX2':ns['bits'](expected['exp']),'RCP':ns['hx'](expected['inv'])}:raise ValueError('trace mismatch')
 if row['reference_mass']!=ns['hx'](expected['mass']) or row['reference_dot']!=ns['hx'](expected['dot']):raise ValueError('mass/dot mismatch')
 x=list(map(val,x));g=list(map(val,gword));mx=max(x);G=max(map(abs,g))
 raw=[];wide=[];cutoffs=anchors=0
 for t in x:
  u=mx-t;w=exact(u)
  if u>=48:lo=hi=K;cutoffs+=1
  else:lo=down(u*Q);hi=ceil(u*Q)
  a,b=call('exp.elf',0,[lo,hi]);assert 0<=a<=b<=Q and grid(a)<=w[0]<=w[1]<=grid(b)
  if u==0:assert a==b==Q;anchors+=1
  raw.append((a,b));wide.append(w)
 sl=sum(a for a,b in raw);sh=sum(b for a,b in raw)
 if not Q<=sl<=sh<=256*Q or anchors==0:raise ValueError('invalid normalization mass')
 p=[];wp=ninterval(wide);normargs=[]
 for (a,b),w in zip(raw,wp):
  args=[a,b,sl-a,sh-b];v=norm(args);assert v is not None
  l,h=map(grid,v);assert l<=w[0]<=w[1]<=h
  p.append((l,h));normargs.append([*args,*v])
 v=list(map(val,expected['exp']));T=val(expected['mass']);r=val(expected['inv']);q=list(map(val,expected['p']))
 V=list(map(val,expected['v']));term=list(map(val,expected['term']));dot=val(expected['dot']);center=list(map(val,expected['diff']))
 if not T>0 or not all(a>=0 for a in v+q):raise ValueError('invalid observed mass')
 d=[dist(a,tuple(map(grid,b))) for a,b in zip(v,raw)]
 mt=abs(T-sum(v));D=sum(d)+mt;er=abs(r-F(1,T));em=[abs(a-b*r) for a,b in zip(q,v)]
 E=[];probargs=[]
 for (pL,pH),vv,dd,ee,qq,wi in zip(p,v,d,em,q,wp):
  args=[down(grid(sl)*L),down(T*L),up(vv),down(pL*Q),up(pH),up(dd),up(D-dd),up(er),up(ee)]
  z=sharp(3,args)
  if z is None:raise ValueError('unrepresentable probability radius')
  bound=ee+vv*er+((1-pL)*dd+pH*(D-dd))/T
  assert grid(z)>=bound and grid(z)>=dist(qq,wi)
  E.append(z);probargs.append([*args,z])
 dt=abs(dot-sum(term));dl=[abs(z-a*b) for z,a,b in zip(term,q,g)]
 acc=up(dt)+sum(map(up,dl));weighted=[]
 for gg,e in zip(g,E):
  args=[gu(abs(gg)),e,acc];z=sharp(4,args)
  if z is None:raise ValueError('weighted accumulator cap')
  weighted.append([*args,z]);acc=z
 mu=mu_interval(p,g);wm=mu_interval(wp,g)
 # Normalized nonnegative probabilities imply mean lies in [-G,G].
 mu=(max(-G,mu[0]),min(G,mu[1]));wm=(max(-G,wm[0]),min(G,wm[1]))
 assert mu[0]<=wm[0]<=wm[1]<=mu[1] and grid(acc)>=dist(dot,wm)
 es=[abs(a-(b-dot)) for a,b in zip(center,g)];ey=[abs(a-b*c) for a,b,c in zip(V,q,center)]
 bounds=[];gradargs=[];actual_upper=[]
 for gg,qq,e,s,y,vv,wi in zip(g,q,E,es,ey,V,wp):
  C=dist(gg,mu);args=[gu(C),up(qq),e,acc,up(s),up(y)];z=sharp(5,args)
  if z is None:raise ValueError('unrepresentable final radius')
  bound=y+qq*s+C*grid(e)+qq*grid(acc);err=dist(vv,vinterval(wi,wm,gg))
  assert grid(z)>=bound and grid(z)>=err,(row['id'],z,err)
  bounds.append(z);gradargs.append([*args,z]);actual_upper.append(err)
 cert={'row':row['id'],'pins':PINS,'native_exp':raw,'native_normalization':normargs,'probability':probargs,'weighted':weighted,'gradient':gradargs}
 summ={'id':row['id'],'unit_anchors':anchors,'cutoff_class':cutoffs,'mass_interval_width_Q48':sh-sl,'max_p_interval_width_Q48':max(up(h-l) for l,h in p),'max_probability_bound':float(grid(max(E))),'max_gradient_bound':float(grid(max(bounds))),'independent_true_gradient_error_upper':float(max(actual_upper)),'dot_bound':float(grid(acc))}
 return cert,summ
rows=json.loads((P/'replay_rows.json').read_bytes());certs=[];summaries=[]
for row in rows:
 c,s=row_certificate(row);certs.append(c);summaries.append(s)
primary=len(frames)
# Challenge syntax, mass, endpoints, overflow and underclaim; verify native rejects.
for a in [(0,0,0,0),(1,0,Q,Q),(0,1,Q,0),(0,Q+1,Q,Q),(0,Q,0,256*Q),(0,Q,-1,Q)]:
 assert norm(list(a)) is None
# Actual independent normalization boundary controls.
rng=random.Random(48192)
for _ in range(256):
 l=rng.randrange(Q+1);u=rng.randrange(l,Q+1);ol=rng.randrange(Q-l,255*Q+1);ou=rng.randrange(ol,255*Q+1);assert norm([l,u,ol,ou]) is not None
for m,a in [(3,[0,L,0,0,0,0,0,0,0]),(3,[1,L,0,Q,0,0,0,0,0]),(4,[L,1,CAP]),(5,[0,Q,0,CAP,0,1])]:assert sharp(m,a) is None
for m,k in [(3,'probability'),(4,'weighted'),(5,'gradient')]:
 a=next(x for c in certs for x in c[k] if x[-1]>0);assert sharp(m,a[:-1],a[-1]-1) is None
# Fully reconstructed canonical host certificate, exact structural identity.
def canonical_check(candidate,actual):
 if candidate!=actual:raise ValueError('noncanonical source, input interval, accumulator or claim')
 return True
bad=[]
for name,mut in [('proof-pin',lambda c:c['pins'].__setitem__('ExpRefine.antt','0'*64)),('weight-upper',lambda c:c['native_exp'][0].__setitem__(1,0)),('normalization-endpoint',lambda c:c['native_normalization'][0].__setitem__(5,0)),('drop-lane',lambda c:c['weighted'].pop()),('fake-accumulator',lambda c:c['weighted'][0].__setitem__(2,1)),('false-gradient-bound',lambda c:c['gradient'][0].__setitem__(-1,0))]:
 # Use a nonzero mixed row so every mutation changes the actual record.
 source=certs[7];c=copy.deepcopy(source);c['native_exp']=[list(x) for x in c['native_exp']];source=json.loads(json.dumps(source));mut(c)
 assert json.loads(json.dumps(c))!=source
 try:canonical_check(c,source)
 except ValueError:bad.append(name)
 else:raise AssertionError(name)
row=copy.deepcopy(rows[7]);row['replay']['trace'][0]['register_hashes']['1']='0'*64
try:row_certificate(row)
except ValueError:bad.append('forged-register')
else:raise AssertionError('forged trace')
for f in ['row_cert.elf','sharp.elf','exp.elf']:
 for raw in [b'',b'\xff',b'\0'+b'\0'*7]:
  r=subprocess.run(['./'+f],input=raw,capture_output=True,timeout=2);assert r.returncode!=0 and not r.stdout
raw=json.dumps(frames,separators=(',',':')).encode();(P/'chain_frames.json').write_bytes(raw)
rawc=json.dumps(certs,separators=(',',':')).encode();(P/'chain_certificates.json').write_bytes(rawc)
print(json.dumps({'primary_frames':primary,'total_frames':len(frames),'accepted':sum(f['rc']==0 for f in frames),'rejected':sum(f['rc']!=0 for f in frames),'malformed':9,'forged_controls':bad,'counts':{f:sum(x['bin']==f for x in frames[:primary]) for f in ['exp.elf','row_cert.elf','sharp.elf']},'rows':summaries,'frames_sha256':sha(raw),'certificates_sha256':sha(rawc),'conditional_real_exp':True,'physical_gpu':False},indent=2))
