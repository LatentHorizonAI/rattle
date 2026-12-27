console.log(JSON.stringify((function(){
const assert=(x,m)=>{if(!x)throw Error(m||"assert")};let permutations=0,prefixes=0,arrivalChecks=0,accepted=0,rejected=0,completeReturns=0,returnRejects=0,warpStages=0,warpReturns=0,partialReadRejects=0,controls=0;
const bit=(m,t)=>t>=0&&t<32&&((m>>>t)&1)!==0;
const member=(n,m,t)=>t>=0&&t<n&&bit(m,t);
const sameMask=(n,a,b)=>Array.from({length:n},(_,t)=>bit(a,t)===bit(b,t)).every(Boolean);
function admit(n,m,g,q,input,count,e){return member(n,m,e.t)&&bit(e.active,e.t)&&e.g===g&&e.q===q&&sameMask(n,e.m,m)&&count[e.t]===0&&e.v===input[e.t]}
function reference(n,m,g,q,input,seen,e){let lanes=Array.from({length:n},(_,t)=>t).filter(t=>bit(m,t));let eventLanes=Array.from({length:n},(_,t)=>t).filter(t=>bit(e.m,t));return lanes.includes(e.t)&&eventLanes.join()===lanes.join()&&((e.active>>>e.t)&1)&&e.g===g&&e.q===q&&!seen.has(e.t)&&e.v===input[e.t]}
function complete(n,m,count){return Array.from({length:n},(_,t)=>t).every(t=>!bit(m,t)||count[t]===1)}
function returnOK(n,m,act,count,d,s){return complete(n,m,count)&&member(n,m,d)&&member(n,m,s)&&bit(act,d)&&bit(act,s)}
function* perm(xs){if(!xs.length){yield [];return}for(let i=0;i<xs.length;i++)for(let tail of perm(xs.filter((_,j)=>j!==i)))yield [xs[i],...tail]}
for(let n=1;n<=5;n++)for(let m=1;m<(1<<n);m++){
 let lanes=Array.from({length:n},(_,t)=>t).filter(t=>bit(m,t)),input=Array.from({length:n},(_,t)=>n*1000+m*32+t),g=7,q=913; 
 for(let order of perm(lanes)){permutations++;let count=Array(n).fill(0),capture=Array(n).fill(undefined),seen=new Map(),events=[];
   for(let i=0;i<=order.length;i++){prefixes++;
     for(let t=0;t<=n;t++){let e={t,g,q,m,active:(1<<t)>>>0,v:input[t]};let tests=[e,{...e,g:g+1},{...e,q:q+1},{...e,active:0},{...e,v:(input[t]||0)+1}];for(let b=0;b<n;b++)tests.push({...e,m:m^(1<<b)});
       for(let x of tests){arrivalChecks++;let a=!!admit(n,m,g,q,input,count,x),b=!!reference(n,m,g,q,input,seen,x);assert(a===b,"admission");if(a)accepted++;else rejected++}
     }
     for(let d=0;d<n;d++)for(let s=0;s<n;s++)for(let a of [m,m&~(1<<s),0]){
       let ok=returnOK(n,m,a,count,d,s),r=seen.size===lanes.length&&lanes.includes(d)&&lanes.includes(s)&&bit(a,d)&&bit(a,s);
       assert(ok===r,"return");if(ok){assert(capture[s]===seen.get(s)&&capture[s]===input[s]);assert(events.filter(e=>e.t===s).length===1);completeReturns++;}else returnRejects++;
     }
     if(i===order.length)break;
     let t=order[i],e={t,g,q,m,active:(1<<t)>>>0,v:input[t]};assert(admit(n,m,g,q,input,count,e));seen.set(t,e.v);count[t]=1;capture[t]=e.v;events.push(e);
   }
 }
}
let seed=0x02c41031;const rand=n=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed%n};
const full=0xffffffff>>>0, n=32;
for(let trial=0;trial<400;trial++){
 let m=trial===0?full:(rand(0x100000000)>>>0);if(!m)m=1;
 let lanes=Array.from({length:n},(_,t)=>t).filter(t=>bit(m,t)),v=Array.from({length:n},(_,t)=>rand(1000000));
 for(let delta of [16,8,4,2,1]){
  let g=trial+1,q=0x1000+delta,count=Array(n).fill(0),cap=Array(n).fill(undefined),pending=lanes.slice();
  while(pending.length){let j=rand(pending.length),t=pending.splice(j,1)[0],e={t,g,q,m,active:(1<<t)>>>0,v:v[t]};assert(admit(n,m,g,q,v,count,e));count[t]=1;cap[t]=v[t];}
  assert(complete(n,m,count));warpStages++;
  let out=v.slice();for(let t of lanes){let src=t^delta,alt=Math.floor(t/delta)%2===0?t+delta:t-delta;assert(src===alt&&src>=0&&src<32&&(src^delta)===t);let allowed=returnOK(n,m,m,count,t,src);
   if(member(n,m,src)){assert(allowed&&cap[src]===v[src]);out[t]=cap[src];warpReturns++;}else{assert(!allowed);partialReadRejects++;}
  }v=out;
 }
}
let input=[10,20],m=3,g=8,q=77,count=[0,0],valid={t:0,g,q,m,active:1,v:10};
for(let e of [{...valid,g:g+1},{...valid,q:q+1},{...valid,m:1},{...valid,active:0},{...valid,v:20}]){assert(!admit(2,m,g,q,input,count,e));controls++}
assert(!returnOK(2,m,m,[1,0],0,1));controls++;
assert(!returnOK(2,m,1,[1,1],0,1));controls++;
assert(!returnOK(2,1,3,[1,0],0,1));controls++;
assert(!admit(2,m,g,q,input,[1,0],valid));controls++;
assert((0^16)!==(0^8));controls++;
return {permutations,prefixes,arrivalChecks,accepted,rejected,completeReturns,returnRejects,warpStages,warpReturns,partialReadRejects,controls};
})(), null, 2));
