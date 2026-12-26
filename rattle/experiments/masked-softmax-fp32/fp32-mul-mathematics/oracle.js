// SPDX-License-Identifier: Apache-2.0
function test(){

const assert=(x,m)=>{if(!x)throw Error(m)};
const H=1n<<23n, U=1n<<24n, SIG=H-1n, SIGN=1n<<31n, LIM=1n<<32n, INF=255n*H, MAX=INF-1n;
const abs=x=>x<0n?-x:x;
const exponent=w=>(w/H)%256n, effective=e=>e===0n?1n:e, sig=w=>(w%H)+(exponent(w)===0n?0n:H), sign=w=>w/SIGN;
const pack=(s,e,f)=>s*SIGN+e*H+f;
const round=(p,d)=>{let q=p/d,r=p%d;return q+BigInt(2n*r>d||2n*r===d&&q%2n!==0n)};
function algorithm(a,b) {
 const ea=exponent(a),eb=exponent(b); if(ea===255n||eb===255n)return LIM;
 const s=(sign(a)+sign(b))%2n,p=sig(a)*sig(b);if(!p)return pack(s,0n,0n);
 const E=effective(ea)+effective(eb),l=BigInt(p.toString(2).length-1),t=E+l;
 if(t>427n)return pack(s,255n,0n);
 let q,be;
 if(t>=174n) {
  be=t-173n;
  q=l>=23n?round(p,1n<<(l-23n)):p*(1n<<(23n-l));
  assert(q>=H&&q<=U&&be>0n&&be<255n,'normal guard');
  return q===U?pack(s,be+1n,0n):pack(s,be,q-H)
 }
 q=E>=151n?p*(1n<<(E-151n)):(151n-E>48n?0n:round(p,1n<<(151n-E)));
 assert(q<=H,'subnormal guard');
 return q===H?pack(s,1n,0n):pack(s,0n,q)
}
const unit149=w=>sig(w)*(1n<<(effective(exponent(w))-1n));
const represent=w=>w===INF?(1n<<426n):(unit149(w)<<149n);
// Independent nearest over monotonically ordered positive binary32 encodings,
// with a virtual finite continuation at 2^128 for overflow midpoint.
// Integer common units are exact rational multiples of 2^-298.
function oracle(a,b) {
 if(exponent(a)===255n||exponent(b)===255n)return LIM;
 const s=(sign(a)+sign(b))%2n,x=unit149(a)*unit149(b);
 if(x>=represent(INF))return s*SIGN+INF;
 let lo=0n,hi=INF;
 while(hi-lo>1n){const m=(lo+hi)>>1n;if(represent(m)<=x)lo=m;else hi=m}
 let d0=x-represent(lo),d1=represent(hi)-x;
 const z=d0<d1?lo:d1<d0?hi:(lo%2n===0n?lo:hi);
 return s*SIGN+z
}
let counts={pairs:0,zeros:0,negative_zero:0,subnormals:0,normals:0,infinity:0,nonfinite_rejected:0,exponent_grid_pairs:0,boundaries:0,random_pairs:0,grid_halfway:0,grid_carry:0,grid_zero_shortcut:0};
function check(a,b,which) {
 const got=algorithm(a,b),want=oracle(a,b);
 assert(got===want,'mismatch '+a.toString(16)+' '+b.toString(16)+' '+got.toString(16)+' '+want.toString(16));
 counts.pairs++;counts[which]++;
 if(got===LIM){counts.nonfinite_rejected++;return}
 const e=exponent(got),f=got%H;
 if(e===255n)counts.infinity++;
 else if(e===0n){if(f===0n){counts.zeros++;if(sign(got))counts.negative_zero++}else counts.subnormals++}
 else counts.normals++;
}
for(let ea=0n;ea<=255n;ea++)for(let eb=0n;eb<=255n;eb++) {
 const a=pack((ea+eb)%2n,ea,(ea*7919n+eb*1031n)%H),b=pack(eb%2n,eb,(ea*2311n+eb*1973n)%H);check(a,b,'exponent_grid_pairs')
}
const fields=[0n,1n,2n,3n,H/2n-1n,H/2n,H/2n+1n,H-3n,H-2n,H-1n];
for (const ea of [0n,1n,2n,22n,23n,24n,125n,126n,127n,128n,149n,150n,151n,252n,253n,254n,255n])
 for (const eb of [0n,1n,22n,23n,126n,127n,128n,149n,151n,253n,254n,255n])
 for(const f of fields) for(const g of fields)check(pack((f+g)%2n,ea,f),pack(g%2n,eb,g),'boundaries');
let rnd=0x8172a5b3n;
function u32(){rnd=(1664525n*rnd+1013904223n)%LIM;return rnd}
for(let i=0;i<10000;i++)check(u32(),u32(),'random_pairs');
for(let k=1n;k<=48n;k++){const d=1n<<k;
 for(const q of [0n,1n,H-1n,H,U-1n,U]) {
  const p=q*d+d/2n;
  if(p>=1n<<48n)continue;
  const z=round(p,d);assert(z%2n===0n&&abs(p-z*d)*2n===d,'grid halfway');counts.grid_halfway++;
 }
 if(k<=24n){const p=(U-1n)*d+d/2n;assert(round(p,d)===U);counts.grid_carry++}
}
for(let sh=49n;sh<=149n;sh++) {assert(round((1n<<48n)-1n,1n<<sh)===0n);counts.grid_zero_shortcut++}
assert(algorithm(0x80000000n,0x3f800000n)===0x80000000n,'sign negative zero');
assert(algorithm(0x7f7fffffn,0x40000000n)===0x7f800000n,'overflow');
assert(algorithm(0x00800000n,0x3f000000n)===0x00400000n,'gradual subnormal');
assert(round(5n,2n)===2n&&round(7n,2n)===4n,'tie both parities');
assert(round((U-1n)*2n+1n,2n)===U,'normal carry');
return counts;

}
console.log(JSON.stringify(test(),null,2));
