// A:{kind,op,...}
const {connect,StringCodec,AckPolicy}=L.nats,sc=StringCodec();
const nc=await connect({servers:L.H[L.ME][A.kind]+':4222'});const jsm=await nc.jetstreamManager(),js=nc.jetstream();const out={};
if(A.op==='setup'){for(const s of A.streams){try{await jsm.streams.delete(s.name)}catch{}const t=L.now();
  const cfg={name:s.name,subjects:s.subjects||[],num_replicas:s.r||1,storage:'file'};if(s.cluster)cfg.placement={cluster:s.cluster};if(s.mirror){cfg.mirror={name:s.mirror};delete cfg.subjects}
  const i=await jsm.streams.add(cfg);out[s.name]={createMs:+(L.now()-t).toFixed(1),leader:i.cluster&&i.cluster.leader,replicas:(i.cluster.replicas||[]).map(r=>r.name)}}}
if(A.op==='pub'){const lat=[];for(let i=0;i<A.n;i++){const t=L.now();await js.publish(A.subj,sc.encode(L.ME+':'+i+':'+Date.now()));lat.push(L.now()-t)}
  const t=L.now();const ps=[];for(let i=0;i<A.n;i++)ps.push(js.publish(A.subj,sc.encode('b'+i)));await Promise.all(ps);
  out.seqAckMs=L.stats(lat);out.pipelinedMsgsPerSec=Math.round(A.n/((L.now()-t)/1000))}
if(A.op==='info'){for(const s of A.names){const i=await jsm.streams.info(s);out[s]={msgs:i.state.messages,leader:i.cluster.leader,mirrorLagMs:i.mirror&&i.mirror.active/1e6,mirrorLag:i.mirror&&i.mirror.lag}}}
if(A.op==='lag'){// publish to source on remote, poll local mirror until seen
  const lat=[];const m=await jsm.streams.info(A.mirror);let last=m.state.last_seq;
  for(let i=0;i<A.n;i++){const t=L.now();await js.publish(A.subj,sc.encode('lag'+i));let s;do{s=(await jsm.streams.info(A.mirror)).state.last_seq}while(s<=last&&L.now()-t<10000);last=s;lat.push(L.now()-t)}
  out.pubPlusMirrorVisibleMs=L.stats(lat)}
await nc.close();return out;
