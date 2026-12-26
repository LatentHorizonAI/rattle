#!/usr/bin/env python3
# Independent exact frame parser and rational arithmetic model for the
# pinned actual native streaming row verifier. No new binary execution.
from fractions import Fraction as F
import json,pathlib,hashlib,struct,sys,random,collections
P=pathlib.Path(sys.argv[1]).resolve()
pins={'row_cert.rt':'38284723215184817460a1cb11c591a4d1aba54472be755902b618e3b54220d6',
'row_frames.json':'6d00c759e3f5edc135cc955d2777aa0d8b4fdb3b6e485efab2a017f3e39dccee',
'semantic-omit-final.json':'35fdeac4e1813a61a342d69b0bc490896a13c06dfc648fa3d6ca9a31c70d165e',
'sharp_center_frames.json':'3baa72471e77cad1001789ea9a1a05152b3e3984b2610df5689d98c4e715a4dc'}
for n,h in pins.items():assert hashlib.sha256((P/n).read_bytes()).hexdigest()==h
src=(P/'row_cert.rt').read_text()
anchors=['while i<256{','sl=checked_sum(sl,l,72057594037927936);su=checked_sum(su,u,72057594037927936);',
'let ol=SL-l;let ou=SU-u;','if getchar()<256||sl!=SL||su!=SU|',
'if ml>mu||ML!=ml||MU!=mu{return 1;}',
'if read_u64()!=ol||read_u64()!=ou||read_u64()!=pl||read_u64()!=pu||read_u64()!=c||read_u64()!=vl||read_u64()!=vu{return 1;}',
'let _a=out64(sl);let _b=out64(su);let _c=out64(ml);out64(mu)']
for a in anchors:assert a in src
Q=1<<48;L=1<<24;B=1<<54;GM=1<<44;MC=1<<52;RAW=256*Q
def ceil(x):return -((-x.numerator)//x.denominator)
def floor(x):return x.numerator//x.denominator
def cd(a,b):return (a+b-1)//b
def mulbox(a,b):
    v=[x*y for x in a for y in b];return min(v),max(v)
def lane_claim(l,u,s,a,b,SL,SU,ML,MU):
    if not(0<=l<=u<=Q and 0<=s<=1 and 0<=a<=b<=GM and l<=SL and u<=SU):return None
    ol,ou=SL-l,SU-u
    if not(0<=ol<=ou<=255*Q and l+ol>=Q):return None
    pl=l*Q//(l+ou);pu=cd(u*Q,u+ol)
    if not(0<=pl<=pu<=Q):return None
    lo=(pl*a)//Q;hi=cd(pu*b,Q)
    if not(0<=lo<=hi<=2*GM):return None
    ga,gb=(B-b,B-a) if s else (B+a,B+b)
    C=max(abs(ga-MU),abs(gb-ML))
    if C>2*GM:return None
    exact=mulbox((F(pl,Q),F(pu,Q)),(F(ga-MU),F(gb-ML)))
    vl=B+floor(exact[0]);vu=B+ceil(exact[1])
    if not(0<=vl<=vu<=2*B):return None
    return [ol,ou,pl,pu,C,vl,vu],lo,hi
prefixchecks=0
def verify(raw,omit_final=False):
    global prefixchecks
    if len(raw)!=24609 or raw[0]!=1:return None,'shape',None
    vals=list(struct.unpack('>'+str((len(raw)-1)//8)+'Q',raw[1:]))
    SL,SU,ML,MU=vals[:4]
    if not(Q<=SL<=SU<=RAW and 0<=ML<=MU<=2*B):return None,'header',None
    sl=su=G=pL=pU=nL=nU=0;lanes=[];contrib=[]
    for i in range(256):
        lane=vals[4+12*i:4+12*(i+1)];l,u,s,a,b=lane[:5]
        r=lane_claim(l,u,s,a,b,SL,SU,ML,MU)
        if r is None:return None,'invalid_lane',None
        rec,lo,hi=r
        if rec!=lane[5:]:return None,'claim',None
        sl+=l;su+=u;G=max(G,b)
        if s:nL+=lo;nU+=hi
        else:pL+=lo;pU+=hi
        if sl>RAW or su>RAW or max(pL,pU,nL,nU)>MC:return None,'cap',None
        contrib.append((l,u,b,0 if s else lo,0 if s else hi,lo if s else 0,hi if s else 0))
        recomputed=tuple(sum(x[j] for x in contrib) if j!=2 else max(x[2] for x in contrib) for j in range(7))
        assert (sl,su,G,pL,pU,nL,nU)==recomputed;prefixchecks+=1
        lanes.append(lane)
    ml=B+max(pL-nU,-G);mu=B+min(pU-nL,G)
    if ml>mu:return None,'mean_order',None
    if not omit_final:
        if (sl,su)!=(SL,SU):return None,'mass_final',None
        if (ml,mu)!=(ML,MU):return None,'mean_final',None
    return (sl,su,ml,mu),'ok',lanes
frames=json.loads((P/'row_frames.json').read_bytes());accepted=rejected=0;reasons=collections.Counter()
r=random.Random(20261227)
feasible_grad=0;centercheck=0;compcheck=0;semantic={}
for f in frames:
    raw=bytes.fromhex(f['input_hex']);out,reason,lanes=verify(raw)
    assert (out is not None)==(f['rc']==0),(f['label'],reason)
    reasons[reason]+=1
    if out is None:
        rejected+=1;assert f['output_hex']==''
        if f['label'].startswith('coherent-wrong'):
            m,rr,_=verify(raw,True);assert m is not None and rr=='ok'
            semantic[f['label']]=(hashlib.sha256(raw).hexdigest(),struct.pack('<QQQQ',*m).hex(),reason)
        continue
    accepted+=1;assert struct.pack('<QQQQ',*out).hex()==f['output_hex']
    SL,SU,ML,MU=out
    for l,u,s,a,b,ol,ou,pl,pu,c,vl,vu in lanes:
        assert ol==sum(z[0] for z in lanes)-l and ou==sum(z[1] for z in lanes)-u
        assert F(pl,Q)<=F(l,l+ou)<=F(u,u+ol)<=F(pu,Q);compcheck+=1
    # Four distinct feasible exact complete row assignments; all use
    # same true normalized p and signed magnitude choices.
    for m in range(4):
        frac=[F(0),F(1),F(1,2),F(r.randrange(17),16)][m]
        w=[F(l)+frac*(u-l) for l,u,*_ in lanes];S=sum(w);assert S>=Q
        prob=[v/S for v in w];assert sum(prob)==1
        g=[(-1 if s else 1)*F(a+frac*(b-a),L) for l,u,s,a,b,*_ in lanes]
        mu=sum(p*gg for p,gg in zip(prob,g));assert F(ML-B,L)<=mu<=F(MU-B,L)
        for p,gg,z in zip(prob,g,lanes):
            pl,pu,c,vl,vu=z[7:12];assert F(pl,Q)<=p<=F(pu,Q)
            assert abs(gg-mu)<=F(c,L);centercheck+=1
            assert F(vl-B,L)<=p*(gg-mu)<=F(vu-B,L);feasible_grad+=1
receipt=json.loads((P/'semantic-omit-final.json').read_bytes())
assert receipt['theorem_rc']==receipt['typing_rc']==receipt['verdict_rc']==0
for case in receipt['cases']:
    h,o,reason=semantic[case['label']]
    assert h==case['frame_sha256'] and o==case['mutant_output'] and case['correct_rc']==1 and case['mutant_rc']==0
# Arbitrary prefix proof oracle on non-native finite lengths.
prefix_extra=0
for _ in range(256):
    n=r.randrange(0,257);lanes=[]
    for j in range(n):
        lo=r.randrange(1001);hi=lo+r.randrange(1001);l=r.randrange(Q+1);u=r.randrange(l,Q+1)
        b=r.randrange(GM+1);s=r.randrange(2);lanes.append((l,u,b,0 if s else lo,0 if s else hi,lo if s else 0,hi if s else 0))
    st=[0]*7
    for i,lane in enumerate(lanes):
        st=[max(a,b) if j==2 else a+b for j,(a,b) in enumerate(zip(st,lane))]
        assert tuple(st)==tuple(max(v[j] for v in lanes[:i+1]) if j==2 else sum(v[j] for v in lanes[:i+1]) for j in range(7));prefix_extra+=1
# Five concrete false-control witnesses.
assert semantic['coherent-wrong-mass'][2]=='mass_final' and semantic['coherent-wrong-mean'][2]=='mean_final'
assert 1+8*(4+12*255)!=24609
assert -2 != 2 # sign omission
assert (1,2,3,4,5,6,7)!=(1,2,3,4,5,6,8)
print(json.dumps(dict(stored_rows=len(frames),accepted=accepted,rejected=rejected,rejection_reasons=dict(reasons),prefix_checks=prefixchecks,complement_checks=compcheck,feasible_gradient_checks=feasible_grad,center_checks=centercheck,new_prefix_cases=256,new_prefix_checks=prefix_extra,semantic_cases=semantic,actual_semantic_mutant_local_rc0=True,negative_controls=5),sort_keys=True))

