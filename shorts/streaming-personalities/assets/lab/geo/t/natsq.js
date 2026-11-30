// A: {kind:'nats'|'natsx', role:'sub'|'pub', dur, n, delay}
const {connect,StringCodec}=L.nats,sc=StringCodec();
const nc=await connect({servers:L.H[L.ME][A.kind]+':4222',name:'q-'+L.ME});
if(A.role==='sub'){let c=0;const s=nc.subscribe('work',{queue:'w',callback:(e,m)=>{c++;if(m.reply)m.respond(sc.encode(L.ME))}});
  await L.sleep(A.dur*1000);await nc.drain();return {got:c}}
await L.sleep((A.delay||8)*1000);
for(let i=0;i<A.n;i++)nc.publish('work',sc.encode(String(i)));await nc.flush();
const who={},lat=[];for(let i=0;i<60;i++){const t=L.now();try{const r=await nc.request('work',sc.encode('r'),{timeout:3000});const w=sc.decode(r.data);who[w]=(who[w]||0)+1;lat.push(L.now()-t)}catch(e){who.err=(who.err||0)+1}}
await nc.drain();return {published:A.n,requests:who,rtt:L.stats(lat)}
