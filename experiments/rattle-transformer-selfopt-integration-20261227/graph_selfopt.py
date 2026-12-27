"""Backend-independent manual reverse-mode graph for a genuine causal Transformer.

Only the backend performs numerical operations. The host builds the graph, shapes,
fixed index maps and dispatches operations. NumPy reference backend is not Rattle.
A direct SASS backend MUST implement every operation; no implicit host fallback.
"""
from dataclasses import dataclass
import math
@dataclass(eq=False)
class Node:
    v: object
    parents: tuple=()
    grad: object=None
    requires: bool=True
    joint_vjp: object=None

class Graph:
    def __init__(self,b): self.b=b
    def leaf(self,v,requires=True):return Node(v,requires=requires)
    def make(self,v,*links):
        p=tuple((n,f) for n,f in links if n.requires)
        return Node(v,p,requires=bool(p))
    def add(self,a,b):
        return self.make(self.b.axpby(a.v,b.v,1.,1.),(a,lambda g:g),(b,lambda g:g))
    def scale(self,a,s):
        return self.make(self.b.axpby(a.v,a.v,s,0.),(a,lambda g:self.b.axpby(g,g,s,0.)))
    def mul(self,a,b):
        return self.make(self.b.mul(a.v,b.v),(a,lambda g:self.b.mul(g,b.v)),(b,lambda g:self.b.mul(g,a.v)))
    def mm(self,a,b):
        out=self.b.gemm(a.v,b.v)
        if a.requires and b.requires:
            # Joint reverse exactly once for both inputs. No persistent cache,
            # no hidden fallback, and same accumulation order including a is b.
            return Node(out,((a,None),(b,None)),requires=True,joint_vjp=lambda g:self.b.gemm_backward(a.v,b.v,g))
        return self.make(out,(a,lambda g:self.b.gemm(g,self.b.transpose(b.v))),(b,lambda g:self.b.gemm(self.b.transpose(a.v),g)))
    def transpose(self,a):
        return self.make(self.b.transpose(a.v),(a,lambda g:self.b.transpose(g)))
    def slice(self,a,r0,r1,c0,c1):
        return self.make(self.b.slice2(a.v,r0,r1,c0,c1),(a,lambda g:self.b.scatter2(g,a.v.shape,r0,r1,c0,c1)))
    def concat(self,items,axis):
        assert axis in (0,1) and len(items)>0
        v=self.b.concat([n.v for n in items],axis)
        links=[];o=0
        for n in items:
            r,c=n.v.shape
            if axis==0:
                rr=o;o+=r;links.append((n,lambda g,rr=rr,r=r,c=c:self.b.slice2(g,rr,rr+r,0,c)))
            else:
                cc=o;o+=c;links.append((n,lambda g,cc=cc,r=r,c=c:self.b.slice2(g,0,r,cc,cc+c)))
        return self.make(v,*links)
    def row_sum(self,a):
        r,c=a.v.shape
        return self.make(self.b.gemm(a.v,self.b.ones((c,1))),(a,lambda g:self.b.gemm(g,self.b.ones((1,c)))))
    def col_sum(self,a):
        r,c=a.v.shape
        return self.make(self.b.gemm(self.b.ones((1,r)),a.v),(a,lambda g:self.b.gemm(self.b.ones((r,1)),g)))
    def expand_col(self,a,c):
        r,one=a.v.shape;assert one==1
        return self.make(self.b.gemm(a.v,self.b.ones((1,c))),(a,lambda g:self.b.gemm(g,self.b.ones((c,1)))))
    def expand_row(self,a,r):
        one,c=a.v.shape;assert one==1
        return self.make(self.b.gemm(self.b.ones((r,1)),a.v),(a,lambda g:self.b.gemm(self.b.ones((1,r)),g)))
    def rsqrt(self,a,eps):
        y=self.b.rsqrt(a.v,eps)
        def vjp(g):
            return self.b.axpby(self.b.mul(g,self.b.mul(self.b.mul(y,y),y)),g,-.5,0.)
        return self.make(y,(a,vjp))
    def swiglu(self,x,z):
        y=self.b.swiglu(x.v,z.v)
        def vjp_x(g):
            s=self.b.sigmoid(x.v);one=self.b.ones(s.shape)
            ds=self.b.mul(s,self.b.axpby(one,s,1.,-1.))
            d=self.b.axpby(s,self.b.mul(x.v,ds),1.,1.)
            return self.b.mul(self.b.mul(g,z.v),d)
        def vjp_z(g):
            s=self.b.sigmoid(x.v)
            return self.b.mul(g,self.b.mul(x.v,s))
        return self.make(y,(x,vjp_x),(z,vjp_z))
    def softmax(self,a):
        p=self.b.softmax(a.v)
        return self.make(p,(a,lambda g:self.b.softmax_backward(p,g)))
    def prefix_softmax(self,a):
        # Exact causal semantics: no future logit is passed to the kernel.
        r,c=a.v.shape;assert r==c
        rows=[]
        for i in range(r):
            pre=self.slice(a,i,i+1,0,i+1)
            prob=self.softmax(pre)
            if i+1<c:prob=self.concat([prob,self.leaf(self.b.zeros((1,c-i-1)),False)],1)
            rows.append(prob)
        return self.concat(rows,0)
    def rms(self,a,gamma,eps=1e-5):
        n,w=a.v.shape
        var=self.scale(self.row_sum(self.mul(a,a)),1./w)
        inv=self.expand_col(self.rsqrt(var,eps),w)
        return self.mul(self.mul(a,inv),self.expand_row(gamma,n))
    def ce(self,logits,target):
        # CE uses only each selected positive target probability (one per row).
        n,v=logits.v.shape
        p=self.b.softmax(logits.v)
        chosen=self.b.gemm(self.b.mul(p,target.v),self.b.ones((v,1)))
        logp=self.b.log(chosen)
        mean=self.b.gemm(self.b.ones((1,n)),logp)
        loss=self.b.axpby(mean,mean,-1./n,0.)
        def vjp(g):
            d=self.b.axpby(p,target.v,1./n,-1./n)
            scalar=self.b.gemm(self.b.ones((n,1)),g)
            return self.b.mul(d,self.b.gemm(scalar,self.b.ones((1,v))))
        return self.make(loss,(logits,vjp))
    def backward(self,loss):
        order=[];seen=set()
        def dfs(n):
            if n in seen:return
            seen.add(n)
            for p,_ in n.parents:dfs(p)
            order.append(n)
        dfs(loss)
        for n in order:n.grad=None
        loss.grad=self.b.ones(loss.v.shape)
        for n in reversed(order):
            if n.grad is None:continue
            if n.joint_vjp is not None:
                grads=n.joint_vjp(n.grad);assert len(grads)==len(n.parents)
                pairs=[(p,g) for (p,_),g in zip(n.parents,grads)]
            else:pairs=[(p,vjp(n.grad)) for p,vjp in n.parents]
            for p,g in pairs:
                assert g.shape==p.v.shape
                p.grad=g if p.grad is None else self.b.axpby(p.grad,g,1.,1.)
        return order

