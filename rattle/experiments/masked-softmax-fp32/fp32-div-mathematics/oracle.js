// SPDX-License-Identifier: Apache-2.0
function test(){

const assert=(b,msg)=>{if(!b)throw Error(msg)};
const H=1n<<23n,U=H*2n,SIGN=1n<<31n,LIM=1n<<32n,INF=255n*H;
const e=w=>w/H%256n, s=w=>w/SIGN, eff=w=>e(w)===0n?1n:e(w), sig=w=>w%H+(e(w)?H:0n);
const units=w=>sig(w)*(1n<<(eff(w)-1n));
const R=(n,d)=>{let q=n/d,r=n%d;return q+BigInt(2n*r>d||2n*r===d&&q%2n!==0n)};
const pack=(sg,ex,f)=>sg*SIGN+ex*H+f;
function model(a,b){if(e(a)===255n||e(b)===255n||!sig(b))return LIM;
 const p=units(a)<<149n,d=units(b),sg=(s(a)+s(b))%2n,f=p/d;
 if(f>=1n<<277n)return sg*SIGN+INF;
 if(f<H){const q=R(p,d);assert(q<=H,'subnormal q');return sg*SIGN+q}
 const l=BigInt(f.toString(2).length-1), be=l-22n, step=1n<<(l-23n),q=R(p,d*step);
 assert(be>0n&&be<255n&&q>=H&&q<=U,'normal q');
 return sg*SIGN+(q===U?(be+1n)*H:be*H+q-H)
}
const rep=w=>w===INF?1n<<277n:units(w);
function independent(a,b) {
 if(e(a)===255n||e(b)===255n||!sig(b))return LIM;
 const p=units(a)<<149n,d=units(b),sg=(s(a)+s(b))%2n;
 if(p>=rep(INF)*d)return sg*SIGN+INF;
 let lo=0n,hi=INF;
 while(hi-lo>1n){const m=(lo+hi)>>1n;if(rep(m)*d<=p)lo=m;else hi=m}
 const dl=p-rep(lo)*d,dh=rep(hi)*d-p;
 return sg*SIGN+(dl<dh?lo:dh<dl?hi:lo%2n===0n?lo:hi)
}
function normalized(a,b){
 const A=sig(a),B=sig(b),l=BigInt(A.toString(2).length-1),r=BigInt(B.toString(2).length-1);let k,n,d,rb;
 if(l>=r){k=l-r;const D=B<<k;if(A>=D){n=A;d=D;rb=k+24n}
  else if(k===0n){n=2n*A;d=B;rb=23n}
  else{n=A;d=D/2n;rb=k+23n}}
 else{k=r-l;const N=A<<k;if(N>=B){n=N;d=B;rb=24n-k}else{n=2n*N;d=B;rb=23n-k}}
 assert(d>0n&&d<=n&&n<2n*d&&n<1n<<25n&&d<1n<<25n&&rb>=0n&&rb<48n,'normalized guard');
 assert(n*B*(1n<<rb)===A*d*(1n<<24n),'exact native ratio crossproduct');
 const t=rb+eff(a)+254n-eff(b);
 const P=units(a)<<149n,Q=units(b);
 if(t>=129n){assert(P*d===Q*n*(1n<<(t-129n)),'common hi scale')}
 else{assert(P*d*(1n<<(129n-t))===Q*n,'common low scale')}
 return {n,d,rb,t}
}
function nativeModel(a,b) {
 if(e(a)===255n||e(b)===255n||!sig(b))return LIM;
 const sg=(s(a)+s(b))%2n;
 if(!sig(a))return sg*SIGN;
 const {n,d,t}=normalized(a,b);
 counts.normalized++;
 if(t===128n){counts.t128++;if(n===d)counts.t128_tie++;else counts.t128_nonzero++}
 if(t<128n)counts.early_underflow++;
 if(t>=406n)return sg*SIGN+INF;
 if(t>=152n){const q=R(n*H,d);assert(H<=q&&q<=U,'native normal q');return sg*SIGN+(q===U?(t-150n)*H:(t-151n)*H+q-H)}
 if(t<128n)return sg*SIGN;
 const q=t===128n?R(n,2n*d):R(n*(1n<<(t-129n)),d);
 assert(q<=H,'native subnormal q');return sg*SIGN+q
}
let counts={normalized:0,t128:0,t128_tie:0,t128_nonzero:0,early_underflow:0,pairs:0,exponent_pairs:0,boundaries:0,random:0,finite:0,rejected:0,zeros:0,negative_zero:0,subnormals:0,normals:0,infinity:0,quotient_rounding:0,quotient_ties:0};
function check(a,b,group){const m=model(a,b),r=independent(a,b);
 assert(m===r,'div mismatch '+a.toString(16)+' '+b.toString(16)); assert(nativeModel(a,b)===r,'native branch mismatch');
 counts.pairs++;counts[group]++;
 if(r===LIM){counts.rejected++;return}counts.finite++;
 if(e(r)===0n){if(r%H){counts.subnormals++}else{counts.zeros++;if(s(r))counts.negative_zero++}}else if(e(r)===255n)counts.infinity++;else counts.normals++;
}
for(let a=0n;a<256n;a++)for(let b=0n;b<256n;b++)check(pack((a+b)%2n,a,(a*7919n+b*1031n)%H),pack(b%2n,b,(a*2311n+b*1973n)%H),'exponent_pairs');
let fs=[0n,1n,2n,3n,H/2n,H-2n,H-1n];
for(let a of [0n,1n,2n,22n,23n,24n,125n,126n,127n,128n,149n,150n,151n,252n,253n,254n,255n])
 for(let b of [0n,1n,2n,23n,126n,127n,128n,149n,151n,253n,254n,255n])
 for(let f of fs)for(let g of fs)check(pack((f+g)%2n,a,f),pack(g%2n,b,g),'boundaries');
let rng=0x46503344n;function u32(){rng=(1664525n*rng+1013904223n)%LIM;return rng}
for(let i=0;i<10000;i++)check(u32(),u32(),'random');
for(let d=1n;d<=64n;d++)for(let p=0n;p<=64n*d;p++){let z=R(p,d),q=p/d,best=null,be=null;
 for(let w=q>0n?q-1n:0n;w<=q+2n;w++){let r=p-w*d;if(r<0n)r=-r;if(best===null||r<be||r===be&&w%2n===0n){best=w;be=r}}
 assert(z===best&&2n*be<=d,'integer arbitrary denominator');
 if(2n*(p%d)===d){assert(z%2n===0n);counts.quotient_ties++}counts.quotient_rounding++;
}
assert(model(0x80000000n,0x3f800000n)===0x80000000n);
assert(model(0x3f800000n,0n)===LIM);
assert(model(0x00000001n,0x40000000n)===0n,'exact underflow tie');
assert(model(0x00000003n,0x40000000n)===2n,'odd underflow tie'); assert(nativeModel(0x00000003n,0x40800000n)===1n,'3 minsub/4 corrected boundary');
assert(model(0x7f7fffffn,0x3f000000n)===INF,'overflow');
assert(model(0x3f800000n,0x3f800000n)===0x3f800000n);
assert(R(U*2n-1n,2n)===U,'top carry tie even');
return counts;

}
console.log(JSON.stringify(test(),null,2));
