#!/usr/bin/env python3
# Host authenticates exact captured records and builds canonical trace tag.
# Native compares all tag words, computes direct residual, selects admitted min.
# Tag equality is not signature verification or trust in arbitrary claims.
import hashlib,json,struct,subprocess,random,functools,pathlib,statistics
from fractions import Fraction as F
from fp32 import val
P=pathlib.Path('.');Q=1<<48;L=1<<24;B=1<<54;CAP=1<<58;H=1<<192
sha=lambda b:hashlib.sha256(b).hexdigest()
PINS={'StreamProof.antt':'be53b9ac6442550e51461c2251a70bf2f753424a806860643b920e6d55dcb26a','row_frames.json':'6d00c759e3f5edc135cc955d2777aa0d8b4fdb3b6e485efab2a017f3e39dccee','sharp_center_frames.json':'3baa72471e77cad1001789ea9a1a05152b3e3984b2610df5689d98c4e715a4dc','replay_rows.json':'9ce01aa0ce69d1f536bdb91ee70665329800c03013e799524342a0b3e68e8279','chain_certificates.json':'16f585c70d7ebcc11b826f553f690f253d7847da317493103c4dce1df51c2fc7','row_cert.rt':'24c00e276090470594defdf02fff5e4dbcc5be2daeead80fb60a92c4138545e3','row_cert.elf':'59db39e1138323c4b3a129779e7ab7c65f48fa9605a1a56fd80b907fab742c1a'}
for name,h in PINS.items():assert sha((P/name).read_bytes())==h,name
def ceil(x):return -((-x.numerator)//x.denominator)
def floor(x):return x.numerator//x.denominator
def cdiv(a,b):return (a+b-1)//b
def tag(obj):return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(',',':')).encode()).digest()
def split(t):
 hi,lo=divmod(t,L);return hi+B,lo
def point(v):
 a,b=split(floor(v*Q)),split(ceil(v*Q));return [*a,*b]
def residual(args):
 vl,ll,vu,lu,yl,yu=args
 if not(0<=vl<=2*B and 0<=vu<=2*B and 0<=yl<=yu<=2*B and 0<=ll<L and 0<=lu<L and (vl,ll)<=(vu,lu)):return None
 a=abs((vl-yu)*L+ll);b=abs((vu-yl)*L+lu)
 return max(a,b) if max(a,b)<=CAP else None
frames=[]
def invoke(label,tags,dv,sv,a,d,s,good=True,raw=None):
 if raw is None:
  words=[struct.unpack('>8I',t) for t in tags]
  raw=b'\1'+b''.join(struct.pack('>I',x) for w in zip(*words) for x in w)+b''.join(struct.pack('>Q',z%2**64) for z in [dv,sv,*a,d,s])
 r=subprocess.run(['./row_cert.elf'],input=raw,capture_output=True,timeout=2)
 assert (r.returncode==0)==good,(label,dv,sv,a,d,s,r.returncode,r.stdout.hex())
 if good:
  assert tags[0]==tags[1]==tags[2] and (dv or sv) and (dv==1 and residual(a)==d or dv==0 and a==[0]*6 and d==0) and (sv==1 and 0<=s<=CAP or sv==0 and s==0)
  out=min(d,s) if dv and sv else d if dv else s
  kind=3 if dv and sv and d==s else 1 if dv and (not sv or d<s) else 2
  assert r.stdout==struct.pack('<QQ',out,kind)
 else:assert not r.stdout;out=None;kind=None
 frames.append({'label':label,'input_hex':raw.hex(),'rc':r.returncode,'output_hex':r.stdout.hex()})
 return out,kind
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
def norm(raw):
 sl=sum(a for a,b in raw);su=sum(b for a,b in raw);return [(a/(a+su-b),b/(b+sl-a)) for a,b in raw]
