#!/usr/bin/env python3
from pathlib import Path
from fractions import Fraction as F
from collections import Counter
from random import Random
import hashlib,re,struct,json
D=Path(__file__).resolve().parent
def words_from_source(s):
    ws={int(j):(int(a),int(b)) for j,a,b in re.findall(r'^w(\d+) = \((\d+),(\d+)\)$',s,re.M)}
    order=re.search(r'^actual_words = (.*)$',s,re.M).group(1)
    return [ws[int(j)] for j in re.findall(r'w(\d+)',order)]
s=(D/'Butterfly.antt').read_text()
words=words_from_source(s);assert len(words)==24
pack=lambda words:b''.join(struct.pack('<QQ',a,b) for a,b in words)
assert hashlib.sha256(pack(words)).hexdigest()=='86f225bb27f34e8b9d07c2ba25631c0f034f22b262a4e9587ac39550bbaaeee6'
dis=(D/'peer-warp_sum.disasm.txt').read_text().split('.text.warp_sum:')[-1]
pat=r'/\*([0-9a-f]{4})\*/\s+(.*?)\s*/\*\s*(0x[0-9a-f]+)\s*\*/\s*/\*\s*(0x[0-9a-f]+)\s*\*/'
ops=[(int(j,16),op.strip().rstrip(';').strip(),int(a,16),int(b,16)) for j,op,a,b in re.findall(pat,dis,re.S)]
assert len(ops)==24 and [x[0] for x in ops]==list(range(0,384,16)) and [(x[2],x[3]) for x in ops]==words
ptx=(D/'peer-warp_sum.ptx').read_text()
assert '.reqntid 32,1,1' in ptx
assert [int(d) for d in re.findall(r'shfl\.sync\.bfly\.b32 .*?,(\d+),31,0xffffffff;',ptx)]==[16,8,4,2,1]
# Parse actual vendor operands independently of AnTT register descriptions.
def parse_reg(tok):return int(tok.strip()[1:])
def evaluate(ops,X,Y,mem):
    R=[[0]*32 for _ in range(256)];prov=[[Counter() for _ in range(32)] for _ in range(256)]
    loaded=0;stores=[];stages=[]
    for _,op,lo,hi in ops:
        tok=op.split(None,1);name=tok[0];args=[x.strip() for x in tok[1].split(',')] if len(tok)>1 else []
        if name=='EXIT':break
        if name=='S2R':
            assert args[1]=='SR_TID.X';R[parse_reg(args[0])]=list(range(32))
        elif name=='MOV':
            if args[1].startswith('c['):continue
            R[parse_reg(args[0])]=[int(args[1],16)]*32
        elif name=='IMAD.WIDE.U32':
            dst,a,b=map(parse_reg,args[:3]);off=int(re.search(r'c\[0x0\]\[(0x[0-9a-f]+)\]',args[3]).group(1),16)
            base={0x160:X,0x168:Y}[off]
            R[dst]=[base+u*v for u,v in zip(R[a],R[b])]
        elif name=='LDG.E.SYS':
            dst=parse_reg(args[0]);addr=parse_reg(args[1].strip('[]'));ad=list(R[addr])
            R[dst]=[mem(a) for a in ad]
            prov[dst]=[Counter({(a-X)//4:1}) if a>=X and (a-X)%4==0 else Counter({-1:1}) for a in ad]
            loaded+=32
        elif name=='SHFL.BFLY':
            assert args[0]=='PT' and int(args[4],16)==31
            dst,src=map(parse_reg,args[1:3]);delta=int(args[3],16)
            R[dst]=[R[src][l^delta] for l in range(32)]
            prov[dst]=[prov[src][l^delta].copy() for l in range(32)]
        elif name=='FADD':
            dst,a,b=map(parse_reg,args);old=[u+v for u,v in zip(R[a],R[b])]
            P=[u+v for u,v in zip(prov[a],prov[b])]
            R[dst]=old;prov[dst]=P;stages.append((dst,P))
        elif name=='STG.E.SYS':
            addr=parse_reg(args[0].strip('[]'));src=parse_reg(args[1])
            stores=list(zip(R[addr],R[src],prov[src]))
        else:raise AssertionError(op)
    return stores,stages,loaded
r=Random(90277);rows=prefix_memberships=outputs=addresses=0
for i in range(512):
    vals=[F(r.randint(-1000,1000),r.randint(1,100)) for _ in range(32)]
    X=4*r.randint(1,10000);Y=X+128+4*r.randint(0,1000)
    def mem(a):return vals[(a-X)//4] if X<=a<X+128 and (a-X)%4==0 else F(a+1,7)
    got,stages,loaded=evaluate(ops,X,Y,mem);assert loaded==32 and len(stages)==5
    assert [j for j,p in stages]==[0,6,7,8,9]
    for (_,P),d in zip(stages,[16,8,4,2,1]):
        for l,c in enumerate(P):
            assert c==Counter({j:1 for j in range(32) if j%d==l%d})
            prefix_memberships+=32
    for l,(a,v,c) in enumerate(got):
        assert a==Y+4*l and v==sum(vals) and c==Counter({j:1 for j in range(32)})
        outputs+=1;addresses+=1
    rows+=1
# Exact source mutations mirror two peer native text hashes.
def modify(slot,new):
    a=list(ops);j,op,lo,hi=a[slot];a[slot]=(j,new,lo,hi);return a
vals=[F(i+1) for i in range(32)];X,Y=4,132
def mem(a):return vals[(a-X)//4] if X<=a<X+128 and (a-X)%4==0 else F(a+1,7)
want=evaluate(ops,X,Y,mem)[0]
assert evaluate(modify(15,'FADD R9, R7, R9'),X,Y,mem)[0]!=want
assert evaluate(ops[:9]+ops[10:],X,Y,mem)[0]!=want
assert evaluate(modify(16,'STG.E.SYS [R4], R8'),X,Y,mem)[0]!=want
assert evaluate(modify(2,'MOV R11, 0x8'),X,Y,mem)[0]!=want
# Reconstruct peer semantic mutants independently from the exact word text.
bad=list(words);lo,hi=bad[15];bad[15]=((lo&~(255<<24))|(7<<24),hi)
assert hashlib.sha256(pack(bad)).hexdigest()=='9ac0f8b8c86a2865cd2ea41753e6d9e20f139db7bf4830ba10485fc9a8e2db0a'
assert hashlib.sha256(pack(words[:9]+words[10:])).hexdigest()=='555be4da38e8026f24989c5d0a48963d8857332b6f2837d212db9572b8cec5f1'
# Strict host guard reference independent of allocation validity.
M=2**64-1
def guard(x,y,b,t,m):return b==1 and t==32 and m==0xffffffff and 0<x<=M-128 and 0<y<=M-128 and x%4==y%4==0 and (x+128<=y or y+128<=x)
valid=0;invalid=0
for x,y,b,t,m in [(4,132,1,32,0xffffffff),(4,136,1,32,0xffffffff),(M-131,4,1,32,0xffffffff),(0,132,1,32,0xffffffff),(4,128,1,32,0xffffffff),(1,132,1,32,0xffffffff),(4,132,1,31,0xffffffff),(4,132,1,32,0x7fffffff),(4,132,2,32,0xffffffff),(M-3,4,1,32,0xffffffff)]:
    if guard(x,y,b,t,m):
        assert all((x+4*i)%4==0 and x+4*i+4<=x+128<=M and y+4*i+4<=y+128<=M for i in range(32))
        assert all(x+4*i+4<=y+4*j or y+4*j+4<=x+4*i for i in range(32) for j in range(32));valid+=1
    else:invalid+=1
print(json.dumps(dict(exact_vendor_words=24,exact_text_sha256=hashlib.sha256(pack(words)).hexdigest(),rational_fixtures=rows,final_output_values=outputs,address_checks=addresses,stage_leaf_membership_checks=prefix_memberships,exact_peer_mutant_text_hashes=2,wrong_semantics_controls=4,guard_valid=valid,guard_invalid=invalid,native_gpu_execution=False),sort_keys=True))
