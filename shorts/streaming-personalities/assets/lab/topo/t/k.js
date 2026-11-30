// A:{brokers:[...], op, ...}
const {Kafka,logLevel}=L.kafkajs;const k=new Kafka({clientId:'topo',brokers:A.brokers,logLevel:logLevel.NOTHING,retry:{retries:3}});const ad=k.admin();await ad.connect();const out={};
if(A.op==='setup'){for(const t of A.topics){try{await ad.deleteTopics({topics:[t.topic]});await L.sleep(2000)}catch{}
  await ad.createTopics({topics:[{topic:t.topic,replicaAssignment:t.assign.map((r,p)=>({partition:p,replicas:r})),configEntries:[{name:'min.insync.replicas',value:String(t.minisr||2)}]}],waitForLeaders:true})}}
if(A.op==='cluster'){const c=await ad.describeCluster();out.brokers=c.brokers.map(b=>b.nodeId+'@'+b.host.split('-')[2]);out.controller=c.controller}
for(const t of (A.meta||[])){const md=await ad.fetchTopicMetadata({topics:[t]});out['meta_'+t]=md.topics[0].partitions.map(p=>({p:p.partitionId,leader:p.leader,replicas:p.replicas,isr:p.isr}))}
if(A.op==='produce'){const pr=k.producer();await pr.connect();for(const t of A.topics){const lat=[];for(let i=0;i<A.n;i++){const s=L.now();await pr.send({topic:t,acks:-1,messages:[{partition:0,value:JSON.stringify({t:Date.now(),i})}]});lat.push(L.now()-s)}out['ackAll_'+t]=L.stats(lat)}await pr.disconnect()}
if(A.op==='run'){// continuous acks=all produce for A.sec; record per-second throughput and stalls
  const pr=k.producer();await pr.connect();const end=Date.now()+A.sec*1000;const per={};let ok=0,fail=0,maxGap=0,last=Date.now();
  while(Date.now()<end){const s=Date.now();try{await pr.send({topic:A.topic,acks:-1,timeout:60000,messages:[{partition:0,value:String(s)}]});ok++;const sec=Math.floor((Date.now()-A.t0)/1000);per[sec]=(per[sec]||0)+1;maxGap=Math.max(maxGap,Date.now()-last);last=Date.now()}catch(e){fail++}}
  await pr.disconnect();Object.assign(out,{ok,fail,maxAckGapMs:maxGap,perSec:per})}
if(A.op==='offsets')for(const t of A.topics){try{out['off_'+t]=(await ad.fetchTopicOffsets(t)).map(o=>o.partition+':'+o.high).join(' ')}catch(e){out['off_'+t]='ERR '+e.message}}
if(A.op==='groups'){for(const g of A.groups){try{out['grp_'+g]=(await ad.fetchOffsets({groupId:g,topics:A.topics})).map(t=>t.topic+'='+t.partitions.map(p=>p.offset).join(','))}catch(e){out['grp_'+g]='ERR '+e.message}}out.topics=(await ad.listTopics()).filter(t=>!t.startsWith('__'))}
if(A.op==='consume'){const c=k.consumer({groupId:A.group});await c.connect();await c.subscribe({topic:A.topic,fromBeginning:true});let n=0;c.run({eachMessage:async()=>{n++}});const end=Date.now()+A.sec*1000;while(Date.now()<end&&n<A.max)await L.sleep(100);await c.disconnect();out.consumed=n}
await ad.disconnect();return out;