def dist(v,ab):return max(abs(v-ab[0]),abs(v-ab[1]))
rows=json.loads((P/'replay_rows.json').read_bytes());rframes=json.loads((P/'row_frames.json').read_bytes());sframes=json.loads((P/'sharp_center_frames.json').read_bytes());prior=json.loads((P/'chain_certificates.json').read_bytes())
panel=[];rat=[];wins=[0,0,0,0];captured=[]
for row,c in zip(rows,prior):
 id=row['id'];rec=next(r for r in rframes if r['label']=='captured-'+str(id));raw=bytes.fromhex(rec['input_hex']);assert rec['rc']==0 and raw[0]==1 and len(raw)==1+8*(4+256*12)
 nums=struct.unpack('>'+str(4+256*12)+'Q',raw[1:]);head=nums[:4];assert rec['output_hex']==struct.pack('<QQQQ',*head).hex()
 x=[val(int(t,16)) for t in row['x']];g=[val(int(t,16)) for t in row['g']];V=[val(int(t,16)) for t in row['replay']['v']]
 mx=max(x);w=[exact(mx-t) for t in x];p=norm(w);G=max(map(abs,g));mu=(max(-G,sum(min(l*t,h*t) for (l,h),t in zip(p,g))),min(G,sum(max(l*t,h*t) for (l,h),t in zip(p,g))))
 selected=[];ds=[];ss=[];truth=[]
 for i,(v,t,pi) in enumerate(zip(V,g,p)):
  lane=list(nums[4+12*i:4+12*(i+1)]);l,u,sign,a,b,ol,ou,pl,pu,C,yl,yu=lane
  assert [l,u]==c['native_exp'][i] and [ol,ou,pl,pu]==c['native_normalization'][i][2:6]
  assert sign==int(t<0) and a==floor(abs(t)*L) and b==ceil(abs(t)*L)
  # Actual native sharp receipt for same row/lane and row-verified center.
  sr=sframes[id*256+i];args=c['gradient'][i][:-1].copy();args[0]=C;assert args==sr['args']
  C0,q,E,D,es,em=args;s=em+cdiv(q*es,Q)+cdiv(C0*E,L)+cdiv(q*D,Q)
  assert s<=CAP and sr['out']==struct.pack('<Q',s).hex()
  di=point(v)+[yl,yu];d=residual(di);assert d is not None
  # Independent wider rational exp interval, signed four corners.
  z=[a*b for a in pi for b in (t-mu[1],t-mu[0])];ideal=(min(z),max(z));e=dist(v,ideal)
  assert F(yl-B,L)<=ideal[0]<=ideal[1]<=F(yu-B,L) and F(d,Q)>=e and F(s,Q)>=e
  binding=tag({'pins':PINS,'row':id,'lane':i,'row_frame':sha(raw),'lane_values':lane,'observation':row['replay']['v'][i],'sharp':sr,'direct':di})
  out,k=invoke('captured-%d-%d'%(id,i),[binding]*3,1,1,di,d,s)
  assert F(out,Q)>=e and out<=s and out<=d
  captured.append((binding,di,d,s));wins[k]+=1;selected.append(out);ds.append(d);ss.append(s);truth.append(e)
  if s:rat.append(out/s)
 panel.append({'id':id,'max_sharp':max(ss)/Q,'max_direct':max(ds)/Q,'max_selected':max(selected)/Q,'independent_true_error_upper':float(max(truth)),'strict_vs_sharp':sum(a<b for a,b in zip(selected,ss))})
primary=len(frames)
# Synthetic positive/negative/tiny/zero/exact and extreme points. Bounds are
# explicitly generated trusted synthetic certificates, not captured claims.
rng=random.Random(48249)
values=[F(0),F(1,1<<149),-F(1,1<<149),F(1,1<<49),-F(1,1<<49),F(1<<20),-F(1<<20),F(1,3),-F(1,3)]
for k in range(256):
 v=values[k%len(values)] if k<32 else F(rng.randrange(-(1<<40),1<<40),1<<24)
 center=floor(v*L);lo=center-rng.randrange(5);hi=center+rng.randrange(5)+1
 ideal=F(lo+hi,2*L);a=point(v)+[B+lo,B+hi];d=residual(a);assert d is not None
 need=ceil(abs(v-ideal)*Q);s=need+rng.randrange(0,1<<24);assert d>=need
 t=tag(['synthetic',k,a,d,s]);status=[(1,1),(1,0),(0,1)][k%3];dv,sv=status
 out,_=invoke('synthetic-'+str(k),[t]*3,dv,sv,a if dv else [0]*6,d if dv else 0,s if sv else 0)
 assert F(out,Q)>=abs(v-ideal)
# Distinct zero and cap exact, and explicitly unsupported source alternatives.
t=tag(['edges'])
for a,d,s in [(point(F(0))+[B,B],0,0),(point(F(0))+[B,B+CAP//L],CAP,CAP),(point(F(-1,1<<48))+[B,B],1,1)]:
 invoke('edge',[t]*3,1,1,a,d,s)
# Both unsupported must reject. Mismatch, absent tags, malformed, false
# direct claim, unsupported-with-real-content, cap and reversed intervals.
t,a,d,s=next(z for z in captured if z[2]>0 and z[3]>0)
badtag=bytes([t[0]^1])+t[1:]
for tags in [[badtag,t,t],[t,badtag,t],[t,t,badtag]]:invoke('binding-mismatch',tags,1,1,a,d,s,False)
for dv,sv,aa,dd,ss in [(0,0,[0]*6,0,0),(2,1,a,d,s),(0,1,a,0,s),(1,0,a,d,s),(1,1,a,d-1,s),(1,1,a,d,CAP+1),(1,1,[*a[:4],a[5]+1,a[4]],d,s),(1,1,[a[0],L,*a[2:]],d,s),(1,1,point(F(0))+[B,B+CAP//L+1],CAP,s)]:
 invoke('invalid-certificate',[t]*3,dv,sv,aa,dd,ss,False)
raw=bytes.fromhex(frames[0]['input_hex'])
for x in [b'',raw[:20],raw[:-1],raw+b'\0',b'\xff'+raw[1:]]:invoke('malformed',[t]*3,1,1,a,d,s,False,x)
data=json.dumps(frames,separators=(',',':')).encode();(P/'selector_frames.json').write_bytes(data)
print(json.dumps({'pins':PINS,'primary':primary,'frames':len(frames),'accepted':sum(x['rc']==0 for x in frames),'rejected':sum(x['rc']!=0 for x in frames),'choices':{'direct':wins[1],'sharp':wins[2],'tie':wins[3]},'nonzero_sharp_median_selected_ratio':statistics.median(rat),'max_sharp':max(z['max_sharp'] for z in panel),'max_direct':max(z['max_direct'] for z in panel),'max_selected':max(z['max_selected'] for z in panel),'independent_true_error_upper':max(z['independent_true_error_upper'] for z in panel),'rows':panel,'frames_sha256':sha(data)},indent=2))
