# SPDX-License-Identifier: Apache-2.0
# Host trace/provenance validation and independent exact rational construction;
# actual native Rattle Q24 arithmetic admission. Not a GPU SFU certificate.
import pathlib,hashlib,json,subprocess,struct,copy,random
from fractions import Fraction as F
from decimal import Decimal,localcontext
from fp32 import val
P=pathlib.Path('.');Q=1<<48;L=1<<24;MAX=1<<58
SHA=lambda b:hashlib.sha256(b).hexdigest()
PINS={'proof':'e261b220d631ce8134f89f14c7b912af5ba9959a5dc6498c69b829b9ef54310d','replay_source':'d42ac21e4f09dbe7b7e681dc7572186bb6034aa4820ef543d1e4dda18b232885','trace':'9ce01aa0ce69d1f536bdb91ee70665329800c03013e799524342a0b3e68e8279','text':'b75bf73f5b3f1a4d6c3c68b48641c63033553fe7211de9c64945a2cc5f027be8'}
PROOF=P/'Attention.antt';SRC=P/'prior_replay.py';TRACE=P/'replay_rows.json'
def check_pins():
 for k,f in [('proof',PROOF),('replay_source',SRC),('trace',TRACE)]:
  if SHA(f.read_bytes())!=PINS[k]:raise ValueError('source/trace pin '+k)
check_pins()
# Only the verified definition prefix, not prior top-level test suite.
ns={};exec(SRC.read_text().split('rng=random.Random(25688);rows=[]')[0],ns)
def pure(op,a,b,allow_inf=False):
 if len(a)!=256 or len(b)!=256 or not all(map(ns['finite'],a+b)):raise ValueError('invalid arithmetic')
 out=[ns['ops'][op](x,y) for x,y in zip(a,b)]
 if not allow_inf and not all(map(ns['finite'],out)):raise ValueError('nonfinite intermediate')
 return out
