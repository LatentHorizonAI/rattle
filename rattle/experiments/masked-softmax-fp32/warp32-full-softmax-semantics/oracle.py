#!/usr/bin/env python3
"""Independent exact rational interpreter of published NVIDIA reference
operands. Exponent functions are synthetic positive stubs, not actual exp2."""
from pathlib import Path
from fractions import Fraction as F
from collections import Counter
from random import Random
import hashlib,re,struct,json
D=Path(__file__).resolve().parent
s=(D/'Butterfly.antt').read_text()
words=[(int(a),int(b)) for _,a,b in re.findall(r'^w(\d+) = \((\d+),(\d+)\)$',s,re.M)]
assert len(words)==48
pack=lambda words:b''.join(struct.pack('<QQ',a,b) for a,b in words)
assert hashlib.sha256(pack(words)).hexdigest()=='0bbe2112de6dfe7a23bcbac7a0bcb0511757ae5d0f8427299ac2f671fe2c1b1b'
dis=(D/'peer-warp_softmax.disasm.txt').read_text().split('.text.softmax_warp32:')[-1]
pat=r'/\*([0-9a-f]{4})\*/\s+(.*?)\s*/\*\s*(0x[0-9a-f]+)\s*\*/\s*/\*\s*(0x[0-9a-f]+)\s*\*/'
ops=[(int(j,16),op.strip().rstrip(';').strip(),int(a,16),int(b,16)) for j,op,a,b in re.findall(pat,dis,re.S)]
assert len(ops)==48 and [x[0] for x in ops]==list(range(0,768,16)) and [(x[2],x[3]) for x in ops]==words
ptx=(D/'peer-warp_softmax.ptx').read_text()
assert '.reqntid 32,1,1' in ptx
assert [int(d) for d in re.findall(r'shfl\.sync\.bfly\.b32 .*?,(\d+),31,0xffffffff;',ptx)]==[16,8,4,2,1]*3
assert hashlib.sha256((D/'peer-warp_softmax.disasm.txt').read_bytes()).hexdigest()=='e43ab8588591322b8fbddf55374742fce8e2b6a5e0626eb8e31062cb8a7edba1'
K=F(12102203,8388608);assert F(struct.unpack('<f',struct.pack('<I',0x3fb8aa3b))[0])==K
def reg(tok):return int(tok.strip()[1:])
def execute(ops,X,Y,mem,ex,rc):
    R=[[F(0)]*32 for _ in range(256)];P=[[Counter() for _ in range(32)] for _ in range(256)]
    stores=[];stages=[];loaded=0
    def read(t):
        t=t.strip()
        if t.startswith('-R'):return [-x for x in R[reg(t[1:])]]
        if t.startswith('R'):return R[reg(t)]
        if t=='1.4426950216293334961':return [K]*32
        return [F(t)]*32
    for off,op,lo,hi in ops:
        slot=off//16;tokens=op.split(None,1);name=tokens[0];args=[x.strip() for x in tokens[1].split(',')] if len(tokens)>1 else []
        if name=='EXIT':break
        if name=='MOV':
            if args[1].startswith('c['):continue
            R[reg(args[0])]=[int(args[1],16)]*32
        elif name=='S2R':
            assert args[1]=='SR_TID.X';R[reg(args[0])]=list(range(32))
        elif name=='IMAD.WIDE.U32':
            dst,a,b=map(reg,args[:3]);offcb=int(re.search(r'c\[0x0\]\[(0x[0-9a-f]+)\]',args[3]).group(1),16)
            base={0x160:X,0x168:Y}[offcb];R[dst]=[base+x*y for x,y in zip(R[a],R[b])]
        elif name=='LDG.E.64.SYS':
            dst=reg(args[0]);addr=reg(args[1].strip('[]'));ad=list(R[addr])
            R[dst]=[mem(a) for a in ad];R[dst+1]=[mem(a+4) for a in ad]
            P[dst]=[Counter({i:1}) for i in range(32)];loaded+=64
        elif name=='SHFL.BFLY':
            assert args[0]=='PT' and int(args[4],16)==31
            dst,src=map(reg,args[1:3]);d=int(args[3],16)
            R[dst]=[R[src][l^d] for l in range(32)];P[dst]=[P[src][l^d].copy() for l in range(32)]
        elif name in ('FMNMX','FADD','FMUL'):
            dst=reg(args[0]);a,b=read(args[1]),read(args[2])
            if name=='FMNMX':assert args[3]=='!PT';v=[max(x,y) for x,y in zip(a,b)]
            elif name=='FADD':v=[x+y for x,y in zip(a,b)]
            else:v=[x*y for x,y in zip(a,b)]
            if slot in [6,8,10,12,14,19,21,23,25,27,32,34,36,38,40]:
                x,y=reg(args[1]),reg(args[2]);u=[c+d for c,d in zip(P[x],P[y])]
                P[dst]=u;stages.append((slot,u,list(v)))
            R[dst]=v
            if slot==30:P[dst]=[Counter({i:1}) for i in range(32)]
        elif name in ('MUFU.EX2','MUFU.RCP'):
            dst,src=map(reg,args);fun=ex if name=='MUFU.EX2' else rc
            R[dst]=[fun(x) for x in R[src]]
            if slot==17:P[dst]=[Counter({i:1}) for i in range(32)]
        elif name=='STG.E.64.SYS':
            addr=reg(args[0].strip('[]'));src=reg(args[1]);stores=list(zip(R[addr],R[src],R[src+1]))
        else:raise AssertionError(op)
    return stores,stages,loaded