@dataclass(frozen=True)
class Config:
    B:int=2; T:int=8; W:int=16; H:int=2; I:int=32; V:int=32; L:int=2
    def verify(self):
        assert self.B>=1 and self.T>=2 and self.W%self.H==0 and self.L>=2 and self.I>=self.W
        # Existing mode12 launch envelope, explicit bounded tiny model only.
        assert max(self.B*self.T,self.T,self.W,self.I,self.V)<=1024

def parameter_shapes(c):
    c.verify();p={'E':(c.V,c.W),'P':(c.T,c.W)}
    for i in range(c.L):
        for key,shape in [('n1',(1,c.W)),('Q',(c.W,c.W)),('K',(c.W,c.W)),('V',(c.W,c.W)),('O',(c.W,c.W)),('n2',(1,c.W)),('U',(c.W,c.I)),('G',(c.W,c.I)),('D',(c.I,c.W))]:
            p[f'{i}.{key}']=shape
    p['nf']=(1,c.W);p['head']=(c.W,c.V)
    return p

def forward(g,c,p,token_onehot,position_onehot):
    h=g.add(g.mm(token_onehot,p['E']),g.mm(position_onehot,p['P']))
    for i in range(c.L):
        w=c.W//c.H;at=lambda k:p[f'{i}.{k}']
        qn=g.rms(h,at('n1'));Q=g.mm(qn,at('Q'));K=g.mm(qn,at('K'));V=g.mm(qn,at('V'))
        seq=[]
        for b in range(c.B):
            heads=[];r=b*c.T
            for hidx in range(c.H):
                col=hidx*w
                q=g.slice(Q,r,r+c.T,col,col+w)
                k=g.slice(K,r,r+c.T,col,col+w)
                v=g.slice(V,r,r+c.T,col,col+w)
                score=g.scale(g.mm(q,g.transpose(k)),1./math.sqrt(w))
                prob=g.prefix_softmax(score)
                heads.append(g.mm(prob,v))
            seq.append(g.concat(heads,1))
        mix=g.concat(seq,0)
        h=g.add(h,g.mm(mix,at('O')))
        hn=g.rms(h,at('n2'))
        h=g.add(h,g.mm(g.swiglu(g.mm(hn,at('U')),g.mm(hn,at('G'))),at('D')))
    return g.mm(g.rms(h,p['nf']),p['head'])