ns['native']=pure
def ceil(x):
 return -((-x.numerator)//x.denominator)
def up(x):return ceil(x*Q)
def down(x):return (x*L).numerator//(x*L).denominator
def gu(x):return ceil(x*L)
def cdiv(a,b):return (a+b-1)//b
def cmul(a,b):return cdiv(a*b,Q)
def fit(mode,args):
 if mode==0:
  S,T,v,p,d,D,er,em=args
  if not(0<S<=1<<32 and L//2<=T<=1<<32 and 0<=v<=2*Q and 0<=p<=2*Q and all(0<=x<=1<<54 for x in (d,D,er)) and 0<=em<=Q):return None
  a=cmul(v,er);b=cmul(p,D)
  if a>Q or b>1<<54:return None
  c=cdiv((d+b)*L,T)
  if c>Q or em+a+c>Q:return None
  return em+a+c
 if mode==1:
  G,E,tree,leaf=args
  if not(0<=G<=1<<44 and 0<=E<=1<<40 and 0<=tree<=MAX and 0<=leaf<=MAX):return None
  z=cdiv(G*E,L)+tree+leaf
  return z if z<=MAX else None
 if mode==2:
  G,q,E,D,es,em=args
  if not(0<=G<=1<<44 and 0<=q<=2*Q and 0<=E<=1<<40 and all(0<=x<=MAX for x in (D,es,em))):return None
  z=em+cmul(q,es)+cdiv(2*G*E,L)+cmul(q,D)
  return z if z<=MAX else None
 raise ValueError('mode')
calls=[]
def native(mode,args,claim,good=True):
 if any(not isinstance(x,int) for x in [*args,claim]):raise ValueError('integer frame')
 vals=[*args,claim]
 frame=bytes([mode])+b''.join(struct.pack('>Q',x&((1<<64)-1)) for x in vals)
 r=subprocess.run(['./row_cert.elf'],input=frame,capture_output=True,timeout=2)
 want=fit(mode,args)
 ok=want is not None and 0<=claim<=MAX and want<=claim and all(x>=0 for x in args)
 assert ok==good,(mode,args,claim,want)
 assert (r.returncode==0)==ok and r.stdout==(struct.pack('<Q',want) if ok else b''),(frame.hex(),r.returncode,r.stdout.hex(),want,ok)
 calls.append({'mode':mode,'args':args,'claim':claim,'rc':r.returncode,'out':r.stdout.hex()})
 return want if ok else None
def exact_row(row):
 x=[int(v,16) for v in row['x']];g=[int(v,16) for v in row['g']]
 # Recompute independent structural model, then abstract decoded trace with pure exact ops.
 expected=ns['reference'](x,g);actual=ns['replay'](x,g,expected)
 if row['replay']!=json.loads(json.dumps(actual)) or row['sfus']!={'EX2':ns['bits'](expected['exp']),'RCP':ns['hx'](expected['inv'])}:raise ValueError('trace inconsistency')
 if row['reference_mass']!=ns['hx'](expected['mass']) or row['reference_dot']!=ns['hx'](expected['dot']):raise ValueError('mass/dot provenance')
 # Supplied rational ideal weights: exact rational interpretation of finite
 # Decimal point values; NOT claimed exact transcendental exp.
 with localcontext() as ctx:
  ctx.prec=90
  mx=max(map(val,x));w=[F((Decimal((val(z)-mx).numerator)/Decimal((val(z)-mx).denominator)).exp()) for z in x]
 S=sum(w);p=[z/S for z in w];v=list(map(val,expected['exp']));T=val(expected['mass']);r=val(expected['inv']);q=list(map(val,expected['p']));g=list(map(val,g))
 V=list(map(val,expected['v']));term=list(map(val,expected['term']));dot=val(expected['dot']);center=list(map(val,expected['diff']))
 if not(S>0 and T>0 and all(z>=0 for z in w+v+q)):raise ValueError('invalid mass or domain')
 G=max(map(abs,g));d=[abs(a-b) for a,b in zip(v,w)];mass_tree=abs(T-sum(v));D=sum(d)+mass_tree
 er=abs(r-F(1,T));em=[abs(a-b*r) for a,b in zip(q,v)]
 Ei=[e+vv*er+(dd+pp*D)/T for e,vv,dd,pp in zip(em,v,d,p)]
 dot_leaf=[abs(z-a*b) for z,a,b in zip(term,q,g)];dot_tree=abs(dot-sum(term));dot_exact=sum(a*b for a,b in zip(q,g))
 ideal_dot=sum(a*b for a,b in zip(p,g));Ddot=dot_tree+sum(dot_leaf)+G*sum(Ei)
 es=[abs(c-(a-dot)) for c,a in zip(center,g)];emf=[abs(y-a*c) for y,a,c in zip(V,q,center)]
 budget=[a+b*c+2*G*d+b*Ddot for a,b,c,d in zip(emf,q,es,Ei)]
 actual=[abs(y-a*(b-ideal_dot)) for y,a,b in zip(V,p,g)]
 assert sum(p)==1 and all(abs(a-b)<=e for a,b,e in zip(p,q,Ei)) and abs(dot-ideal_dot)<=Ddot and all(a<=b for a,b in zip(actual,budget))
 # Guard fields, all integer outward upper bounds except positive mass lower endpoints.
 pa=[[down(S),down(T),up(vv),up(pp),up(dd),up(D),up(er),up(e)] for vv,pp,dd,e in zip(v,p,d,em)]
 egrid=[fit(0,a) for a in pa];assert all(x is not None for x in egrid)
 da=[gu(G),sum(egrid),up(dot_tree),sum(map(up,dot_leaf))]
 # Note sum of per-leaf outward bounds, not ceil(sum) without provenance.
 dgrid=fit(1,da);assert dgrid is not None and F(dgrid,Q)>=Ddot
 ga=[[gu(G),up(qq),ee,dgrid,up(ss),up(mm)] for qq,ee,ss,mm in zip(q,egrid,es,emf)]
 ggrid=[fit(2,a) for a in ga];assert all(x is not None for x in ggrid)
 assert all(F(e,Q)>=a for e,a in zip(egrid,Ei)) and all(F(z,Q)>=max(a,b) for z,a,b in zip(ggrid,actual,budget))
 ideal_hash=SHA(json.dumps([[str(z.numerator),str(z.denominator)] for z in w],separators=(',',':')).encode())
 cert={'pins':PINS,'row':row['id'],'ideal_point_policy':'exact rational points from declared Decimal exp precision90, not certified true exp enclosure','ideal_point_sha256':ideal_hash,'probability':[{'args':a,'claim':e} for a,e in zip(pa,egrid)],'dot':{'args':da,'claim':dgrid},'gradient':[{'args':a,'claim':e} for a,e in zip(ga,ggrid)]}
 summary={'id':row['id'],'max_actual_probability_error':float(max(abs(a-b) for a,b in zip(p,q))),'max_prob_budget':max(egrid)/Q,'max_actual_gradient_error':float(max(actual)),'max_gradient_budget':max(ggrid)/Q,'dot_budget':dgrid/Q}
 return cert,summary
def validate(cert,canonical,invoke=True):
 if cert.get('pins')!=PINS or cert.get('row')!=canonical['row'] or cert.get('ideal_point_sha256')!=canonical['ideal_point_sha256'] or cert.get('ideal_point_policy')!=canonical['ideal_point_policy']:raise ValueError('missing or false source/ideal binding')
 for mode,name in [(0,'probability'),(1,'dot'),(2,'gradient')]:
  q=cert.get(name);r=canonical[name]
  if mode==1:q=[q];r=[r]
  if not isinstance(q,list) or len(q)!=len(r):raise ValueError('missing lanes')
  for a,b in zip(q,r):
   if not isinstance(a,dict) or a.get('args')!=b['args'] or not isinstance(a.get('claim'),int) or a['claim']<0:raise ValueError('missing/false outward bound')
   if invoke:
    # Reject underclaimed native budget, even if all inputs are exact.
    if a['claim']<b['claim'] or a['claim']>MAX:native(mode,a['args'],a['claim'],False);raise ValueError('underclaimed native budget')
    native(mode,a['args'],a['claim'])
 return True
rows=json.loads(TRACE.read_bytes());certs=[];summaries=[]
for row in rows:
 c,s=exact_row(row);assert validate(c,c);certs.append(c);summaries.append(s)
positive=len(calls)
neg=[];base=certs[0]
for label,patch in [
 ('wrong-proof',lambda c:c['pins'].__setitem__('proof','0'*64)),
 ('missing-lane',lambda c:c['probability'].pop()),
 ('false-mass',lambda c:c['probability'][0]['args'].__setitem__(1,0)),
 ('false-weight-radius',lambda c:c['probability'][0]['args'].__setitem__(4,-1)),
 ('false-ideal',lambda c:c.__setitem__('ideal_point_sha256','0'*64)),
 ('missing-dot-leaf-radius',lambda c:c['dot']['args'].__setitem__(3,-1)),
 ('false-final-claim',lambda c:c['gradient'][0].__setitem__('claim',max(0,c['gradient'][0]['claim']-1)))]:
 c=copy.deepcopy(base)
 if label=='false-final-claim':
  # Pick an actual nonzero conservative claim (on adversarial row first may be zero).
  c=copy.deepcopy(certs[2]);b=certs[2]
  k=next(i for i,r in enumerate(c['gradient']) if r['claim']>0)
  c['gradient'][k]['claim']-=1
 else:b=base;patch(c)
 try:validate(c,b)
 except (ValueError,KeyError,TypeError) as e:neg.append({'case':label,'reason':str(e)})
 else:raise AssertionError(label)
# Actual malformed / negative and native false-bound frames (distinct from host binding).
for mode,args,claim in [(0,[0,L,1,1,1,1,1,1],MAX),(0,[L,0,1,1,1,1,1,1],MAX),(0,[L,L,1,1,-1,1,1,1],MAX),(1,[1,-1,0,0],MAX),(2,[1,1,1,1,1,1],-1),(0,[L,L,Q,Q,1,1,1,1],0),(1,[L,1<<40,1,1],0),(2,[L,Q,1,1,1,1],0)]:
 native(mode,args,claim,False);neg.append({'case':'native rejected malformed/underclaim','mode':mode})
for frame in [b'',b'\x00',b'\xff',b'\x01'+b'\0'*39,b'\x02'+b'\0'*57]:
 r=subprocess.run(['./row_cert.elf'],input=frame,capture_output=True,timeout=2);assert r.returncode!=0 and not r.stdout
 neg.append({'case':'native malformed','frame_sha':SHA(frame)})
bad=copy.deepcopy(rows[0]);bad['replay']['trace'][0]['register_hashes']['1']='0'*64
try:exact_row(bad)
except ValueError as e:neg.append({'case':'forged trace register hash','reason':str(e)})
else:raise AssertionError('forged trace accepted')
raw=json.dumps(certs,separators=(',',':')).encode();P.joinpath('certificates.json').write_bytes(raw)
trace=json.dumps(calls,separators=(',',':')).encode();P.joinpath('native_frames.json').write_bytes(trace)
print(json.dumps({'rows':len(rows),'lanes':len(rows)*256,'accepted_native_positive_frames':positive,'native_total_frames':len(calls),'negative_controls':neg,'summaries':summaries,'certificate_sha256':SHA(raw),'native_sha256':SHA(trace),'conditional_ideal_point_only':True,'proof_pins':PINS},indent=2))

