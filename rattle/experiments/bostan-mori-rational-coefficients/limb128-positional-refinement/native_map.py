#!/usr/bin/env python3
"""Independently bind exact native columns/guard text and saved frames.
No native binary is executed here."""
import hashlib,json,re,sys,pathlib
P=pathlib.Path(sys.argv[1])
pins={'limb128.rt':'50b1c3dce9f38761731f6d9e43fee33339f1d782dbcd92fa80a2561f5499165a','frames.json':'ba44a3cf99890eafd85d5175ac586266fe325231c83368f1743992b25573e983'}
for n,h in pins.items():assert hashlib.sha256((P/n).read_bytes()).hexdigest()==h
s=(P/'limb128.rt').read_text()
for k in range(15):
    m=re.search(r'pub fn column'+str(k)+r'\([^\n]+\).*?\n\{([^\n]+)\}',s,re.S)
    assert m
    terms=[tuple(map(int,t)) for t in re.findall(r'rawterm\(a(\d+),b(\d+)\)',m.group(1))]
    exp=[(i,k-i) for i in reversed(range(8)) if 0<=k-i<8]
    assert terms==exp
    args=','.join([f'c{k}']+[f'a{i}' for i,j in exp]+[f'b{j}' for i,j in exp])
    assert f'let t{k}=column{k}({args});let z{k}=t{k}%65536;let c{k+1}=t{k}/65536;' in s
for k in range(8):
    assert f'let t{k}=addcarry(a{k},b{k},c{k});let z{k}=t{k}%65536;let c{k+1}=t{k}/65536;' in s
    assert f'let t{k}=subborrow(a{k},b{k},c{k});let z{k}=t{k}%65536;let c{k+1}=1-t{k}/65536;' in s
assert s.count('if c8!=0{return invalid();}emit(sign,z0,z1,z2,z3,z4,z5,z6,z7)')==2
assert 'if z8!=0||z9!=0||z10!=0||z11!=0||z12!=0||z13!=0||z14!=0||c15!=0{return invalid();}' in s
assert 'let sg=if z0==0&&z1==0&&z2==0&&z3==0&&z4==0&&z5==0&&z6==0&&z7==0{0}else{sign}' in s
assert 'if sa==sb{return add_mag(sa' in s and 'if cmp>=1{sub_mag(sa' in s
B=65536;M=B**8
def limb(raw):return [int.from_bytes(raw[i:i+2],'big') for i in range(0,16,2)]
def val(ds):return sum(d*B**i for i,d in enumerate(ds))
def put(x):
    return b'\x01'+bytes([x<0])+b''.join(((abs(x)//B**i)%B).to_bytes(2,'big') for i in range(8))
def signed(s,a):return -a if s else a
def evaluate(raw):
    if len(raw)!=35 or raw[0] not in (1,2,3) or raw[1]>1 or raw[18]>1:return 'malformed',None,0
    a,b=limb(raw[2:18]),limb(raw[19:35]);A,C=val(a),val(b);sa,sb=raw[1],raw[18]
    if sa and not A or sb and not C:return 'malformed',None,0
    op=raw[0];x,y=signed(sa,A),signed(sb,C)
    v=(x+y if op==1 else x-y if op==2 else x*y)
    # Independent unsigned column/carry composition; mathematical signed
    # oracle above is separate from the native algorithm replay.
    if op==3:
        c=0;z=[]
        for k in range(15):
            t=c+sum(a[i]*b[k-i] for i in range(8) if 0<=k-i<8)
            c,r=divmod(t,B);z.append(r)
        low=val(z[:8]);high=val(z[8:])+c*B**7
        assert A*C==low+M*high and (high==0)==(abs(v)<M)
        assert c<B
        steps=15
    else:
        signb=sb^(op==2)
        c=0;z=[]
        if sa==signb:
            for u,w in zip(a,b):c,r=divmod(u+w+c,B);z.append(r)
            assert A+C==val(z)+M*c and (c==0)==(abs(v)<M)
        else:
            if A<C:a,b=b,a;A,C=C,A
            for u,w in zip(a,b):t=u+B-w-c;r=t%B;c=1-t//B;z.append(r)
            assert c==0 and A-C==val(z)==abs(v)
        steps=8
    return ('overflow',None,steps) if abs(v)>=M else ('accepted',v,steps)
cnt={'accepted':0,'overflow':0,'malformed':0};steps=0;opcnt={};zero=0
for label,h,expected,actual in json.loads((P/'frames.json').read_bytes()):
    raw=bytes.fromhex(h);state,v,n=evaluate(raw);cnt[state]+=1;steps+=n
    out='00' if v is None else put(v).hex()
    assert out==expected==actual,(label,h,out,expected,actual)
    if state!='malformed':opcnt[str(raw[0])]=opcnt.get(str(raw[0]),0)+1
    zero+=int(v==0)
# Source-local proof accepted omitted overflow mutant; separate exact
# semantic guard model rejects both observed wrapped outputs.
mu=json.loads((P/'semantic-overflow.json').read_text())
for case in mu['cases']:
    state,v,_=evaluate(bytes.fromhex(case['frame_hex']))
    assert state=='overflow' and v is None and case['correct']=='00' and case['mutant'].startswith('01')
print(json.dumps(dict(frames=sum(cnt.values()),classification=cnt,validated_limb_steps=steps,operations=opcnt,canonical_zero=zero,source_column_equations=15,source_product_terms=64,source_add_sub_steps=16,semantic_overflow_mutants_rejected=2),sort_keys=True))

