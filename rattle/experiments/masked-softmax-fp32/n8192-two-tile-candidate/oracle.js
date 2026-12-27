console.log(JSON.stringify((function(){
const assert=(x,m)=>{if(!x)throw Error(m||"assert")};
const idx=(t,g,l,k)=>t*4096+g*1024+l*4+k;
const dec=i=>[Math.floor(i/4096),Math.floor(i%4096/1024),Math.floor(i%1024/4),i%4];
let seen=new Set(),inverse=0,tailChecks=0,alignedChecks=0,scratchChecks=0,rows=0,exactProb=0,exactVjp=0,maskedRows=0,controls=0;
for(let t=0;t<2;t++)for(let g=0;g<4;g++)for(let l=0;l<256;l++)for(let k=0;k<4;k++){let i=idx(t,g,l,k);assert(i>=0&&i<8192&&!seen.has(i));seen.add(i);assert(JSON.stringify(dec(i))===JSON.stringify([t,g,l,k]));inverse++}
assert(seen.size===8192);
for(let n=1;n<=8192;n++){let q=Math.floor(n/4),r=n%4;assert(q*4+r===n);for(let v=0;v<=2048;v++){let full=4*v+3<n;assert(full===(v<q));for(let k=0;k<4;k++)assert((4*v+k<n)===(v<q||v===q&&k<r));tailChecks++;} }
let seed=0x58f723ab;const rnd=n=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed%n};
for(let rep=0;rep<5000;rep++){let n=rnd(8192)+1,stride=Math.ceil(n/4)*4+4*rnd(20),B=rnd(128)+1,row=rnd(B),base=(rnd(100000)+1)*16,v=rnd(Math.max(1,Math.floor(n/4))),extent=base+4*B*stride,addr=base+4*(row*stride+4*v);
 if(4*v+3<n){assert(addr%16===0&&addr+16<=extent);alignedChecks++}
 let i=rnd(4096),j=rnd(4096);assert(4*i+4<=16384&&4*i+4<=16384+4*j&&16384+4*j+4<=32768);scratchChecks++;
}
const gcd=(a,b)=>{if(a<0n)a=-a;if(b<0n)b=-b;while(b){let r=a%b;a=b;b=r}return a};
const F=(a,b=1n)=>{a=BigInt(a);b=BigInt(b);assert(b!==0n);if(b<0n){a=-a;b=-b}let g=gcd(a,b);return[a/g,b/g]};
const add=(a,b)=>F(a[0]*b[1]+b[0]*a[1],a[1]*b[1]),mul=(a,b)=>F(a[0]*b[0],a[1]*b[1]),neg=a=>[-a[0],a[1]],sub=(a,b)=>add(a,neg(b)),div=(a,b)=>F(a[0]*b[1],a[1]*b[0]),eq=(a,b)=>a[0]===b[0]&&a[1]===b[1],sum=xs=>xs.reduce(add,F(0)),power2=e=>e>=0?F(1n<<BigInt(e)):F(1n,1n<<BigInt(-e));
const shapes=[1,3,4,255,1023,4095,4096,4097,4100,8191,8192,8192,8192,8192,8192,8192,8192,8192,8192];
for(let trial=0;trial<shapes.length;trial++){let n=shapes[trial],n0=Math.min(n,4096),split=[Array.from({length:n0},(_,i)=>i),Array.from({length:n-n0},(_,i)=>n0+i)],shift=trial%3===0?1000000:trial%3===1?-1000000:0;
 let log=Array.from({length:n},()=>rnd(41)-20+shift),g=Array.from({length:n},()=>F(rnd(65)-32,8));
 let mask=Array.from({length:n},(_,i)=>trial===1?false:trial===14?i>=4096:trial===15?i<4096:trial===16?i===8191:rnd(5)>0);
 if(!mask.some(Boolean)){maskedRows++;assert(sum(mask.map(()=>F(0)))[0]===0n);continue;}
 let active=log.filter((_,i)=>mask[i]),M=Math.max(...active),local=split.map(indices=>{let act=indices.filter(i=>mask[i]);return act.length?Math.max(...act.map(i=>log[i])):null;});
 let caches=split.map((indices,t)=>indices.map(i=>mask[i]?power2(log[i]-local[t]):F(0))),scales=local.map(m=>m===null?F(0):power2(m-M)),D=add(mul(scales[0],sum(caches[0])),mul(scales[1],sum(caches[1])));
 let glob=log.map((v,i)=>mask[i]?power2(v-M):F(0)),Dref=sum(glob);assert(eq(D,Dref)&&D[0]>0n);
 let p=caches.flatMap((a,t)=>a.map(w=>div(mul(scales[t],w),D))),pref=glob.map(w=>div(w,Dref));assert(eq(sum(p),F(1)));
 for(let i=0;i<n;i++){assert(eq(p[i],pref[i]));exactProb++}
 let dot0=sum(split[0].map(i=>mul(p[i],g[i]))),dot1=sum(split[1].map(i=>mul(p[i],g[i]))),dot=add(dot0,dot1),dotRef=sum(pref.map((v,i)=>mul(v,g[i])));assert(eq(dot,dotRef));
 let dx=p.map((v,i)=>mul(v,sub(g[i],dot)));for(let i=0;i<n;i++){let ref=sub(mul(pref[i],g[i]),mul(pref[i],dotRef));assert(eq(dx[i],ref));exactVjp++}assert(eq(sum(dx),F(0)));rows++;
}
assert(idx(1,0,0,0)!==idx(0,0,0,0));controls++;
assert(idx(0,1,0,0)!==idx(0,0,0,0));controls++;
assert(4*Math.floor(8191/4)+3>=8191);controls++;
assert(4*(8191)+16>4*8191);controls++;
assert(4*4095+4<=16384&&4*4096+4>16384);controls++;
let p=F(1,2),g0=F(1),g1=F(3),global=add(mul(p,g0),mul(p,g1));assert(!eq(mul(p,sub(g0,global)),mul(p,sub(g0,mul(p,g0)))));controls++;
assert(!eq(add(F(1),mul(F(1,2),F(1))),F(2)));controls++;
assert(!eq(div(F(1),F(3,2)),div(F(1),F(1))));controls++;
assert(8*8192+8*4096>8*8192);controls++;
return{inverse,tailChecks,alignedChecks,scratchChecks,rows,exactProb,exactVjp,maskedRows,controls,logical8192:{forwardGlobal:65536,backwardGlobal:98304,forwardScratchMove:32768,backwardScratchMove:65536,forwardScratchCapacity:16384,backwardScratchCapacity:32768}};
})(), null, 2));