def train_step(b,c,parameters,onehot,pos,target,lr):
    g=Graph(b)
    p={k:g.leaf(v) for k,v in parameters.items()}
    logits=forward(g,c,p,g.leaf(onehot,False),g.leaf(pos,False))
    loss=g.ce(logits,g.leaf(target,False))
    graph=g.backward(loss)
    assert all(n.grad is not None for n in p.values())
    updated={k:b.axpby(n.v,n.grad,1.,-lr) for k,n in p.items()}
    return loss.v,logits.v,{k:n.grad for k,n in p.items()},updated,len(graph)

class NumpyBackend:
    """CPU numerical oracle for graph; explicitly not direct Rattle."""
    def __init__(self,dtype):
        self.np=__import__('numpy');self.dtype=dtype
    def upload(self,x):return self.np.ascontiguousarray(x,dtype=self.dtype)
    def download(self,x):return self.np.array(x,copy=True)
    def zeros(self,shape):return self.np.zeros(shape,dtype=self.dtype)
    def ones(self,shape):return self.np.ones(shape,dtype=self.dtype)
    def axpby(self,x,z,a,b):
        assert x.shape==z.shape
        return x*self.dtype(a)+z*self.dtype(b)
    def mul(self,x,z):
        assert x.shape==z.shape
        return x*z
    def gemm(self,a,b):
        assert a.shape[1]==b.shape[0]
        return a@b
    def transpose(self,a):return self.np.ascontiguousarray(a.T)
    def slice2(self,a,r0,r1,c0,c1):return self.np.ascontiguousarray(a[r0:r1,c0:c1])
    def scatter2(self,a,shape,r0,r1,c0,c1):
        out=self.zeros(shape);assert a.shape==(r1-r0,c1-c0)
        out[r0:r1,c0:c1]=a;return out
    def concat(self,items,axis):return self.np.concatenate(items,axis=axis)
    def rsqrt(self,a,eps):return self.dtype(1.)/self.np.sqrt(a+self.dtype(eps))
    def sigmoid(self,a):return self.dtype(1.)/(self.dtype(1.)+self.np.exp(-a))
    def swiglu(self,x,z):return x*z*self.sigmoid(x)
    def softmax(self,x):
        m=x-x.max(1,keepdims=True);e=self.np.exp(m);return e/e.sum(1,keepdims=True)
    def softmax_backward(self,p,g):return p*(g-(p*g).sum(1,keepdims=True))
    def log(self,x):
        assert self.np.all(x>0) and self.np.isfinite(x).all()
        return self.np.log(x)
