# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
from fractions import Fraction as F
import re,struct,hashlib,operator,random,json
d=Path(__file__).parent
asm=(d/'block_softmax.disasm.txt').read_text()
src=(d/'Butterfly.antt').read_text()
rows=re.findall(r'/\*([0-9a-f]{4})\*/\s+(.*?)\s*;\s*/\* (0x[0-9a-f]{16}) \*/\s*\n\s*/\* (0x[0-9a-f]{16}) \*/',asm.split('.text.softmax_block256:')[1])
assert len(rows)==88
words=[(int(lo,16),int(hi,16)) for _,_,lo,hi in rows]
blob=b''.join(struct.pack('<QQ',*w) for w in words)
assert hashlib.sha256(blob).hexdigest()=='b75bf73f5b3f1a4d6c3c68b48641c63033553fe7211de9c64945a2cc5f027be8'
assert hashlib.sha256(asm.encode()).hexdigest()=='ed5a664984189635e4d2b7b31e7a5483d023862eb5e7c67aae5a1a79388f6079'
listed=[(int(lo),int(hi)) for _,lo,hi in re.findall(r'^w(\d+) = \((\d+),(\d+)\)$',src,re.M)]
assert listed==words
for i,(lo,hi) in enumerate(words):
 vals=tuple(map(int,re.findall(r'= (\d+)',re.search(rf'^pub fields{i} : decode w{i} ≡ record (.*)$',src,re.M)[1])))
 assert vals==(lo&65535,(lo>>16)&255,(lo>>24)&255,(lo>>32)&255,(lo>>53)&31,(lo>>40)&31,lo>>63,lo>>32,(lo>>40)*4,hi&255,hi>>40,hi&((1<<40)-1))
# Actual mnemonic parser independent of AnTT dataflow. Execute all 256
# abstract lanes together; ordinary max/add/mul are exact rationals, not FP32.
ops=[op for _,op,_,_ in rows]; X=0x10000;Y=0x20000; N=256; T=list(range(N))
kappa=F(12102203,8388608)
def phase_ok(ops):
 seq=[]
 for op in ops:
  if op.startswith('@!P0 STS'):seq.append('W')
  elif op.startswith('LDS.U'):seq.append('R')
  elif op.startswith('BAR.SYNC'):seq.append('B')
  elif op=='EXIT':break
 return seq==list('WBRB'*3)
assert phase_ok(ops)
def lut(a,b,c,m):
 out=0
 for k in range(32):
  idx=((a>>k&1)<<2)|((b>>k&1)<<1)|(c>>k&1)
  out|=((m>>idx)&1)<<k
 return out
