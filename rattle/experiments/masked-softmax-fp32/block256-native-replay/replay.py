# SPDX-License-Identifier: Apache-2.0
# Actual 256-lane software replay of exact sm75 decoded reference.
# Python models dispatch/address/scheduler and supplies SFU surrogate words;
# every finite max/add/sub/mul is excuted by fixed256 native Rattle batches.
import subprocess,struct,re,json,hashlib,random,sys
from pathlib import Path
from fp32 import val,rne,add,sub,mul,exp_proxy,recip,toword,SIGN,INF
N=256;D=Path('.')
def h(b):return hashlib.sha256(b).hexdigest()
def finite(w):return (w&0x7fffffff)<INF
def maxword(a,b):
 if val(a)>val(b):return a
 if val(b)>val(a):return b
 return a&b
def lut(a,b,c,code):
 return sum(((code>>((((a>>i)&1)*4)+(((b>>i)&1)*2)+((c>>i)&1)))&1)<<i for i in range(32))
def hx(w):return f'{w:08x}'
def ah(xs):return h(struct.pack('<%dI'%len(xs),*xs))
def bits(xs):return [hx(w) for w in xs]
def fault(msg):raise ValueError(msg)
raw=Path('block_softmax.disasm.txt').read_text().splitlines();decoded=[]
for i,line in enumerate(raw):
 m=re.search(r'/\*([0-9a-f]{4})\*/\s+([@A-Z][^;]*);\s+/\* 0x([0-9a-f]+) \*/',line)
 if m:
  hi=re.search(r'0x([0-9a-f]+)',raw[i+1]);assert hi
  decoded.append({'slot':int(m[1],16)//16,'inst':m[2].strip(),'lo':int(m[3],16),'hi':int(hi[1],16)})
assert len(decoded)==88 and [a['slot'] for a in decoded]==list(range(88))
assert h(b''.join(struct.pack('<QQ',a['lo'],a['hi']) for a in decoded))=='b75bf73f5b3f1a4d6c3c68b48641c63033553fe7211de9c64945a2cc5f027be8'
meta=json.loads(Path('semantic_slots.json').read_text())
assert [(a['slot'],a['inst']) for a in meta]==[(a['slot'],a['inst']) for a in decoded]
ops={'add':add,'sub':sub,'mul':mul,'max':maxword};counter={'batches':0,'ops':0,'mismatches':0,'per_op':dict.fromkeys(ops,0)}
def native(op,a,b,allow_inf=False):
 if len(a)!=N or len(b)!=N or not all(map(finite,a+b)):fault('nonfinite native input')
 exe='mul_batch.elf' if op=='mul' else 'add_batch.elf'
 mode={'add':0,'sub':1,'max':2,'mul':0}[op]
 frame=bytes([mode])+b''.join(struct.pack('>II',x,y) for x,y in zip(a,b))
 result=subprocess.run(['./'+exe],input=frame,capture_output=True,timeout=3)
 if result.returncode!=0 or len(result.stdout)!=8*N:fault('invalid native batch')
 got=list(struct.unpack('<%dQ'%N,result.stdout))
 want=[ops[op](x,y) for x,y in zip(a,b)]
 if got!=want:fault('arithmetic bit mismatch')
 counter['batches']+=1;counter['ops']+=N;counter['per_op'][op]+=N
 if not allow_inf and not all(map(finite,got)):fault('nonfinite intermediate')
 return got
def ref_tree(a,op):
 # Independent structural two-level reduction with warp-local descending XOR,
 # then warp-partials descending cross-group XOR; no decoded register state.
 partial=[]
 for w in range(8):
  xs=a[w*32:(w+1)*32]
  for d in [16,8,4,2,1]:xs=[op(xs[i],xs[i^d]) for i in range(32)]
  assert len(set(xs))==1;partial.append(xs[0])
 xs=partial.copy()
 for d in [4,2,1]:xs=[op(xs[i],xs[i^d]) for i in range(8)]
 assert len(set(xs))==1
 return xs[0],partial
def proxy_exp(a):
 if not finite(a):fault('bad EX2 input')
 if 0<(a&0x7fffffff)<0x00800000:a=a&SIGN
 return exp_proxy(a)
def reference(x,g):
 m,maxp=ref_tree(x,maxword);shift=[sub(v,m) for v in x]
 scaled=[mul(v,0x3fb8aa3b) for v in shift];e=[proxy_exp(v) for v in scaled]
 mass,massp=ref_tree(e,add);inv=recip(mass)
 p=[mul(v,inv) for v in e];term=[mul(a,b) for a,b in zip(p,g)]
 dot,dotp=ref_tree(term,add);diff=[sub(v,dot) for v in g];v=[mul(a,b) for a,b in zip(p,diff)]
 return {'max':m,'max_partial':maxp,'shift':shift,'scaled':scaled,'exp':e,'mass':mass,'mass_partial':massp,'inv':inv,'p':p,'term':term,'dot':dot,'dot_partial':dotp,'diff':diff,'v':v}
def replay(x,g,expected,slots=decoded,force_bad_sfu=False):
 if len(x)!=N or len(g)!=N or any(not finite(w) or (w&0x7fffffff)>0x42000000 for w in x) or any(not finite(w) or (w&0x7fffffff)>0x49800000 for w in g):fault('domain')
 regs={};P=None;shared={};published=False;read=False;reuse=True;phase=0;bar=[];trace=[];output=None
 IBASE=0x10000000;OBASE=0x20000000
 def reg(s):
  if s=='RZ':return [0]*N
  r=int(s[1:].split('.')[0])
  if r not in regs:fault('undefined register R'+str(r))
  return regs[r].copy()
 def put(s,v):
  if s=='RZ':fault('write RZ')
  r=int(s[1:]);assert len(v)==N;regs[r]=list(v)
 def match(p):return re.fullmatch(p,inst)
 def ck(s,v,kind):
  if reg(s)!=v:fault('checkpoint '+kind)
 for item in slots:
  slot=item['slot'];inst=item['inst'];w=None
  if inst=='SKIP':continue
  if (q:=match(r'MOV (R\d+), c\[0x0\]\[0x28\]')):put(q[1],[0]*N)
  elif (q:=match(r'S2R (R\d+), SR_TID.X')):put(q[1],list(range(N)))
  elif (q:=match(r'MOV (R\d+), (0x[\da-f]+)')):put(q[1],[int(q[2],16)]*N)
  elif (q:=match(r'IMAD.WIDE.U32 (R\d+), (R\d+), (R\d+), c\[0x0\]\[(0x[\da-f]+)\]')):
   base={0x160:IBASE,0x168:OBASE}[int(q[4],16)]
   a=reg(q[2]);b=reg(q[3]);w=[base+y*z for y,z in zip(a,b)]
   assert w==[base+8*i for i in range(N)]
   put(q[1],w);put('R'+str(int(q[1][1:])+1),[0]*N)
  elif (q:=match(r'LDG.E.64.SYS (R\d+), \[(R\d+)\]')):
   assert reg(q[2])==[IBASE+8*i for i in range(N)]
   put(q[1],x);put('R'+str(int(q[1][1:])+1),g)
  elif (q:=match(r'LOP3.LUT P0, RZ, (R\d+(?:\.reuse)?), (0x[\da-f]+), RZ, (0x[\da-f]+), !PT')):
   P=[lut(v,int(q[2],16),0,int(q[3],16))!=0 for v in reg(q[1])]
   if P!=[i%32!=0 for i in range(N)]:fault('writer predicate')
  elif (q:=match(r'LOP3.LUT (R\d+), (R\d+), (0x[\da-f]+), RZ, (0x[\da-f]+), !PT')):
   put(q[1],[lut(v,int(q[3],16),0,int(q[4],16)) for v in reg(q[2])])
  elif (q:=match(r'SHF.L.U32 (R\d+), (R\d+), (0x[\da-f]+), RZ')):
   put(q[1],[(v<<int(q[3],16))&0xffffffff for v in reg(q[2])])
  elif (q:=match(r'SHF.R.U32.HI (R\d+), RZ, (0x[\da-f]+), (R\d+)')):
   put(q[1],[v>>int(q[2],16) for v in reg(q[3])])
  elif (q:=match(r'SHFL.BFLY PT, (R\d+), (R\d+), (0x[\da-f]+), 0x1f')):
   a=reg(q[2]);d=int(q[3],16);assert d in [1,2,4,8,16]
   put(q[1],[a[(i//32)*32+((i%32)^d)] for i in range(N)])
  elif (q:=match(r'FMNMX (R\d+), (R\d+), (R\d+), !PT')):
   put(q[1],native('max',reg(q[2]),reg(q[3])))
  elif (q:=match(r'@!P0 STS \[(R\d+)\], (R\d+)')):
   if not reuse or P is None:fault('missing reuse barrier')
   a=reg(q[1]);v=reg(q[2]);shared={}
   for lane in range(N):
    if not P[lane]:
     off=a[lane]
     if off%4 or off<0 or off>=32 or off in shared:fault('writer alignment/alias')
     if off!=lane//32*4:fault('wrong writer address')
     shared[off]=v[lane]
   if set(shared)!=set(range(0,32,4)):fault('writer coverage')
   partial=[shared[i] for i in range(0,32,4)]
   if partial!=expected[['max_partial','mass_partial','dot_partial'][phase]]:fault('partial mismatch phase'+str(phase))
   published=False;read=False;reuse=False
  elif match(r'BAR.SYNC 0x0'):
   if not published:
    if reuse or set(shared)!=set(range(0,32,4)):fault('publish without all writers')
    published=True;bar.append((slot,'publish',phase))
   elif read and not reuse:
    reuse=True;bar.append((slot,'reuse',phase));phase+=1
   else:fault('unexpected barrier')
  elif (q:=match(r'LDS.U (R\d+), \[(R\d+)\]')):
   if not published or read or reuse:fault('read before publication')
   off=reg(q[2])
   if off!=[(i%8)*4 for i in range(N)]:fault('reader addresses')
   put(q[1],[shared[v] for v in off]);read=True
  elif (q:=match(r'FADD (R\d+), (R\d+), -(R\d+)')):
   put(q[1],native('sub',reg(q[2]),reg(q[3])))
  elif (q:=match(r'FADD (R\d+), (R\d+), (R\d+)')):
   put(q[1],native('add',reg(q[2]),reg(q[3])))
  elif (q:=match(r'FMUL (R\d+), (R\d+), 1.4426950216293334961')):
   put(q[1],native('mul',reg(q[2]),[0x3fb8aa3b]*N))
  elif (q:=match(r'FMUL (R\d+), (R\d+), (R\d+)')):
   put(q[1],native('mul',reg(q[2]),reg(q[3])))
  elif (q:=match(r'MUFU.(EX2|RCP) (R\d+), (R\d+)')):
   a=reg(q[3])
   # Supplied proxy outputs are generated in independent reference, not claimed
   # hardware MUFU. Explicitly check input at this SFU boundary.
   if q[1]=='EX2':
    if a!=expected['scaled']:fault('EX2 input mismatch')
    supplied=expected['exp'].copy()
   else:
    if a!=[expected['mass']]*N:fault('RCP input mismatch')
    supplied=[expected['inv']]*N
   if force_bad_sfu:supplied[0]=INF
   if not all(map(finite,supplied)):fault('nonfinite SFU supplied response')
   put(q[2],supplied)
  elif (q:=match(r'STG.E.64.SYS \[(R\d+)\], (R\d+)')):
   if phase!=3 or not reuse:fault('incomplete CTA phase')
   assert reg(q[1])==[OBASE+8*i for i in range(N)]
   output=(reg(q[2]),reg('R'+str(int(q[2][1:])+1)))
  elif match(r'EXIT'):
   if slot!=80 or output is None:fault('bad exit')
   break
  else:fault('unknown instruction '+inst)
  # Check independent reference at meaningful actual decoded program points.
  if slot==28:ck('R13',[expected['max']]*N,'global max')
  if slot==29:ck('R13',expected['shift'],'shift')
  if slot==30:ck('R13',expected['scaled'],'scaled')
  if slot==31:ck('R13',expected['exp'],'exp')
  if slot==52:ck('R7',[expected['mass']]*N,'mass')
  if slot==54:ck('R8',expected['p'],'probability')
  if slot==55:ck('R9',expected['term'],'dot terms')
  if slot==74:ck('R2',[expected['dot']]*N,'dot')
  if slot==75:ck('R9',expected['diff'],'difference')
  if slot==77:ck('R9',expected['v'],'vjp')
  # Per-word stage receipt uses last destination when possible plus all register state hash.
  trace.append({'slot':slot,'inst':inst,'register_hashes':{str(k):ah(v) for k,v in sorted(regs.items())}})
 if output!=(expected['p'],expected['v']):fault('output mismatch')
 if bar!=[(21,'publish',0),(36,'reuse',0),(44,'publish',1),(46,'reuse',1),(67,'publish',2),(78,'reuse',2)]:fault('barrier sequence')
 return {'trace':trace,'barriers':bar,'p':bits(output[0]),'v':bits(output[1])}
rng=random.Random(25688);rows=[]
for i in range(12):
 x=[toword(rng.uniform(-32,32)) for _ in range(N)];g=[toword(rng.uniform(-2**20,2**20)) for _ in range(N)]
 if i==0:x=[0]+[0xc1902cb3]*255;g=[0]*N
 if i==1:x=[0xc1902cb3]*255+[0];g=[0]*N
 if i==2:x=[0]*N;g=[0x49800000]+[0x3d000000]*254+[0xc9800000]
 if i==3:x=[0x42000000,0xc2000000]*128;g=[0x49800000,0xc9800000]*128
 if i==4:x=[0,1,0x80000000,0x80000001]*64;g=[1,0x80000001,0,0x80000000]*64
 if i==5:x=[0x80000000]*N;g=[0x80000000]*N
 if i==6:x=[0x3f800000]*N;g=[0x49800000]*N
 r=reference(x,g);v=replay(x,g,r);rows.append({'id':i,'x':bits(x),'g':bits(g),'sfus':{'EX2':bits(r['exp']),'RCP':hx(r['inv'])},'reference_mass':hx(r['mass']),'reference_dot':hx(r['dot']),'replay':v})
positive=dict(counter);positive['per_op']=dict(counter['per_op'])
# Isolated synthetic semantic mutants; exact valid source never altered.
negative=[];x=[int(w,16) for w in rows[8]['x']];g=[int(w,16) for w in rows[8]['g']];r=reference(x,g)
for label,slot,inst in [('wrong-writer-shift',17,'SHF.L.U32 R4, R4, 0x1, RZ'),('missing-reuse-barrier',36,'SKIP'),('max-to-add',9,'FADD R7, R2, R7'),('vjp-sign',75,'FADD R9, R3, R2'),('wrong-local-shuffle',8,'SHFL.BFLY PT, R7, R2, 0x8, 0x1f')]:
 ss=[dict(a) for a in decoded];ss[slot]['inst']=inst
 try:replay(x,g,r,ss)
 except ValueError as e:negative.append({'case':label,'rc':'REJECT','reason':str(e)})
 else:fault('accepted mutant '+label)
for label,xx,gg,bad in [('nonfinite-input',[0x7fc00000]+x[1:],g,False),('overbound-input',[0x42000001]+x[1:],g,False),('short-row',x[:-1],g,False),('nonfinite-sfu',x,g,True)]:
 try:replay(xx,gg,r,force_bad_sfu=bad)
 except ValueError as e:negative.append({'case':label,'rc':'REJECT','reason':str(e)})
 else:fault('accepted invalid '+label)
# Isolated actual overflow operation and malformed batch interface controls.
edge=[]
for op,a,b in [('add',0x7f7fffff,0x7f7fffff),('mul',0x7f7fffff,0x40000000),('sub',0xff7fffff,0x7f7fffff)]:
 z=native(op,[a]*N,[b]*N,True);assert all((w&0x7fffffff)==INF for w in z)
 edge.append({'op':op,'output':hx(z[0]),'count':N})
for exe,frame in [('add_batch.elf',b'\0'),('mul_batch.elf',b'\0'),('add_batch.elf',b'\xff'),('mul_batch.elf',b'\xff'),('add_batch.elf',b'\x00'+struct.pack('>II',0x7fc00000,0)*N),('mul_batch.elf',b'\x00'+struct.pack('>II',0x7fc00000,0)*N),('add_batch.elf',b'\x00'+struct.pack('>II',0,0)*N+b'\0')]:
 z=subprocess.run(['./'+exe],input=frame,capture_output=True,timeout=2);assert z.returncode!=0;negative.append({'case':'batch '+exe,'rc':z.returncode,'frame_hash':h(frame)})
raw=json.dumps(rows,separators=(',',':')).encode();D.joinpath('replay_rows.json').write_bytes(raw)
receipt={'rows':len(rows),'lanes_per_row':N,'checkpoints_per_row':10,'positive_arithmetic':positive,'overflow_edge_batches':edge,'negative_controls':negative,'trace_sha256':h(raw),'exact_slot_text_sha256':'b75bf73f5b3f1a4d6c3c68b48641c63033553fe7211de9c64945a2cc5f027be8','scope':'software replay of fixed abstract decoded semantics; actual native per-op Rattle finite add/sub/mul/max, independently checked exact arithmetic; supplied CPU SFU surrogate; no physical GPU or scheduler proof'}
print(json.dumps(receipt,indent=2))

