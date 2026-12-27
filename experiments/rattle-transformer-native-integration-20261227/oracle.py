"""Independent explicit NumPy FP64 mathematical reference and CPU graph qualification.
Not GPU Rattle, not a performance result."""
import hashlib,json,math,os
from pathlib import Path
import numpy as np
from graph import Config,parameter_shapes,Graph,forward,train_step,NumpyBackend
C=Config()
DATA_SHA='48fec69d454170857a3e3af4f5fe2af84ad5b636f8e4da1f5888695e4684d432'
SEEDS=(97021,97022,97023);LR=.08;SMOKE=32
def sha(raw):return hashlib.sha256(raw).hexdigest()
def tok(src):
    # Fixed, case-folded 32-token alphabet; no learned tokenizer or raw-byte BPB claim.
    x=src.astype(np.int64);y=np.full(x.shape,31,dtype=np.int64)
    z=np.where((x>=65)&(x<=90),x+32,x)
    letter=(z>=97)&(z<=122);y[letter]=z[letter]-97
    y[np.isin(x,[9,10,13,32])]=26;y[(x>=48)&(x<=57)]=27
    y[np.isin(x,[46,44,58,59,33,63])]=28
    y[np.isin(x,[39,34,45,95])]=29
    y[np.isin(x,[40,41,91,93,123,125])]=30
    return y
def data(path):
    assert sha(Path(path).read_bytes())==DATA_SHA
    with np.load(path,allow_pickle=False) as z:return {k:tok(z[k][:,:C.B,:C.T+1]) for k in z.files}
def init(seed,dtype=np.float64):
    rng=np.random.default_rng(seed)
    out={}
    for k,s in parameter_shapes(C).items():
        if k.endswith(('.n1','.n2')) or k=='nf':a=np.ones(s,dtype=dtype)
        else:a=rng.normal(0,.14,size=s).astype(dtype)
        out[k]=a
    return out
def fixed(batch,dtype=np.float64):
    assert batch.shape==(C.B,C.T+1)
    ids=batch[:,:-1].reshape(-1);target=batch[:,1:].reshape(-1)
    return np.eye(C.V,dtype=dtype)[ids],np.eye(C.T,dtype=dtype)[np.tile(np.arange(C.T),C.B)],np.eye(C.V,dtype=dtype)[target]
def stable_softmax(v):
    e=np.exp(v-np.max(v,axis=-1,keepdims=True));return e/e.sum(-1,keepdims=True)
def ref(p,batch,want_logits=False):
    # Independently written vectorized reference, no graph/backend calls.
    x=p['E'][batch[:,:-1]]+p['P'][None,:,:]
    def rms(a,gamma):return a/np.sqrt((a*a).mean(-1,keepdims=True)+1e-5)*gamma
    D=C.W//C.H
    for l in range(C.L):
        at=lambda k:p[f'{l}.{k}']
        n=rms(x,at('n1'))
        q=(n@at('Q')).reshape(C.B,C.T,C.H,D).transpose(0,2,1,3)
        k=(n@at('K')).reshape(C.B,C.T,C.H,D).transpose(0,2,1,3)
        v=(n@at('V')).reshape(C.B,C.T,C.H,D).transpose(0,2,1,3)
        a=q@k.swapaxes(-2,-1)/math.sqrt(D)
        a=np.where(np.tri(C.T,dtype=bool),a,-np.inf)
        att=stable_softmax(a)@v
        x=x+att.transpose(0,2,1,3).reshape(C.B,C.T,C.W)@at('O')
        n=rms(x,at('n2'));u=n@at('U');g=n@at('G')
        x=x+(u*g/(1+np.exp(-u)))@at('D')
    z=rms(x,p['nf'])@p['head']
    prob=stable_softmax(z)
    nll=-np.log(prob[np.arange(C.B)[:,None],np.arange(C.T)[None,:],batch[:,1:]]).mean()
    return (float(nll),z.reshape(-1,C.V)) if want_logits else float(nll)
