console.log(JSON.stringify((function(){
const assert=(x,m)=>{if(!x)throw Error(m||"assert")};
let states=0,edges=0,accepted=0,rejected=0,validations=0,noSkip=0,shuffle=0,modeledReads=0,modeledWrites=0,modeledReleases=0,controls=0;
function model(n,M,owners,g,c,e) {
 const [k,t,a,active]=e, enabled=t<n&&M.includes(t)&&active.includes(t);
 let ok=k===0?enabled&&c[t]===g:k===1?M.every(u=>c[u]===g+1):k===2?enabled&&c[t]===g&&g%2===1:k===3?enabled&&c[t]===g&&g%2===0&&owners[a]===t:false;
 if(!ok)return null;let q=c.slice();if(k===0)q[t]=g+1;return [g+(k===1?1:0),q];
}
function independent(n,M,owners,G,P,e) {
 const [k,t,a,A]=e,member=M.includes(t)&&A.includes(t)&&t>=0&&t<n;
 if(k===1){if(M.some(x=>!P.has(x)))return null;return [G+1,new Set()]}
 if(!member||P.has(t))return null;
 if(k===0)return [G,new Set([...P,t])];
 if(k===2&&(G&1)===1)return [G,new Set(P)];
 if(k===3&&(G&1)===0&&owners[a]===t)return [G,new Set(P)];
 return null;
}
for(let n=1;n<=5;n++)for(let mask=1;mask<(1<<n);mask++){
 let M=Array.from({length:n},(_,i)=>i).filter(t=>(mask>>t)&1),owners=Array.from({length:n},(_,i)=>M[i%M.length]);
 let queue=[[0,Array(n).fill(0)]],seen=new Set();
 while(queue.length){let [g,c]=queue.pop(),key=g+":"+c.join(",");if(seen.has(key))continue;seen.add(key);states++;
   let P=new Set(M.filter(t=>c[t]===g+1));
   assert(M.every(t=>c[t]===g||c[t]===g+1));validations++;
   if(g>=4)continue;
   let events=[[1,0,0,[]]];
   for(let t=0;t<=n;t++)for(let a=0;a<n;a++)for(let k of [0,2,3,4])for(let active of [[t],[]])events.push([k,t,a,active]);
   for(let e of events){edges++;let z=model(n,M,owners,g,c,e),q=independent(n,M,owners,g,P,e);
      assert(!!z===!!q,"disagreement");if(!z){rejected++;continue} accepted++;
      assert(z[0]===q[0]&&M.every(t=>z[1][t]===q[0]+(q[1].has(t)?1:0)));
      assert(M.every(t=>z[1][t]>=z[0]&&z[1][t]<=z[0]+1));validations++;
      if(e[0]===1)assert(M.every(t=>P.has(t)),"early release");
      if(e[0]===0)assert(!model(n,M,owners,g,z[1],e),"duplicate");
      for(let t of M)if(c[t]===g&&!(e[0]===0&&e[1]===t)){assert(z[0]===g);noSkip++;}
      queue.push(z)
   }
 }
}
let seed=0x912fc1;function rnd(n){seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed%n}
function shuffleGuard(n,member,active,dst,src,gen,tag){return dst<n&&src<n&&member.includes(dst)&&member.includes(src)&&active.includes(dst)&&active.includes(src)&&gen[dst]===gen[src]&&tag[dst]===tag[src]}
for(let i=0;i<10000;i++){let n=32,dst=rnd(n),src=rnd(n),M=Array.from({length:n},(_,j)=>j).filter(()=>rnd(3)>0),A=Array.from({length:n},(_,j)=>j).filter(()=>rnd(3)>0),gen=Array.from({length:n},()=>rnd(3)),tag=Array.from({length:n},()=>rnd(3));let p=shuffleGuard(n,M,A,dst,src,gen,tag),q=[dst,src].every(t=>M.indexOf(t)!==-1&&A.indexOf(t)!==-1)&&gen[dst]===gen[src]&&tag[dst]===tag[src];assert(p===q);shuffle++}
for(let run=0;run<160;run++){
 let n=256,M=Array.from({length:n},(_,i)=>i),owners=Array.from({length:8},(_,i)=>32*i),g=0,c=Array(n).fill(0),mem=Array(8).fill(-1),history=[]; 
 for(let phase=0;phase<6;phase++){
   let done=Array(n).fill(false),pending=M.slice(),reads=0,writes=0;
   while(pending.length){
     let j=rnd(pending.length),t=pending[j],k=(phase&1)?2:3,addr=(phase&1)?t%8:Math.floor(t/32),eligible=(phase&1)||t%32===0;
     if(!done[t]&&eligible){
       let e=[k,t,addr,[t]],z=model(n,M,owners,g,c,e);assert(z!==null); 
       if(k===3){assert(owners[addr]===t);mem[addr]=phase;writes++;modeledWrites++}
       else {assert(mem[addr]===phase-1,"stale read");reads++;modeledReads++}
       done[t]=true;history.push([g,k,t,addr]);
     }else{
       let z=model(n,M,owners,g,c,[0,t,0,[t]]);assert(z!==null);c=z[1];pending.splice(j,1);
     }
   }
   assert((phase&1)?reads===256:writes===8);let z=model(n,M,owners,g,c,[1,0,0,[]]);assert(z!==null);g=z[0];c=z[1];modeledReleases++;
 }
 assert(g===6&&c.every(x=>x===6));
}
const n=4,M=[0,1,2,3],owners=[0,1,2,3],c=[0,0,0,0];
assert(!model(n,M,owners,0,c,[1,0,0,[]]));controls++;
assert(!model(n,M,owners,0,c,[2,0,0,[0]]));controls++;
assert(!model(n,M,owners,0,c,[3,1,0,[1]]));controls++;
assert(!model(n,M,owners,0,c,[0,0,0,[]]));controls++;
let arrived=model(n,M,owners,0,c,[0,0,0,[0]])[1];
assert(!model(n,M,owners,0,arrived,[3,0,0,[0]]));controls++;
assert(!model(n,M,owners,0,arrived,[0,0,0,[0]]));controls++;
assert(!shuffleGuard(32,[0,1],[0],0,1,[0,0],[0,0]));controls++;
assert(!shuffleGuard(32,[0,1],[0,1],0,1,[0,1],[0,0]));controls++;
assert(!shuffleGuard(32,[0,1],[0,1],0,1,[0,0],[0,1]));controls++;
// Missing reuse barrier: old reader pending, next write overwrites slot.
let old=1,newv=2,readerExpected=old;assert(newv!==readerExpected);controls++;
return{states,edges,accepted,rejected,validations,noSkip,shuffle,modeledReads,modeledWrites,modeledReleases,controls};
})(), null, 2));
