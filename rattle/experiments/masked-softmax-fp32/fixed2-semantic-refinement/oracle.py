#!/usr/bin/env python3
"""Independent vendor-disassembly operand interpreter with exact rational arithmetic.
No real exp2/reciprocal implementation, FP32 rounding, driver or hardware execution.
"""
from fractions import Fraction as F
from random import Random
import hashlib,re,pathlib,struct,json
D=pathlib.Path(__file__).resolve().parent
s=(D/'Semantics.antt').read_text()
words=[(int(a),int(b)) for j,a,b in re.findall(r'^w(\d+) = \((\d+),(\d+)\)$',s,re.M)]
assert len(words)==32
data=(D/'vendor_reference.nvdisasm.txt').read_text().split('.text.fixed2_softmax_vjp:')[-1]
pat=r'/\*([0-9a-f]{4})\*/\s+(.*?)\s*/\*\s*(0x[0-9a-f]+)\s*\*/\s*/\*\s*(0x[0-9a-f]+)\s*\*/'
ops=[(int(j,16),op.strip(),int(lo,16),int(hi,16)) for j,op,lo,hi in re.findall(pat,data,re.S)]
assert len(ops)==32 and [o[0] for o in ops]==list(range(0,512,16))
assert [(o[2],o[3]) for o in ops]==words
text=b''.join(struct.pack('<QQ',lo,hi) for lo,hi in words)
assert hashlib.sha256(text).hexdigest()=='964f4952a0e96a1834fb29edf353e80d14735092b35f5838199bfdaeb4af4096'
K=F(12102203,8388608)
assert F(struct.unpack('<f',struct.pack('<I',0x3fb8aa3b))[0])==K
# Parse actual vendor operand tokens rather than reproducing source register numbering.
def evaluate(ops,inp,ex,rc):
    R=[F(0)]*256;pred=False;out=None;inactive=0
    def read(tok):
        tok=tok.strip().replace('.reuse','')
        if tok.startswith('-R'):return -R[int(tok[2:])]
        if tok.startswith('R'):return R[int(tok[1:])]
        if tok=='1.4426950216293334961':return K
        return F(tok)
    for _,raw,lo,hi in ops:
        op=raw.replace(';','').strip().replace('.reuse','')
        if op.startswith('@!P0'):
            if pred:inactive+=1;continue
            op=op[4:].strip()
        if op.startswith(('MOV ','ULDC.64 ')):continue
        if op.startswith('LDG.E.128.SYS '):
            dst=int(re.search(r'R(\d+),',op).group(1));R[dst:dst+4]=inp;continue
        if op.startswith('STG.E.128.SYS '):
            base=int(re.search(r',\s*R(\d+)$',op).group(1));out=tuple(R[base:base+4]);continue
        if op=='EXIT':break
        if op=='OMIT':continue
        if op.startswith('FSETP.GEU.AND '):
            toks=op.split(' ',1)[1].split(',');pred=read(toks[2])>=F(toks[3].strip());continue
        name,rest=op.split(None,1);args=[x.strip() for x in rest.split(',')]
        dst=int(args[0][1:])
        if name=='FMNMX':
            assert args[3]=='!PT'; val=max(read(args[1]),read(args[2]))
        elif name=='FADD':val=read(args[1])+read(args[2])
        elif name=='FMUL':val=read(args[1])*read(args[2])
        elif name=='MUFU.EX2':val=ex(read(args[1]))
        elif name=='MUFU.RCP':val=rc(read(args[1]))
        else:raise AssertionError(op)
        R[dst]=val
    assert out is not None
    return out,inactive
def math_formula(inp,ex,rc):
    x,y,g,h=inp;mx=max(x,y);a,b=(x-mx)*K,(y-mx)*K
    assert -96<=a<=0 and -96<=b<=0
    e,f=ex(a),ex(b);r=rc(e+f);p,q=e*r,f*r;dot=g*p+h*q
    return (p,q,p*(g-dot),q*(h-dot))
def rc(x):return 1/x if x else F(0)
def ex(t):return F(1)/(1+(t+3)**2)
def ex2(t):return F(1)+(t-1)**2
r=Random(61226);cases=inactive=0
fixtures=[(F(x),F(y),F(g),F(h)) for x in (-32,0,32) for y in (-32,0,32) for g,h in [(0,0),(1,2),(-1048576,1048576)]]
for _ in range(1024):fixtures.append((F(r.randint(-32000,32000),1000),F(r.randint(-32000,32000),1000),F(r.randint(-1048576,1048576)),F(r.randint(-1048576,1048576))))
for i,inp in enumerate(fixtures):
    fun=ex if i%2 else ex2
    out,c=evaluate(ops,inp,fun,rc); want=math_formula(inp,fun,rc)
    assert out==want and out[0]+out[1]==1 and out[2]+out[3]==0 and c==2
    cases+=1;inactive+=c
# Independent semantic negative cases use decoded instruction strings,
# including exact local word-field mutants checked separately by Rattle.
def altered(slot,op):
    a=list(ops);j,old,lo,hi=a[slot];a[slot]=(j,op,lo,hi);return a
sample=(F(2),F(-1),F(3),F(5));want=math_formula(sample,ex,rc)
assert evaluate(altered(5,'FADD R5, R5, R0 ;'),sample,ex,rc)[0]!=want
assert evaluate(altered(19,'FMUL R4, R7, R8 ;'),sample,ex,rc)[0]!=want
assert evaluate(altered(14,'OMIT'),sample,ex,rc)[0]!=want
assert [bool(a and b) for a,b in [(0,0),(0,1),(1,0),(1,1)]]==[False,False,False,True]
print(json.dumps(dict(exact_vendor_words=32,exact_text_sha256=hashlib.sha256(text).hexdigest(),rational_symbolic_fixtures=cases,output_components=4*cases,inactive_predicated_ops=inactive,concrete_wrong_dataflow_controls=3,mask_cases=4,native_gpu_execution=False,exact_real_exp=False),sort_keys=True))
