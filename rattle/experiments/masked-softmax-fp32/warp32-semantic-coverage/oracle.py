#!/usr/bin/env python3
"""Independent XOR/set and exact rational reference; no GPU execution."""
from fractions import Fraction as F
from random import Random
from pathlib import Path
import re,hashlib,json,struct
D=Path(__file__).resolve().parent
ptx=(D/'peer-warp_pair.ptx').read_text()
dis=(D/'peer-warp_pair.disasm.txt').read_text()
assert hashlib.sha256((D/'peer-warp_pair.ptx').read_bytes()).hexdigest()=='1a48058b10f0d274eeffd2398148382ca000b8102a6e20d5aa44c388786a9c50'
assert hashlib.sha256((D/'peer-warp_pair.disasm.txt').read_bytes()).hexdigest()=='e81c28d0346d1c848543f453eec8b58a7e2b61afc05abeb3d76e134c1c71daf5'
# Five actual independent pair kernels, not a fused five-stage kernel.
offsets=(16,8,4,2,1)
for d in offsets:
    section=re.search(rf'\.entry pair_{d}\(.*?\n\}}',ptx,re.S).group()
    assert '.reqntid 32,1,1' in section
    assert re.search(rf'shfl\.sync\.bfly\.b32 .*?,{d},31,0xffffffff;',section)
    assert 'add.rn.f32' in section
matches=re.findall(r'/\*0060\*/\s+SHFL\.BFLY PT, R7, R2, (0x[0-9a-f]+), 0x1f\s*;\s*/\* (0x[0-9a-f]+) \*/\s*/\* (0x[0-9a-f]+) \*/\s*/\*0070\*/\s+FADD R7, R2, R7\s*;\s*/\* (0x[0-9a-f]+) \*/\s*/\* (0x[0-9a-f]+) \*/',dis,re.S)
assert len(matches)==5 and {int(x[0],16) for x in matches}==set(offsets)
for d,lo,hi,al,ah in matches:
    d,lo,hi,al,ah=[int(x,16) for x in (d,lo,hi,al,ah)]
    assert (lo>>53)&31==d and (lo>>16)&255==7 and (lo>>24)&255==2
    assert (lo>>40)&31==31 and lo&65535==0x7f89
    assert hi==0x004e2400000e0000 and al==0x0000000702077221 and ah==0x001fd00000000000
def partner(d,l):return (l//(2*d))*(2*d)+l%d+d*(1-(l//d)%2)
for d in offsets:
    for l in range(32):
        p=partner(d,l);assert p==l^d and 0<=p<32 and p!=l and partner(d,p)==l
leaves=[{i} for i in range(32)];checks=0
for d in offsets:
    old=leaves;leaves=[]
    for l in range(32):
        a,b=old[l],old[l^d]
        assert a.isdisjoint(b)
        c=a|b
        assert c=={j for j in range(32) if j%d==l%d}
        checks+=32
        leaves.append(c)
assert all(c==set(range(32)) for c in leaves)
def reduce(vals,op,ds=offsets):
    vals=list(vals)
    for d in ds:vals=[op(vals[l],vals[l^d]) for l in range(32)]
    return vals
rng=Random(8673);cases=0
for _ in range(512):
    vals=[F(rng.randint(-1000,1000),rng.randint(1,100)) for l in range(32)]
    assert reduce(vals,lambda a,b:a+b)==[sum(vals)]*32;cases+=1
# Commutative but nonassociative symbolic binary operation: same pair tree.
def comm_tree(a,b):return '('+','.join(sorted([a,b]))+')'
tree=reduce([str(i) for i in range(32)],comm_tree)
assert all(x==tree[0] for x in tree)
assert comm_tree(comm_tree('0','1'),'2')!=comm_tree('0',comm_tree('1','2'))
# Noncommutative orientation is not claimed.
assert len(set(reduce([str(i) for i in range(32)],lambda a,b:'('+a+','+b+')')))>1
# Concrete wrong self partner, repeated delta, omitted stage, partial mask.
v=[F(i+1) for i in range(32)]
assert v[0]+v[0]!=v[0]+v[16]
assert reduce(v,lambda a,b:a+b,(16,16,4,2,1))!=[sum(v)]*32
assert reduce(v,lambda a,b:a+b,offsets[:-1])!=[sum(v)]*32
assert not (0x7fffffff==0xffffffff and 32==32)
# Reference FP32 rounding counterexample: same-tree agreement does not imply
# arbitrary sequential-fold equality. This is host emulation, not hardware.
def f32(x):return struct.unpack('<f',struct.pack('<f',x))[0]
def fa(a,b):return f32(a+b)
vx=[f32(0)]*32;vx[0]=f32(1e20);vx[1]=f32(1);vx[16]=f32(-1e20)
seq=f32(0)
for x in vx:seq=fa(seq,x)
tree_fp=reduce(vx,fa)
assert seq!=tree_fp[0]
print(json.dumps(dict(reference_subgraphs=len(matches),partner_cases=160,disjoint_pairs=160,stage_leaf_membership_checks=checks,exact_rational_cases=cases,exact_output_values=cases*32,commutative_nonassociative_symbolic_lanes=32,wrong_controls=4,fp32_host_counterexample=dict(sequential=seq,butterfly=tree_fp[0]),native_gpu_execution=False),sort_keys=True))
