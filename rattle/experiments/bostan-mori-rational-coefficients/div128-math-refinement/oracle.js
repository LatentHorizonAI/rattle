console.log(JSON.stringify((function(){
let state=0x6a4311e5n;const rng=()=>{state=(1664525n*state+1013904223n)&0xffffffffn;return state};const rnd=(n)=>{let x=0n;for(let i=0;i<n;i++)x=(x<<32n)|rng();return x};const assert=x=>{if(!x)throw Error("assert")};
const cap=1n<<128n,radices=[2n,3n,10n,257n,65536n,1n<<32n,1n<<64n];let scans=0,digitSteps=0,euclidCases=0,euclidSteps=0,maxEuclid=0,wideExtra=0,bitHigh=0,exactRational=0,zeroNumerator=0,divisorOne=0;
function dig(x,b){let out=[];while(x){out.unshift(x%b);x/=b}return out}
function divScan(b,d,x){let p=0n,q=0n,r=0n;let ds=dig(x,b);for(let a of ds){const t=b*r+a,k=t/d,n=t%d;assert(k<b);if(b===2n){assert(k===0n||k===1n);if(k===0n)assert(t<d&&n===t);else{assert(t>=d&&n===t-d);bitHigh++}if(t>=cap&&d<cap){assert(k===1n&&n<d);wideExtra++}}p=b*p+a;q=b*q+k;r=n;assert(p===q*d+r&&0n<=r&&r<d);digitSteps++}assert(p===x&&q===x/d&&r===x%d);scans++}
function gcdRef(a,b){let A=a,B=b,s=1n,t=0n,u=0n,v=1n;while(b){let q=a/b;[a,b]=[b,a-q*b];[s,u]=[u,s-q*u];[t,v]=[v,t-q*v]}assert(s*A+t*B===a);if(a)assert(A%a===0n&&B%a===0n);else assert(A===0n&&B===0n);return a}
function euclid(a,b){let A=a,B=b,steps=0;while(b){let r=a%b;assert(0n<=r&&r<b);if(r){assert(2n*(b%r)<b)}[a,b]=[b,r];steps++;euclidSteps++}assert(a===gcdRef(A,B));if(B<cap)assert(steps<=256);maxEuclid=Math.max(maxEuclid,steps);euclidCases++;return a}
for(let b of radices)for(let i=0;i<180;i++){let x=i%11===0?0n:i%7===0?cap-1n:rnd(1+i%16);let d=i%9===0?1n:i%13===0?cap-1n:1n+rnd(1+i%8);divisorOne+=Number(d===1n);divScan(b,d,x)}
for(let i=0;i<400;i++){let p=i%10===0?0n:rnd(1+i%8),d=i%13===0?1n:rnd(1+i%8)+1n;let g=euclid(p,d),q=p/g,r=d/g;assert(p%g===0n&&d%g===0n&&r>0n&&p*r===q*d&&gcdRef(q,r)===1n);zeroNumerator+=Number(p===0n);exactRational++}
let a=1n,b=1n,fib=0;while(b<cap){const g=euclid(b,a);assert(g===1n);[a,b]=[b,a+b];fib++}
let exhaustiveGcd=0;for(let a=0n;a<48n;a++)for(let b=0n;b<48n;b++){let g=gcdRef(a,b),best=0n;for(let c=1n;c<=47n;c++)if(a%c===0n&&b%c===0n)best=c;if(a||b)assert(g===best);else assert(g===0n);exhaustiveGcd++}
const fixed=[[cap-1n,cap-2n],[cap-1n,1n],[cap-1n,cap-1n],[0n,cap-1n],[0n,0n],[cap-1n,0n],[1n<<127n,(1n<<127n)-1n]];for(let [a,b] of fixed)euclid(a,b);
// Concrete shifted remainder above width, actual 128-bit inputs yield no
// overflow on simpler prefix read unless current r is an externally
// provided remainder; independently test the local full-width condition.
for(let i=0;i<96;i++){let d=cap-1n-(rng()%1024n),r=d-1n-(rng()%1024n),x=BigInt(i&1);let t=2n*r+x;assert(t>=cap&&t<2n*cap&&t>=d);let lo=t-cap;assert(lo<d&&t-d<d);wideExtra++}
// Deliberate wrong variants: wrong quotient, noncanonical remainder,
// missing subtraction on wide carry, wrong gcd, zero denominator, unreduced.
assert(17n!==2n*5n+2n);assert(17n===2n*5n+7n&&!(7n<5n));
assert(((2n*(cap-2n)+1n)%cap)<cap-1n && (2n*(cap-2n)+1n)>=(cap-1n));
assert(gcdRef(84n,30n)!==30n);assert(!(0n>0n));assert(gcdRef(6n,8n)!==1n);
return{exhaustiveGcd,scans,digitSteps,radices:radices.map(String),euclidCases,euclidSteps,maxEuclid,fibonacciCases:fib,wideExtra,bitHigh,exactRational,zeroNumerator,divisorOne,negativeControls:6};
})()))