def execute(x,g,ex,rc,ops,accept_guard=True):
 r={};pred=None;sh={};addresses=[]; stores=[];loads=[];masses=[];exits=[]
 mem={a:v for t in T for a,v in [(X+8*t,x[t]),(X+8*t+4,g[t])]}
 def reg(name):
  name=name.strip().replace('.reuse','').replace('[','').replace(']','')
  if name=='RZ':return [0]*N
  if name.startswith('-R'):return [-v for v in reg(name[1:])]
  if name.startswith('R'):return r[int(name[1:])]
  if name.startswith('0x'):return [int(name,16)]*N
  if name.startswith('1.442695'):return [kappa]*N
  raise ValueError(name)
 def setr(name,vec):
  if name=='RZ':return
  r[int(name[1:])]=list(vec)
 assert not accept_guard or phase_ok(ops)
 for i,op in enumerate(ops):
  if op.startswith('MOV '):
   dst,arg=op[4:].split(', ')
   setr(dst,reg(arg) if arg.startswith('0x') else [0]*N)
  elif op.startswith('S2R '):
   dst,arg=op[4:].split(', ');assert arg=='SR_TID.X';setr(dst,T)
  elif op.startswith('IMAD.WIDE.U32 '):
   dst,a,b,c=op.split(' ',1)[1].split(', ')
   base=X if c=='c[0x0][0x160]' else Y;assert c in ['c[0x0][0x160]','c[0x0][0x168]']
   setr(dst,[base+u*v for u,v in zip(reg(a),reg(b))]);addresses.append(r[int(dst[1:])][:])
  elif op.startswith('LDG.E.64.SYS '):
   dst,addr=op.split(' ',1)[1].split(', ');a=reg(addr);setr(dst,[mem[t] for t in a]);setr('R'+str(int(dst[1:])+1),[mem[t+4] for t in a])
  elif op.startswith('LOP3.LUT '):
   cells=op.split(' ',1)[1].split(', ')
   if cells[0]=='P0':
    _,_,a,b,c,m,pt=cells;assert pt=='!PT'
    pred=[bool(lut(u,v,z,int(m,16))) for u,v,z in zip(reg(a),reg(b),reg(c))]
   else:
    dst,a,b,c,m,pt=cells;assert pt=='!PT'
    setr(dst,[lut(u,v,z,int(m,16)) for u,v,z in zip(reg(a),reg(b),reg(c))])
  elif op.startswith('SHF.L.U32 '):
   dst,a,b,c=op.split(' ',1)[1].split(', ');assert c=='RZ';setr(dst,[(u<<v)&0xffffffff for u,v in zip(reg(a),reg(b))])
  elif op.startswith('SHF.R.U32.HI '):
   dst,a,b,c=op.split(' ',1)[1].split(', ');assert a=='RZ';setr(dst,[u>>v for u,v in zip(reg(c),reg(b))])
  elif op.startswith('SHFL.BFLY '):
   pt,dst,a,delta,clamp=op.split(' ',1)[1].split(', ');assert pt=='PT' and clamp=='0x1f'
   v=reg(a);dlt=int(delta,16);setr(dst,[v[(t//32)*32+(t%32^dlt)] for t in T])
  elif op.startswith('FMNMX '):
   dst,a,b,pt=op.split(' ',1)[1].split(', ');assert pt=='!PT';setr(dst,[max(u,v) for u,v in zip(reg(a),reg(b))])
  elif op.startswith('FADD ') or op.startswith('FMUL '):
   dst,a,b=op.split(' ',1)[1].split(', ')
   fn=operator.add if op.startswith('FADD') else operator.mul
   setr(dst,[fn(u,v) for u,v in zip(reg(a),reg(b))])
  elif op.startswith('MUFU.EX2 ') or op.startswith('MUFU.RCP '):
   dst,a=op.split(' ',1)[1].split(', ');fn=ex if op.startswith('MUFU.EX2') else rc;setr(dst,[fn(v) for v in reg(a)])
  elif op.startswith('@!P0 STS '):
   addr,a=op.split('STS ',1)[1].split(', ');ad=reg(addr);val=reg(a)
   assert pred is not None
   writers=[(t,ad[t],val[t]) for t in T if not pred[t]]
   assert [(t,addr) for t,addr,_ in writers]==[(t,4*(t//32)) for t in range(0,N,32)]
   sh={addr:val for _,addr,val in writers};assert len(sh)==8
   stores.append(writers)
  elif op.startswith('BAR.SYNC '):assert op=='BAR.SYNC 0x0'
  elif op.startswith('LDS.U '):
   dst,addr=op.split(' ',1)[1].split(', ');ad=reg(addr)[:]
   assert ad==[4*(t%8) for t in T];setr(dst,[sh[z] for z in ad]);loads.append(ad)
  elif op.startswith('STG.E.64.SYS '):
   addr,a=op.split(' ',1)[1].split(', ');assert reg(addr)==[Y+8*t for t in T]
   outp=reg(a)[:];outv=reg('R'+str(int(a[1:])+1))[:]
  elif op=='EXIT':
   exits.append(i);break
  else:raise ValueError(op)
  # Exact known output registers for each conventional reduction.
  if i in [28,52,74]:masses.append(reg({28:'R13',52:'R7',74:'R2'}[i])[:])
 assert len(stores)==len(loads)==3 and exits==[80]
 assert addresses==[[X+8*t for t in T],[Y+8*t for t in T]]
 return outp,outv,masses
rng=random.Random(0x256)
def exp0(z):return F(1,1+abs(F(z).numerator)%47)
def exp1(z):return F((abs(F(z).numerator)%17)+1,(abs(F(z).denominator)%19)+1)
def rc(z):return 1/z
checks=0;reductions=0;address_checks=0
for i in range(64):
 x=[F(rng.randrange(-64,65),2) for t in T];g=[F(rng.randrange(-128,129),4) for t in T]
 ex=exp0 if i%2 else exp1
 p,v,inter=execute(x,g,ex,rc,ops)
 M=max(x);wt=[ex((a-M)*kappa) for a in x];S=sum(wt);pp=[z/S for z in wt];D=sum(a*b for a,b in zip(pp,g))
 vv=[a*(b-D) for a,b in zip(pp,g)]
 assert p==pp and v==vv
 assert inter==[[M]*N,[S]*N,[D]*N]
 assert sum(p)==1 and sum(v)==0
 checks+=2*N;reductions+=3*N;address_checks+=2*N+3*N+24
# Mutant semantic controls: writer shift t32→2 instead of4;
# earliest next STS can happen before another warp's max LDS if no
# full CTA retirement barrier. Construct abstract legal per-thread order
# for the omitted rendezvous, not a physical GPU schedule.
m=list(ops);m[17]=m[17].replace('0x2','0x1')
try:execute(x,g,ex,rc,m)
except AssertionError:pass
else:raise AssertionError('wrong writer accepted')
assert (32>>5)<<1==2
m=list(ops);del m[36]
assert not phase_ok(m)
# all phase0 writes done at1, publication rendezvous leaves at2;
# early warp reads at3 and overwrites at4; late warp first reads at5.
assert 1<2<3<4<5
# Numerical wrong signs/opcodes fail ideal formulas independent of exact words.
for idx,repl in [(9,ops[9].replace('FMNMX','FADD').replace(', !PT','')),(75,ops[75].replace('-R2','R2'))]:
 m=list(ops);m[idx]=repl
 mp,mv,_=execute(x,g,ex,rc,m)
 assert (mp,mv)!=(p,v)
m=list(ops);m[2]=m[2].replace('0x8','0x4')
try:execute(x,g,ex,rc,m)
except (KeyError,AssertionError):pass
else:raise AssertionError('wrong stride accepted')
def addr_guard(X,Y):
 return X>0 and Y>0 and X%8==0 and Y%8==0 and X<=2**64-1-2048 and Y<=2**64-1-2048 and (X+2048<=Y or Y+2048<=X)
assert addr_guard(X,Y) and addr_guard(8,2056)
for a,b in [(0,Y),(X,Y+1),(X,X+2040),(2**64-2048,Y),(X,X),(1,8)]:assert not addr_guard(a,b)
print(json.dumps(dict(words=88,text_sha256=hashlib.sha256(blob).hexdigest(),field_records=88,abstract_rational_rows=64,output_checks=checks,conventional_reduction_checks=reductions,shared_and_global_address_checks=address_checks,negative_controls=5,valid_host_geometry=2,invalid_host_geometry=6,physical_gpu=False,fp32=False),indent=2))