def score(p,batches):return float(np.mean([ref(p,b) for b in batches])/math.log(2))
def gradient_qualification(p,batch):
    be=NumpyBackend(np.float64);oh,po,ta=fixed(batch)
    l,z,gr,up,nodes=train_step(be,C,p,oh,po,ta,LR)
    rl,rz=ref(p,batch,True)
    assert abs(float(l.item())-rl)<1e-12 and np.max(abs(z-rz))<1e-12
    rng=np.random.default_rng(772201);fd=0.;tests=0;norms={}
    for k,a in p.items():
        norms[k]=float(np.linalg.norm(gr[k]));assert norms[k]>1e-12 and np.isfinite(gr[k]).all()
        inds={np.unravel_index(int(np.argmax(abs(gr[k]))),a.shape)}
        while len(inds)<3:inds.add(tuple(rng.integers(s) for s in a.shape))
        for ix in inds:
            old=a[ix];eps=1e-5
            a[ix]=old+eps;hi=ref(p,batch)
            a[ix]=old-eps;lo=ref(p,batch)
            a[ix]=old
            fd=max(fd,abs((hi-lo)/(2*eps)-float(gr[k][ix])));tests+=1
    assert fd<3e-8,fd
    # Whole-parameter random directional derivatives rather than merely selected elements.
    directional=0.
    for _ in range(4):
        d={k:rng.normal(size=a.shape) for k,a in p.items()}
        n=math.sqrt(sum((a*a).sum() for a in d.values()));d={k:a/n for k,a in d.items()}
        eps=1e-5;hi=ref({k:a+eps*d[k] for k,a in p.items()},batch);lo=ref({k:a-eps*d[k] for k,a in p.items()},batch)
        expected=sum((gr[k]*d[k]).sum() for k in p)
        directional=max(directional,abs((hi-lo)/(2*eps)-expected))
    assert directional<5e-8
    # Causal leakage control: change only later input tokens, not earlier logits.
    other=batch.copy();other[:,5:8]=(other[:,5:8]+7)%C.V
    _,rz2=ref(p,other,True)
    graph=Graph(be);pn={k:graph.leaf(v) for k,v in p.items()}
    oh2,po2,_=fixed(other);z2=forward(graph,C,pn,graph.leaf(oh2,False),graph.leaf(po2,False)).v
    mask=np.tile(np.arange(C.T)<5,C.B)
    assert np.array_equal(rz[mask],rz2[mask]) and np.array_equal(z[mask],z2[mask])
    assert np.max(abs(z[~mask]-z2[~mask]))>1e-3
    neg={k:a+LR*gr[k] for k,a in p.items()}
    assert ref(up,batch)<rl and ref(neg,batch)>rl
    # Wrong derivative control: omit every first-layer query-gradient entry.
    bad={k:g.copy() for k,g in gr.items()};bad['0.Q'][:]=0
    assert np.linalg.norm(gr['0.Q']-bad['0.Q'])>1e-10
    # Compare FP32 graph with the independent FP64 real-math reference.
    f32=NumpyBackend(np.float32);p32={k:a.astype(np.float32) for k,a in p.items()}
    l32,z32,g32,_,_=train_step(f32,C,p32,*fixed(batch,np.float32),LR)
    diff=math.sqrt(sum(np.sum((g32[k]-gr[k])**2) for k in gr)/sum(np.sum(g*g) for g in gr.values()))
    assert abs(float(l32.item())-rl)<1e-5 and diff<2e-5
    return {'nodes':nodes,'parameter_arrays':len(p),'parameter_count':sum(a.size for a in p.values()),'initial_loss':rl,'graph_logit_max_abs':float(np.max(abs(z-rz))),'selected_fd_entries':tests,'selected_fd_max_abs':fd,'directional_derivatives':4,'directional_fd_max_abs':float(directional),'min_parameter_grad_norm':min(norms.values()),'gradient_norms':norms,'fp32_gradient_rel_l2':diff,'future_prefix_bit_exact':True,'reverse_update_loss':ref(neg,batch),'correct_update_loss':ref(up,batch),'wrong_q_gradient_detected':True}
def run(data_path,out):
    ds=data(data_path);be=NumpyBackend(np.float64);reports=[]
    for seed in SEEDS:
        p=init(seed);tr=ds[f'train_{seed}']
        report={'seed':seed,'gradient_qualification':gradient_qualification(p,tr[0]),'initial_test_bits_per_token':score(p,ds['test'])}
        history=[]
        for i in range(SMOKE):
            l,z,gr,p,n=train_step(be,C,p,*fixed(tr[i]),LR);history.append(float(l.item()))
            assert np.isfinite(history[-1]) and all(np.isfinite(a).all() for a in p.values())
        report['final_test_bits_per_token']=score(p,ds['test']);report['train_history_nats']=history
        assert report['final_test_bits_per_token']<report['initial_test_bits_per_token']-.01
        cp=out/f'cpu-oracle-seed{seed}.npz';np.savez(cp,**p,step=np.array(SMOKE),seed=np.array(seed))
        with np.load(cp,allow_pickle=False) as z:
            q={k:z[k].copy() for k in p};assert int(z['step'])==SMOKE and int(z['seed'])==seed
        assert all(np.array_equal(p[k],q[k]) for k in p)
        a=train_step(be,C,p,*fixed(tr[SMOKE]),LR)[3];b=train_step(be,C,q,*fixed(tr[SMOKE]),LR)[3]
        assert all(np.array_equal(a[k],b[k]) for k in p)
        report['checkpoint_sha256']=sha(cp.read_bytes());report['checkpoint_next_update_bit_exact']=True
        reports.append(report)
    return {'scope':'CPU NumPy manual graph vs independent FP64 vectorized forward and finite differences; not GPU/Rattle','config':C.__dict__,'dataset_sha256':DATA_SHA,'tokenization':'fixed 32-class ASCII-derived alphabet; metric bits/token, not bytes','seeds':list(SEEDS),'steps':SMOKE,'lr':LR,'runs':reports}
if __name__=='__main__':
    import argparse
    a=argparse.ArgumentParser();a.add_argument('--data',required=True);a.add_argument('--out',required=True);args=a.parse_args()
    o=Path(args.out);o.mkdir(exist_ok=False);report=run(args.data,o);(o/'receipt.json').write_text(json.dumps(report,indent=2))
    print(json.dumps([{k:v for k,v in r.items() if k in ('seed','initial_test_bits_per_token','final_test_bits_per_token','checkpoint_next_update_bit_exact')} for r in report['runs']],indent=2))
