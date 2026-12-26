// SPDX-License-Identifier: Apache-2.0
function test(){

const assert=(c,m)=>{if(!c)throw Error(m)};
const H=1n<<23n,U=H*2n,SIGN=1n<<31n,LIM=1n<<32n,INF=255n*H;
const e=w=>w/H%256n,s=w=>w/SIGN,eff=w=>e(w)===0n?1n:e(w),sig=w=>w%H+(e(w)?H:0n);
const val=w=>sig(w)*(1n<<(eff(w)-1n)), signed=w=>s(w)?-val(w):val(w), abs=x=>x<0n?-x:x;
const flip=w=>w^SIGN;
const R=(p,k)=>{const d=1n<<k,q=p/d,r=p%d;return q+BigInt(2n*r>d||2n*r===d&&q%2n!==0n)};
function candidate(a,b,cutoff) {
 if(e(a)===255n||e(b)===255n)return LIM;
 const A=eff(a),B=eff(b),d=abs(A-B),sa=s(a),sb=s(b);
 if(d>cutoff)return A>=B?a:b;
 const E=A>=B?B:A,p=sig(a)<<(A-E),q=sig(b)<<(B-E);
 let z,sg;
 if(sa===sb){z=p+q;sg=sa}else if(p>q){z=p-q;sg=sa}else if(q>p){z=q-p;sg=sb}else{z=0n;sg=0n}
 if(!z)return sg*SIGN;
 let l=BigInt(z.toString(2).length-1),t=E+l;
 if(t>277n)return sg*SIGN+INF;
 if(t>=24n){let be=t-23n,nn=l>=23n?R(z,l-23n):(z<<(23n-l));
 assert(nn>=H&&nn<=U,'normal guard');
 return sg*SIGN+(nn===U?(be+1n)*H:be*H+nn-H)}
 const nn=z<<(E-1n);assert(nn<H,'subnormal exact guard');return sg*SIGN+nn;
}
const rep=w=>w===INF?1n<<277n:val(w);
function nearest(x){
 if(x>=rep(INF))return INF;
 let lo=0n,hi=INF;while(hi-lo>1n){const m=(lo+hi)>>1n;if(rep(m)<=x)lo=m;else hi=m}
 const dl=x-rep(lo),dh=rep(hi)-x;return dl<dh?lo:dh<dl?hi:lo%2n===0n?lo:hi
}
function independent(a,b){
 if(e(a)===255n||e(b)===255n)return LIM;
 const x=signed(a)+signed(b);
 if(!x)return s(a)&&s(b)?SIGN:0n;
 return (x<0n?SIGN:0n)+nearest(abs(x));
}
let counts={pairs:0,operations:0,optimized_checks:0,finite:0,rejected:0,far_native:0,far_stronger:0,gap24:0,gap25:0,gap26:0,zeros:0,negative_zero:0,subnormal:0,overflow:0};
function one(a,b){const want=independent(a,b),got=candidate(a,b,31n),opt=candidate(a,b,25n);
 assert(got===want,'native mismatch');assert(opt===want,'stronger cutoff mismatch');
 counts.operations++;counts.optimized_checks++;
 if(want===LIM){counts.rejected++;return}
 counts.finite++;
 const d=abs(eff(a)-eff(b));if(d>31n)counts.far_native++;if(d>25n)counts.far_stronger++;
 if(d===24n)counts.gap24++;if(d===25n)counts.gap25++;if(d===26n)counts.gap26++;
 if(e(want)===255n)counts.overflow++;
 if(e(want)===0n){if(want%H)counts.subnormal++;else{counts.zeros++;if(s(want))counts.negative_zero++}}
}
function pair(a,b){counts.pairs++;one(a,b);one(a,flip(b))}
const pack=(sg,ex,f)=>sg*SIGN+ex*H+f;
for(let ea=0n;ea<256n;ea++)for(let eb=0n;eb<256n;eb++){
 pair(pack((ea+eb)%2n,ea,(ea*7919n+eb*1031n)%H),pack(eb%2n,eb,(ea*2311n+eb*1973n)%H))}
const fs=[0n,1n,H-2n,H-1n,H/2n];
for(let A=27n;A<255n;A+=3n)for(const d of [23n,24n,25n,26n,27n,31n,32n]) if(A>=d)
 for(const q of fs)for(const p of fs)pair(pack(q%2n,A,q),pack(p%2n,A-d,p));
let rng=0x524e4532n;function u32(){rng=(1664525n*rng+1013904223n)%LIM;return rng}
for(let i=0;i<10000;i++)pair(u32(),u32());
const a=0x3f800001n,b=0x33800000n;
assert(independent(a,b)===0x3f800002n&&candidate(a,b,23n)===a,'d24 tie');
const c=0x3f800000n,d=flip(0x337fffffn);
assert(independent(c,d)===0x3f7fffffn&&candidate(c,d,24n)===c,'d25 subtraction');
assert(independent(0x80000000n,0x80000000n)===0x80000000n,'minus zero');
assert(independent(0x3f800000n,0xbf800000n)===0n,'cancel +zero');
assert(independent(0x00800000n,flip(0x007fffffn))===1n,'exact min subnormal');
assert(independent(0x7f7fffffn,0x7f7fffffn)===INF,'overflow');
return counts;
}
console.log(JSON.stringify(test(),null,2));
