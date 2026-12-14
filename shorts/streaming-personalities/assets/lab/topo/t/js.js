// A:{servers:[...], op, ...}
const {connect,StringCodec}=L.nats,sc=StringCodec();const nc=await connect({servers:A.servers,timeout:5000});const jsm=await nc.jetstreamManager(),js=nc.jetstream();const out={};
const info=async n=>{try{const i=await jsm.streams.info(n);return {msgs:i.state.messages,last:i.state.last_seq,leader:i.cluster&&i.cluster.leader,replicas:[(i.cluster&&i.cluster.leader)+'*',...((i.cluster&&i.cluster.replicas)||[]).map(r=>r.name+(r.current?'':':behind')+(r.offline?':OFF':''))],mirrorLag:i.mirror&&i.mirror.lag}}catch(e){return 'ERR '+e.message}};
if(A.op==='setup')for(const s of A.streams){try{await jsm.streams.delete(s.name)}catch{}
  for(let tries=0;tries<(s.want?25:1);tries++){const cfg={name:s.name,num_replicas:s.r||1,storage:'file',...(s.subjects?{subjects:s.subjects}:{}),...(s.cluster?{placement:{cluster:s.cluster}}:{}),...(s.tags?{placement:{tags:s.tags}}:{}),...(s.mirror?{mirror:{name:s.mirror}}:{})};
   const i=await jsm.streams.add(cfg);const peers=[i.cluster.leader,...(i.cluster.replicas||[]).map(r=>r.name)].sort();out[s.name]={peers,tries};
   if(!s.want||new Function('p',s.want)(peers))break;await jsm.streams.delete(s.name)}}
if(A.op==='pub'){const lat=[];for(let i=0;i<A.n;i++){const t=L.now();await js.publish(A.subj,sc.encode(JSON.stringify({t:Date.now(),i})));lat.push(L.now()-t)}out.seqAck=L.stats(lat);
  const t=L.now();await Promise.all(Array.from({length:A.n},(_,i)=>js.publish(A.subj,sc.encode('b'+i))));out.pipelinedPerSec=Math.round(A.n/((L.now()-t)/1000))}
if(A.op==='run'){// continuous pipelined publishing for A.sec; record last acked seq and failures/time
  let ok=0,fail=0,lastSeq=0,firstFail=null,lastFail=null;const end=Date.now()+A.sec*1000;const win=[];
  while(Date.now()<end){const batch=await Promise.allSettled(Array.from({length:A.batch||20},()=>js.publish(A.subj,sc.encode(String(Date.now())),{timeout:2000})));
   for(const r of batch){if(r.status==='fulfilled'){ok++;lastSeq=Math.max(lastSeq,r.value.seq)}else{fail++;firstFail=firstFail||Date.now();lastFail=Date.now()}}if(batch.some(r=>r.status==='rejected'))await L.sleep(200)}
  Object.assign(out,{ok,fail,lastAckedSeq:lastSeq,failWindowMs:firstFail&&lastFail-firstFail})}
if(A.op==='promote'){if(A.dropOrigin){const t0=L.now();try{await jsm.streams.delete(A.dropOrigin);out.dropOrigin={ms:+(L.now()-t0).toFixed(0)}}catch(e){out.dropOrigin='ERR '+e.message}}const i=await jsm.streams.info(A.name);const c={...i.config,subjects:A.subjects};delete c.mirror;const t=L.now();
  const r=await nc.request('$JS.API.STREAM.UPDATE.'+A.name,sc.encode(JSON.stringify(c)),{timeout:10000});const j=JSON.parse(sc.decode(r.data));out.promoted=j.error?('ERR '+j.error.description):{ms:+(L.now()-t).toFixed(0),subjects:j.config.subjects,mirror:j.config.mirror||null};
  try{out.pubAfter=(await js.publish(A.subjects[0].replace('>','x'),sc.encode('after-promote'))).seq}catch(e){out.pubAfter='ERR '+e.message}}
if(A.op==='mirrorlag'){// in mirror's metro: ordered consumer on mirror, measure now - body.t for new messages
  const oc=await js.consumers.get(A.name,{deliver_policy:'new'});const lat=[];const end=Date.now()+A.sec*1000;const it=await oc.consume();
  (async()=>{for await(const m of it){try{const d=JSON.parse(sc.decode(m.data));if(d.t)lat.push(Date.now()-d.t)}catch{}}})();
  while(Date.now()<end)await L.sleep(200);it.stop();out.mirrorVisibleMs=L.stats(lat)}
for(const n of (A.info||[]))out['info_'+n]=await info(n);
await nc.close();return out;
