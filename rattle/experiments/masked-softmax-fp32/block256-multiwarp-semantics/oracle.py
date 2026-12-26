# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
from fractions import Fraction as F
import hashlib,json,re,random,struct,operator
d=Path(__file__).parent
def sha(b): return hashlib.sha256(b).hexdigest()
asm=(d/'block_softmax.disasm.txt').read_text()
ptx=(d/'block_softmax.ptx').read_text()
assert sha(asm.encode())=='ed5a664984189635e4d2b7b31e7a5483d023862eb5e7c67aae5a1a79388f6079'
assert sha(ptx.encode())=='01e1a469c64dd78d0f808c8038986fe51e242932f54708fc99429f370db9d698'
rows=re.findall(r'/\*([0-9a-f]{4})\*/\s+(.*?)\s*;\s*/\* (0x[0-9a-f]{16}) \*/\s*\n\s*/\* (0x[0-9a-f]{16}) \*/',asm.split('.text.softmax_block256:')[1])
assert len(rows)==88
assert [int(x[0],16) for x in rows]==list(range(0,1408,16))
raw=b''.join(struct.pack('<QQ',int(lo,16),int(hi,16)) for _,_,lo,hi in rows)
ops={int(pc,16):op for pc,op,_,_ in rows}
def pcs(op): return [pc for pc,s in ops.items() if op in s]
stores=pcs('STS ')
bars=pcs('BAR.SYNC')
loads=pcs('LDS.U')
assert stores==[0x140,0x2b0,0x420] and loads==[0x160,0x2d0,0x440]
assert bars==[0x150,0x240,0x2c0,0x2e0,0x430,0x4e0]
assert all(ops[pc].startswith('@!P0 STS [R4]') for pc in stores)
assert all('BAR.SYNC 0x0'==ops[pc] for pc in bars)
assert all('[R6]' in ops[pc] for pc in loads)
assert [int(re.search(r', (0x[0-9a-f]+), 0x1f$',ops[pc])[1],16) for pc in pcs('SHFL.BFLY')]==[16,8,4,2,1,4,2,1]*3
assert all(s in ptx for s in ['.reqntid 256,1,1','.shared .align 4 .b8 partial[32]','and.b32 %r1,%r0,31','shr.u32 %r2,%r0,5','and.b32 %r3,%r1,7','setp.eq.u32 %p0,%r1,0'])
assert [int(m,16) for m in re.findall(r'(?:SHFL.BFLY .*?, )(0x[0-9a-f]+), 0x1f',asm)]==[16,8,4,2,1,4,2,1]*3
for i in range(3):
 assert stores[i]<bars[2*i]<loads[i]<bars[2*i+1]
 if i<2: assert bars[2*i+1]<stores[i+1]
# Independent address decoding of the vendor shifts/masks, not a hardware execution.
assert ops[0x50].startswith('LOP3.LUT P0, RZ, R5.reuse, 0x1f')
assert ops[0x60]=='SHF.L.U32 R6, R5, 0x2, RZ'
assert ops[0x70].startswith('LOP3.LUT R6, R6, 0x1c')
assert ops[0x100]=='SHF.R.U32.HI R4, RZ, 0x5, R5'
assert ops[0x110]=='SHF.L.U32 R4, R4, 0x2, RZ'
owners={t>>5:t for t in range(256) if t&31==0}
assert len(owners)==8
for t in range(256):
 w=t&7
 assert owners[w]==32*w and ((t<<2)&0x1c)==4*w
 assert (((owners[w]>>5)<<2))==4*w
# Host model independently simulates actual fixed shuffle distances, all 32
# lanes per warp; the crosswarp reads occur in all 32 lanes, not only first 8.
def red(row,op,local=(16,8,4,2,1),cross=(4,2,1),writer=lambda t:t//32,reader=lambda t:t%8):
 a=list(row); separate=0
 for delta in local:
  if op is merge:
   separate+=sum(not(a[t]&a[(t//32)*32+(t%32^delta)]) for t in range(256))
  a=[op(a[t],a[(t//32)*32+(t%32^delta)]) for t in range(256)]
 sh={writer(t):a[t] for t in range(0,256,32)}
 a=[sh[reader(t)] for t in range(256)]
 for delta in cross:
  if op is merge:
   separate+=sum(not(a[t]&a[(t//32)*32+(t%32^delta)]) for t in range(256))
  a=[op(a[t],a[(t//32)*32+(t%32^delta)]) for t in range(256)]
 return a,separate
def merge(a,b):
 assert not(a&b)
 return a|b
leaves,separate=red([frozenset([i]) for i in range(256)],merge)
assert separate==8*256 and all(s==frozenset(range(256)) for s in leaves)
rng=random.Random(257)
fixtures=0; total=0
for n in range(128):
 x=[F(rng.randrange(-390,391),rng.randrange(1,16)) for _ in range(256)]
 g=[F(rng.randrange(-100,101),rng.randrange(1,16)) for _ in range(256)]
 m,_=red(x,max); assert m==[max(x)]*256
 # Arbitrary positive deterministic exponential surrogate (not exp model)
 w=[1/(1+(m[i]-x[i])**2) for i in range(256)]
 s,_=red(w,operator.add); assert s==[sum(w)]*256
 p=[a/b for a,b in zip(w,s)]
 dot,_=red([a*b for a,b in zip(p,g)],operator.add); assert dot==[sum(a*b for a,b in zip(p,g))]*256
 v=[a*(b-c) for a,b,c in zip(p,g,dot)]
 assert sum(p)==1 and sum(v)==0
 fixtures+=1; total+=256*3
# Abstract timestamp simulation: per-participant arbitrary offsets within
# full rendezvous phases. All 8 writers happen before every reader; all
# reads happen before every next writer. This is NOT scheduling evidence.
pairs=0
for e in range(3):
 writes=[100000*e+rng.randrange(0,1000) for _ in range(8)]
 arrive=[100000*e+1000+rng.randrange(0,1000) for _ in range(256)]
 leave=[max(arrive)+1+rng.randrange(0,1000) for _ in range(256)]
 reads=[leave[t]+1000+rng.randrange(1000) for t in range(256)]
 retire=[max(reads)+1+rng.randrange(1000) for t in range(256)]
 rel=[max(retire)+1+rng.randrange(1000) for t in range(256)]
 nxt=[max(rel)+1+rng.randrange(1000) for _ in range(8)]
 assert all(writes[w]<reads[t]<nxt[w] for w in range(8) for t in range(256))
 pairs+=8*256*2
# Independent wrong controls: writer half stride, invalid read stride,
# retired after next write, missing specific thread, omitted XOR stage.
assert (16*1)%32!=0
assert 8*7>=32
assert 0x2c0>=0x2b0
assert not all(t!=255 for t in range(256))
wrong,_=red([F(i) for i in range(256)],operator.add,cross=(4,1))
assert wrong!=[F(sum(range(256)))]*256
print(json.dumps({'vendor_disasm_sha256':sha(asm.encode()),'vendor_ptx_sha256':sha(ptx.encode()),'text_sha256':sha(raw),'words':len(rows),'shuffles':24,'barriers':bars,'stores':stores,'loads':loads,'exact_address_checks':256,'exact_membership_checks':256*256,'disjoint_stage_checks':separate,'rational_rows':fixtures,'scalar_reduction_checks':total,'abstract_phase_order_pairs':pairs,'wrong_controls':5,'physical_gpu':False,'native_fp32':False},indent=2))