def ex1(t):return F(1)/(1+(t+3)**2)
def ex2(t):return F(1)+(t-1)**2
def rc(t):return 1/t if t else F(0)
def ideal(xs,gs,ex,rc):
    m=max(xs);w=[ex((x-m)*K) for x in xs];D=sum(w);p=[x*rc(D) for x in w];dot=sum(a*b for a,b in zip(p,gs));v=[a*(b-dot) for a,b in zip(p,gs)]
    return m,w,D,p,dot,v
r=Random(7612);cases=outputs=addresses=membership=scalarchecks=0
for i in range(256):
    xs=[F(r.randint(-64,64),2) for _ in range(32)];gs=[F(r.randint(-1000,1000),r.randint(1,3)) for _ in range(32)]
    if i%16==0:xs=[F(4)]*32
    ex=ex1 if i%2 else ex2
    X=8*r.randint(1,10000);Y=X+256+8*r.randint(0,1000)
    memory={X+8*j:xs[j] for j in range(32)}|{X+8*j+4:gs[j] for j in range(32)}
    got,stages,loaded=execute(ops,X,Y,lambda a:memory.get(a,F(a+1,7)),ex,rc)
    m,w,D,p,dot,v=ideal(xs,gs,ex,rc)
    assert len(stages)==15 and loaded==64 and stages[4][2]==[m]*32 and stages[9][2]==[D]*32 and stages[14][2]==[dot]*32
    scalarchecks+=96
    for (_,P,_),d in zip(stages,[16,8,4,2,1]*3):
        for l,c in enumerate(P):
            assert c==Counter({j:1 for j in range(32) if j%d==l%d});membership+=32
    for l,(addr,a,b) in enumerate(got):
        assert addr==Y+8*l and a==p[l] and b==v[l];outputs+=2;addresses+=1
    assert sum(p)==1 and sum(v)==0;cases+=1
# Exact source mutant text hashes and independent erroneous operand interpretation.
bad=list(words);lo,hi=bad[6];bad[6]=((lo&~65535)|0x7221,hi)
assert hashlib.sha256(pack(bad)).hexdigest()=='10124202ab5252e6aa7cd9d0f25203160f4e7e3d9c7b471bad946edf837060be'
bad=list(words);lo,hi=bad[41];bad[41]=(lo^(1<<63),hi)
assert hashlib.sha256(pack(bad)).hexdigest()=='dcd7edf63a67705b759d56b9ed90848534c1aff3a7e9b809926e1c19b15ddc88'
xs=[F(i-16) for i in range(32)];gs=[F(i+1) for i in range(32)];X,Y=8,264
memory={X+8*j:xs[j] for j in range(32)}|{X+8*j+4:gs[j] for j in range(32)}
mem=lambda a:memory.get(a,F(a+1,7));want=execute(ops,X,Y,mem,ex1,rc)[0]
for slot,new in [(6,'FADD R5, R2, R5'),(41,'FADD R7, R3, R2'),(27,'FADD R4, R0, R4'),(40,'FADD R2, R0, R7')]:
    a=list(ops);off,old,lo,hi=a[slot];a[slot]=(off,new,lo,hi);assert execute(a,X,Y,mem,ex1,rc)[0]!=want
M=2**64-1;valid=invalid=0
def guard(x,y,b,t,m):return b==1 and t==32 and m==0xffffffff and 0<x<=M-256 and 0<y<=M-256 and x%8==y%8==0 and (x+256<=y or y+256<=x)
for x,y,b,t,m in [(8,264,1,32,0xffffffff),(8,272,1,32,0xffffffff),(M-263,8,1,32,0xffffffff),(0,264,1,32,0xffffffff),(8,256,1,32,0xffffffff),(4,264,1,32,0xffffffff),(8,264,1,31,0xffffffff),(8,264,1,32,0x7fffffff),(8,264,2,32,0xffffffff),(M-7,8,1,32,0xffffffff)]:
    if guard(x,y,b,t,m):
        assert all((x+8*i)%8==0 and x+8*i+8<=x+256<=M and (y+8*i+4)%4==0 for i in range(32))
        assert all(x+8*i+8<=y+8*j or y+8*j+8<=x+8*i for i in range(32) for j in range(32));valid+=1
    else:invalid+=1
print(json.dumps(dict(exact_vendor_words=48,exact_text_sha256=hashlib.sha256(pack(words)).hexdigest(),rational_fixtures=cases,output_components=outputs,address_checks=addresses,intermediate_scalar_checks=scalarchecks,stage_leaf_membership_checks=membership,peer_mutant_hashes=2,wrong_semantics_controls=4,guard_valid=valid,guard_invalid=invalid,native_gpu_execution=False,actual_exp=False),sort_keys=True))
