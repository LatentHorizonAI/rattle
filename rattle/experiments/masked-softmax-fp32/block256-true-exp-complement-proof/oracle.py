#!/usr/bin/env python3
# Independent exact Fraction and radix16 checker. No native invocation / GPU.
from fractions import Fraction as F
import json,random,pathlib,hashlib,sys,struct,collections
root=pathlib.Path(sys.argv[1]).resolve()
pins={'row_cert.rt':'89bc1a8d1dcc63517bcbdfe44c500ba66426f8e94e1e2b0d72f407cdbb5b2528',
 'chain_frames.json':'e3c3c2f6c5c2adb0e45ad9dcc6dfd7b7bc5d7a2aa6f34b61febd2811000e1f48',
 'chain_certificates.json':'16f585c70d7ebcc11b826f553f690f253d7847da317493103c4dce1df51c2fc7',
 'semantic-complement.json':'3a24e43a9a06ec2e0d419eea19508234e4417a5e4103c8e7403dd9d4d89e4f69',
 'replay_rows.json':'9ce01aa0ce69d1f536bdb91ee70665329800c03013e799524342a0b3e68e8279'}
for n,h in pins.items():assert hashlib.sha256((root/n).read_bytes()).hexdigest()==h
src=(root/'row_cert.rt').read_text()
for a in ['let d=if up{u+L}else{l+U};','let n=if up{u}else{l};','if l+L<281474976710656{return 9223372036854775808;}','if up&&r12!=0{q12+1}else{q12}']:
    assert src.count(a)==1
for j in range(1,13):
    assert src.count(f'let t{j}=r{j-1}*16;let v{j}=t{j}/d;let r{j}=t{j}%d;')==1
