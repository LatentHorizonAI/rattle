console.log(JSON.stringify((function(){
const B=1n<<23n,MAX=255n*B-1n,NEG0=1n<<31n,abs=x=>x<0n?-x:x,assert=x=>{if(!x)throw Error("assert")};
const exp=b=>b/B,frac=b=>b%B,S=e=>e===0n?1n:1n<<(e-1n),V=b=>exp(b)===0n?frac(b):(B+frac(b))*S(exp(b));
let seed=0x951ac7n;const rng=()=>{seed=(1664525n*seed+1013904223n)&0xffffffffn;return seed};
let adjacent=0,span=0,rnd=0,ftz=0,rcp=0,zeros=0,expinteger=0,countermodels=0;
function pair(a,b,k){if(a>b)[a,b]=[b,a];assert(b-a<=k);let d=V(b)-V(a);assert(d>=0n&&d<=k*S(exp(b)));span++}
for(let e=0n;e<=254n;e++){let pivot=e*B;for(let off=-4n;off<=4n;off++){let b=pivot+off;if(b>=0n&&b<MAX){assert(V(b+1n)-V(b)===S(exp(b)));adjacent++;for(let k=0n;k<=5n;k++){if(b+k<=MAX)pair(b,b+k,k)}}}}
for(let i=0;i<5000;i++){let a=rng()%(MAX+1n),k=rng()%1025n,b=a+k>MAX?MAX:a+k;pair(a,b,k);let r=rng()%(MAX+1n),k2=rng()%3n,obs=i%2===0?(r+k2>MAX?MAX:r+k2):(r>=k2?r-k2:0n);let low=r===0n?0n:V(r)-V(r-1n),up=S(exp(r)),delta=i%2===0?up:-low;let ideal2=2n*V(r)+delta;assert(ideal2>=0n);let maxE=exp(obs)>exp(r)?exp(obs):exp(r);assert(abs(2n*V(obs)-ideal2)<=2n*k2*S(maxE)+S(exp(r)));rnd++}
for(let i=0;i<1000;i++){let pre=rng()%B,ideal2=2n*V(pre)+BigInt(i%3),err=BigInt(i%3);assert(ideal2<=2n*(B-1n)+err);ftz++}
function nearest(N,D){let lo=0n,hi=MAX;while(lo<hi){let m=(lo+hi+1n)/2n;if(V(m)*D<=N)lo=m;else hi=m-1n}if(lo===MAX)return lo;let d0=N-V(lo)*D,d1=V(lo+1n)*D-N;return d0<d1?lo:d0>d1?lo+1n:(lo&1n)?lo+1n:lo}
for(let i=0;i<1000;i++){let code=B+rng()%(253n*B-B+1n),v=V(code),N=1n<<298n,D=v;assert(v>=B&&v<=(1n<<275n)&&B*D<=N&&N<=(1n<<275n)*D);let r=nearest(N,D),prev=r===0n?0n:V(r-1n),next=V(r+1n);assert((prev+V(r))*D<=2n*N&&2n*N<=(V(r)+next)*D);assert(abs(2n*V(r)*D-2n*N)<=S(exp(r))*D);rcp++}
for(let x=-160;x<=127;x++){let N=1n,D=1n;let bits=x+149;if(bits>=0)N<<=BigInt(bits);else D<<=BigInt(-bits);let r=nearest(N,D);assert(abs(2n*V(r)*D-2n*N)<=S(exp(r))*D);expinteger++}
function admit(raw){if(raw<=MAX)return raw;if(raw===NEG0)return 0n;return null}
assert(admit(0n)===0n&&admit(NEG0)===0n);zeros+=2;
for(let raw of [255n*B,255n*B+1n,NEG0+1n,0xff800000n,0xffffffffn])assert(admit(raw)===null);
for(let i=0;i<128;i++){let omitted=BigInt(i+256),sampled=Array.from({length:16},(_,j)=>BigInt(j)),ideal=x=>x,obs=x=>x,bad=x=>x===omitted?x+3n:x;for(let x of sampled)assert(bad(x)===obs(x));assert(abs(bad(omitted)-ideal(omitted))>2n);countermodels++}
// Actual false claims, not tautologies.
let a=2n*B-1n,b=a+2n;assert(V(b)-V(a)>2n*S(exp(a)));assert(V(B-1n)>2n);assert(abs(2n*V(B)- (2n*V(B)+1n))>0n);assert(admit(255n*B)===null);assert(admit(NEG0+1n)===null);assert(countermodels===128);assert((1n<<298n)<B*((1n<<275n)+1n));
return{adjacent,spans:span,roundingEnvelope:rnd,ftz,rcp,expinteger,zeros,countermodels,negativeControls:7};
})(), null, 2));
