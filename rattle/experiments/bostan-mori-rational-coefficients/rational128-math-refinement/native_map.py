#!/usr/bin/env python3
"""Independent Fraction and exact bounded-algorithm replay of pinned native records."""
from fractions import Fraction as F
from math import gcd
import pathlib,hashlib,json,re,sys
P=pathlib.Path(sys.argv[1])
pins={'rational128.rt':'22953b0ba0dc1f0d8593d9d63a28f2608e377796959d6f0b1ca71f496a5479a6','frames.json':'47d2a96e8414553e5b3f41d666e98266f859e8f5a409afc1a8236d9ec286562a'}
for n,h in pins.items():assert hashlib.sha256((P/n).read_bytes()).hexdigest()==h
s=(P/'rational128.rt').read_text();B=65536;M=B**8-1
def args(p):return ','.join(p+str(i) for i in range(8))
def call(f,*groups):return f+'('+','.join(args(x) for x in groups)+')'
def match_in(section,needle):assert needle in section,needle
normal=s[s.index('fn normalize('):s.index('fn product(')]
product=s[s.index('fn product('):s.index('fn sum(')]
summ=s[s.index('fn sum('):s.index('fn rational(')]
dispatch=s[s.index('fn rational('):s.index('unsafe extern "C"')]
for f,x,y in [('gcd','a','b'),('exact_div','a','g'),('exact_div','b','g')]:match_in(normal,call(f,x,y))
match_in(normal,call('same_product','n','b','a','d'))
for f,x,y in [('gcd','a','d'),('gcd','c','b'),('exact_div','a','g'),('exact_div','d','g'),('exact_div','c','h'),('exact_div','b','h')]:match_in(product,call(f,x,y))
match_in(product,'signed_mul(sa,sb,'+args('x')+','+args('u')+')')
match_in(product,'signed_mul(0,0,'+args('v')+','+args('y')+')')
for f,x,y in [('gcd','b','d'),('exact_div','b','g'),('exact_div','d','g'),('gcd','n','g'),('exact_div','n','h'),('exact_div','d','h')]:match_in(summ,call(f,x,y))
for a,b,c in [('sa','a','y'),('sb','c','x')]:match_in(summ,'signed_mul('+a+',0,'+args(b)+','+args(c)+')')
match_in(summ,'signed_add(usg,vsg,'+args('u')+','+args('v')+')')
match_in(summ,'signed_mul(0,0,'+args('x')+','+args('dr')+')')
match_in(summ,'normalize(nsg,'+args('nr')+','+args('den')+')')
match_in(dispatch,'sum(lsg,1-rsg,')
match_in(dispatch,'product(lsg,rsg,'+','.join(args(x) for x in ['ln','ld','rd','rn'])+')')
for k in range(15):
    terms=[(i,k-i) for i in reversed(range(8)) if 0<=k-i<8]
    left=','.join([f'l{k}']+[f'a{i}' for i,j in terms]+[f'b{j}' for i,j in terms])
    right=','.join([f'r{k}']+[f'c{i}' for i,j in terms]+[f'd{j}' for i,j in terms])
    assert f'let lt{k}=column{k}({left});let rt{k}=column{k}({right});' in s
    assert f'if lt{k}%65536!=rt{k}%65536{{return false;}}' in s
assert 'l15==r15' in s
def mag(raw):return sum(int.from_bytes(raw[i:i+2],'big')*B**(i//2) for i in range(0,16,2))
def packmag(x):return b''.join(((x//B**i)%B).to_bytes(2,'big') for i in range(8))
def put(x):return b'\x01'+bytes([x<0])+packmag(abs(x.numerator))+b'\x00'+packmag(x.denominator)
def fit(x):return abs(x)<=M
def fracfit(x):return fit(x.numerator) and 1<=x.denominator<=M
def calc(a,b,op):
    if op==1:return a
    if op==5 and not b:return None
    an,ad,bn,bd=a.numerator,a.denominator,b.numerator,b.denominator
    if op in (2,3):
        if op==3:bn=-bn
        g=gcd(ad,bd);x,y=ad//g,bd//g
        u,v=an*y,bn*x
        if not fit(u) or not fit(v):return None
        z=u+v
        if not fit(z):return None
        if not z:return F(0)
        h=gcd(abs(z),g)
        n,den=z//h,x*(bd//h)
        if not fit(den):return None
        return F(n,den)
    if op==5:bn,bd=(bd if bn>0 else -bd),abs(bn)
    if not an or not bn:return F(0)
    g,h=gcd(abs(an),bd),gcd(abs(bn),ad)
    n,den=(an//g)*(bn//h),(ad//h)*(bd//g)
    if not fit(n) or not fit(den):return None
    return F(n,den)
def interpret(raw):
    if len(raw)!=69 or not 1<=raw[0]<=5 or raw[1]>1 or raw[35]>1 or raw[18] or raw[52]:return 'malformed',None
    op=raw[0];an,ad,bn,bd=mag(raw[2:18]),mag(raw[19:35]),mag(raw[36:52]),mag(raw[53:69])
    if (raw[1] and not an) or (raw[35] and not bn):return 'malformed',None
    if not ad or (op!=1 and not bd):return 'zero_denominator',None
    a=F(-an if raw[1] else an,ad);b=F(-bn if raw[35] else bn,bd) if bd else F(0)
    if op==5 and not b:return 'zero_divisor',None
    expect=a if op==1 else a+b if op==2 else a-b if op==3 else a*b if op==4 else a/b
    out=calc(a,b,op)
    if out is not None:
        assert out==expect and fracfit(out) and gcd(abs(out.numerator),out.denominator)==1
        return 'accepted',out
    return ('conservative_reject' if fracfit(expect) else 'nonrepresentable'),None
from collections import Counter
cnt=Counter();opcnt=Counter();zeros=0
for row in json.loads((P/'frames.json').read_bytes()):
    raw=bytes.fromhex(row['frame']);state,res=interpret(raw);cnt[state]+=1
    out='00' if res is None else put(res).hex()
    assert row['rc']==0 and out==row['expected']==row['observed'],(row,state,out)
    if res is not None:opcnt[str(raw[0])]+=1;zeros+=res==0
print(json.dumps(dict(frames=sum(cnt.values()),classification=cnt,accepted_by_opcode=opcnt,canonical_zero=zeros,source_normalize_sites=4,source_product_sites=8,source_sum_sites=10,source_full_cross_product_columns=30),sort_keys=True))

