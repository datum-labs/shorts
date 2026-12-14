const lookups=['dfw','sjc'].map(m=>L.H[m].nsq+':4161');const out={};
const mpub=async(host,topic,n,tag)=>{const b=[...Array(n)].map((_,i)=>JSON.stringify({o:L.ME,i,t:Date.now(),tag})).join('\n');const r=await fetch(`http://${host}:4151/mpub?topic=${topic}`,{method:'POST',body:b});return r.status};
if(A.op==='pub'){await L.sleep((A.delay||0)*1000);out.status=await mpub(L.H[L.ME].nsq,A.topic,A.n,A.tag)}
if(A.op==='preload'){for(const m of ['dfw','iad','sjc'])out[m]=await mpub(L.H[m].nsq,A.topic,A.n,'pre')}
if(A.op==='sub'){const r=new L.nsq.Reader(A.topic,A.chan,{lookupdHTTPAddresses:lookups,maxInFlight:A.mif,lookupdPollInterval:5});
  const by={},lat={};let first=null,last=null,c=0;r.on('message',m=>{const d=JSON.parse(m.body.toString());by[d.o]=(by[d.o]||0)+1;(lat[d.o]=lat[d.o]||[]).push(Date.now()-d.t);c++;last=L.now();first=first||last;if(A.work)setTimeout(()=>m.finish(),A.work);else m.finish()});
  r.on('error',e=>out.err=String(e));r.connect();const t0=L.now();
  if(A.until){while(c<A.until&&L.now()-t0<A.dur*1000)await L.sleep(50)}else await L.sleep(A.dur*1000);
  r.close();out.got=c;out.byOrigin=by;out.latByOrigin=Object.fromEntries(Object.entries(lat).map(([k,v])=>[k,L.stats(v).p50]));out.drainSec=first&&+((last-t0)/1000).toFixed(2)}
if(A.op==='stats'){for(const m of ['dfw','iad','sjc']){const s=await (await fetch(`http://${L.H[m].nsq}:4151/stats?format=json&topic=${A.topic}`)).json();const t=(s.topics||[])[0];out[m]=t?{depth:t.depth,chans:t.channels.map(c=>({c:c.channel_name,depth:c.depth,inflight:c.in_flight_count,clients:c.clients.length}))}:null}}
return out;