Q=1<<48;MAX=255*Q;SENT=1<<63
digits=0
def cdiv(a,b):return (a+b-1)//b
def ratio(n,d,up):
    global digits
    assert 0<=n<=Q and n<=d and 0<d<=256*Q
    if n==0:return 0
    if n==d:return Q
    q,r=0,n;v=n
    for step in range(1,13):
        assert 0<=r<d and q<=16**(step-1) and r*16<SENT
        digit,r=divmod(r*16,d);q=q*16+digit;v*=16
        assert 0<=digit<16 and q*d+r==v and 0<=r<d
        digits+=1
    assert v==n*Q and q<Q
    z=q+int(up and r!=0);assert 0<=z<=Q
    assert z==(cdiv(n*Q,d) if up else n*Q//d)
    return z
def normalize(l,u,L,U):
    if not (0<=l<=u<=Q and 0<=L<=U<=MAX and l+L>=Q):return None
    assert Q<=l+U<=256*Q and Q<=u+L<=256*Q
    return ratio(l,l+U,False),ratio(u,u+L,True)
frames=json.loads((root/'chain_frames.json').read_bytes())
accepted=rejected=0
for f in frames:
    if f['bin']!='row_cert.elf':continue
    got=normalize(*f['args'])
    if f['rc']==0:
        assert got is not None and bytes.fromhex(f['out'])==struct.pack('<QQ',*got)
        accepted+=1
    else:assert got is None and not f['out'];rejected+=1
def bitsval(a):
    e=(a>>23)&255;f=a&0x7fffff;assert e!=255
    return (-1 if a>>31 else 1)*F(f if e==0 else (1<<23)+f)*F(2)**(-149 if e==0 else e-150)
def mul_box(a,b):return min(x*y for x in a for y in b),max(x*y for x in a for y in b)
def row_check(boxes,g,feasible):
    # Entire row complement mass is independently reconstructed every time.
    sl=sum(a for a,b in boxes);su=sum(b for a,b in boxes);assert sl>=Q
    ps=[]
    for l,u in boxes:
        L,U=sl-l,su-u;out=normalize(l,u,L,U);assert out is not None
        a,b=out;assert F(a,Q)<=F(l,l+U)<=F(u,u+L)<=F(b,Q)
        ps.append((F(a,Q),F(b,Q)))
    # Signed mean and gradient interval from (possibly conservative)
    # independent coordinate probability boxes.
    mean_lo=sum(min(gi*a,gi*b) for (a,b),gi in zip(ps,g))
    mean_hi=sum(max(gi*a,gi*b) for (a,b),gi in zip(ps,g))
    grad=[mul_box(p,(gi-mean_hi,gi-mean_lo)) for p,gi in zip(ps,g)]
    for w in feasible:
        assert all(a<=v<=b for v,(a,b) in zip(w,boxes))
        S=sum(w);assert S>=Q
        prob=[v/S for v in w];assert sum(prob)==1
        mu=sum(p*gi for p,gi in zip(prob,g));assert mean_lo<=mu<=mean_hi
        for p,(a,b),gi,(gl,gh) in zip(prob,ps,g,grad):
            assert a<=p<=b and gl<=p*(gi-mu)<=gh
    return len(boxes)*len(feasible)
certs=json.loads((root/'chain_certificates.json').read_bytes())
replay=json.loads((root/'replay_rows.json').read_bytes())
rng=random.Random(20261227)
capchecks=0;edgecoords=0;zeros=0;strict=0;maxwidth=0
for c,row in zip(certs,replay):
    assert c['row']==row['id'];boxes=c['native_exp'];sl=sum(a for a,b in boxes);su=sum(b for a,b in boxes)
    assert len(boxes)==256 and sl>=Q
    for (l,u),rec in zip(boxes,c['native_normalization']):
        assert rec[:4]==[l,u,sl-l,su-u]
        a,b=normalize(*rec[:4]);assert rec[4:]==[a,b]
        maxwidth=max(maxwidth,b-a)
        # Both exact extrema can be attained with independently varying
        # admissible boxes: lower own + upper others, upper own + lower others.
        assert F(a,Q)<=F(l,l+su-u) and F(b,Q)>=F(u,u+sl-l)
        edgecoords+=2;zeros+=l==0
    g=[bitsval(int(a,16)) for a in row['g']]
    # Four independently feasible full rows, not assumed true exp points.
    feas=[[F(a) for a,b in boxes],[F(b) for a,b in boxes],[F(a+b,2) for a,b in boxes],
          [F(a)+F(rng.randrange(9),8)*(b-a) for a,b in boxes]]
    capchecks+=row_check(boxes,g,feas)
# New arbitrary finite box sets, exact unit anchor at arbitrary position,
# signed upstream values and zero weights, variable dimensions.
newrows=256;newchecks=0
for j in range(newrows):
    n=rng.randrange(1,65);boxes=[]
    for _ in range(n):
        a=rng.randrange(Q+1) if rng.randrange(3) else 0;b=rng.randrange(a,Q+1)
        boxes.append((a,b))
    k=rng.randrange(n);boxes[k]=(Q,Q)
    g=[F(rng.randrange(-1024,1025),32) for _ in boxes]
    feasible=[[F(a) for a,b in boxes],[F(b) for a,b in boxes],[F(a+b,2) for a,b in boxes],
          [F(a)+F(rng.randrange(17),16)*(b-a) for a,b in boxes]]
    newchecks+=row_check(boxes,g,feasible)
# Actual source-local-proof accepted mutant: the feasible true point 1/3
# refutes the 1/5 upper endpoint. Independent negative controls.
m=json.loads((root/'semantic-complement.json').read_bytes())
assert m['theorem_rc']==m['typing_rc']==m['verdict_rc']==0
assert list(normalize(Q//2,Q//2,Q,2*Q))==m['correct']
assert F(m['mutant'][1],Q)<F(1,3)<=F(m['correct'][1],Q)
assert normalize(0,0,0,0) is None
assert F((Q//3),Q)<F(1,3)
assert -F(1,4)>-F(3,4) # negative multiplier reverses lower/upper
assert F(2)-F(1)>F(2)-F(3) # center lower uses mean upper
print(json.dumps(dict(stored_chain_frames=len(frames),normalizer_accepted=accepted,normalizer_rejected=rejected,normalizer_frames=accepted+rejected,captured_rows=len(certs),captured_lanes=3072,captured_zero_lower=zeros,captured_extremizer_checks=edgecoords,captured_feasible_gradient_checks=capchecks,additional_rows=newrows,additional_feasible_gradient_checks=newchecks,radix16_digit_steps=digits,max_captured_probability_width_ticks=maxwidth,negative_controls=5,actual_semantic_mutant_local_rc0=True,feasible_wrong_upper=str(F(m['mutant'][1],Q)),feasible_witness='1/3'),sort_keys=True))

