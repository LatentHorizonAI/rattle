#!/usr/bin/env python3
"""Read-only exact native div128 source/record audit against Python integers."""
import hashlib,json,re,sys,pathlib,math
P=pathlib.Path(sys.argv[1]);pins={'div128.rt':'e47c37bb60b8e30d79149190bc096495363ba15716d25e583dd186bbb30f1ece','frames.json':'11145bacc3ccb73597ca3476f76c1c26da575592b5b98ac0562c10e06fcf37cc','Invariants.antt':'c4cdc1336e26ec3a88d53c18898b0c097493782c39a97a4d17d03b9e86db99c0'}
for n,h in pins.items(): assert hashlib.sha256((P/n).read_bytes()).hexdigest()==h
s=(P/'div128.rt').read_text();inv=(P/'Invariants.antt').read_text()
for k in range(8):
    for expr in [
       f'let t{k}=r{k}*2+c{k};let z{k}=t{k}%65536;let c{k+1}=t{k}/65536;',
       f'let u{k}=subborrow(z{k},d{k},b{k});let w{k}=u{k}%65536;let b{k+1}=1-u{k}/65536;',
       f'let t{k}=n{k}*2+c{k};let c{k+1}=t{k}/65536;n{k}=t{k}%65536;',
       f'let u{k}=q{k}*2+b{k};let b{k+1}=u{k}/65536;q{k}=u{k}%65536;',
       f'xa{k}=yb{k};yb{k}=r{k};']:
        assert expr in s,expr
for k in range(15):
    terms=[(i,k-i) for i in reversed(range(8)) if 0<=k-i<8]
    fn=re.search(r'pub fn column'+str(k)+r'\([^\n]+\).*?\n\{([^\n]+)\}',s,re.S)
    assert fn and [tuple(map(int,t)) for t in re.findall(r'rawterm\(a(\d+),b(\d+)\)',fn.group(1))]==terms
    args=','.join([f'c{k}']+[f'q{i}' for i,j in terms]+[f'd{j}' for i,j in terms])
    assert f'let t{k}=column{k}({args})'+(f'+r{k}' if k<8 else '')+f';let z{k}=t{k}%65536;let c{k+1}=t{k}/65536;' in s
    assert f'if z{k}!='+(f'n{k}' if k<8 else '0')+'{return false;}' in s
assert 'if c8==0&&compare_mag(z0,z1,z2,z3,z4,z5,z6,z7,d0,d1,d2,d3,d4,d5,d6,d7)==0{return Step{ok:1,bit:0' in s
assert 'if b8!=c8||compare_mag(w0,w1,w2,w3,w4,w5,w6,w7,d0,d1,d2,d3,d4,d5,d6,d7)!=0{return reject_step();}' in s
assert 'while i<128 {' in s and 'let mut fuel=256u64' in s and 'while fuel>0 {' in s
assert 'if b8!=0{return reject_div();}i+=1;' in s
assert '||!verify_product(q0,q1,q2,q3,q4,q5,q6,q7,d0,d1,d2,d3,d4,d5,d6,d7,r0,r1,r2,r3,r4,r5,r6,r7,a0,a1,a2,a3,a4,a5,a6,a7){return reject_div();}' in s
assert 'loop-i-measure = λ now. 128 - now.i' in inv and 'loop-fuel-measure = λ now. now.yb0' in inv
terminal='Gcd{ok:1,'+','.join(f'r{i}:xa{i}' for i in range(8))+'}'
assert s.count(terminal)==2
M=1<<128;B=1<<16
def mag(ds):return sum(int.from_bytes(ds[i:i+2],'big')*B**(i//2) for i in range(0,16,2))
def putmag(x):return b'\x00'+b''.join(((x//B**i)%B).to_bytes(2,'big') for i in range(8))
def scan(a,d):
    shifted=a;q=r=p=0
    for i in range(128):
        bit=shifted>>127;shifted=(shifted<<1)%M
        t=2*r+bit;hi,lo=divmod(t,M)
        if hi==0 and lo<d:k=0;r=lo
        else:
            k=1;borrow=int(lo<d);r=(lo-d)%M
            assert borrow==hi and r<d and t==d+r
        q=2*q+k;p=2*p+bit
        assert q<M and r<d and p==q*d+r
    assert p==a and shifted==0 and (q,r)==divmod(a,d)
    return q,r
def decode(raw):
    if len(raw)!=35 or raw[0] not in (1,2) or raw[1] or raw[18]:return 'malformed',None,0
    op=raw[0];a,b=mag(raw[2:18]),mag(raw[19:35])
    if op==1:
        if not b:return 'zero_divisor',None,0
        q,r=scan(a,b);return 'divmod',b'\x01'+putmag(q)+putmag(r),128
    aa,bb=a,b;steps=0
    while bb:
        rr=aa%bb
        assert rr<bb
        if rr:assert 2*(bb%rr)<bb
        aa,bb=bb,rr;steps+=1
    assert steps<=256 and aa==math.gcd(a,b)
    return 'gcd',b'\x01'+putmag(aa),steps
rows=json.loads((P/'frames.json').read_bytes());count={k:0 for k in ['malformed','zero_divisor','divmod','gcd']};maxg=bits=euclid=0
for label,h,expected,actual in rows:
    state,result,steps=decode(bytes.fromhex(h));count[state]+=1
    out='00' if result is None else result.hex()
    assert out==expected==actual,(label,h,out,expected,actual)
    if state=='gcd':maxg=max(maxg,steps);euclid+=steps
    if state=='divmod':bits+=steps
mu=json.loads((P/'semantic-gcd-value.json').read_text());state,res,steps=decode(bytes.fromhex(mu['frame_hex']))
assert state=='gcd' and res.hex()==mu['correct'] and mu['correct']!=mu['mutant']
assert math.gcd(48,18)==6 and mag(bytes.fromhex(mu['mutant'])[2:18])==1
print(json.dumps(dict(frames=len(rows),classification=count,actual_division_bit_replays=bits,euclidean_steps=euclid,max_euclid_steps=maxg,source_shift_and_borrow_sites=32,source_verify_product_columns=15,source_gcd_update_sites=8,semantic_mutants_rejected=1),sort_keys=True))

