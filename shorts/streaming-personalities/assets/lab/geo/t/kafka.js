const {Kafka,logLevel}=L.kafkajs;const B=['dfw','iad','sjc'].map(m=>L.H[m].kafka+':9092');
const k=new Kafka({clientId:'lab-'+L.ME,brokers:[L.H[L.ME].kafka+':9092'],logLevel:logLevel.NOTHING});const ad=k.admin();await ad.connect();const out={};
const ids={1:'dfw',2:'iad',3:'sjc'};
if(A.op==='setup'){try{await ad.deleteTopics({topics:[A.topic]});await L.sleep(3000)}catch{}
  await ad.createTopics({topics:[{topic:A.topic,numPartitions:A.p,replicationFactor:A.rf,configEntries:[{name:'min.insync.replicas',value:String(A.minisr||1)}]}],waitForLeaders:true})}
const md=await ad.fetchTopicMetadata({topics:[A.topic]});const parts=md.topics[0].partitions.map(p=>({p:p.partitionId,leader:ids[p.leader],isr:p.isr.map(i=>ids[i])}));out.parts=parts;
if(A.op==='produce'){const pr=k.producer({allowAutoTopicCreation:false});await pr.connect();
  for(const acks of [1,-1]){out['acks'+acks]={};for(const lm of ['dfw','iad','sjc']){const p=parts.find(x=>x.leader===lm);if(!p)continue;const lat=[];
    for(let i=0;i<A.n;i++){const t=L.now();await pr.send({topic:A.topic,acks,messages:[{partition:p.p,value:'x'.repeat(100)}]});lat.push(L.now()-t)}out['acks'+acks]['leader_'+lm]=L.stats(lat).p50}}
  await pr.disconnect()}
if(A.op==='e2e'){// produce to partition led by A.leader; consume same partition with/without rackId; measure send->receive
  const p=parts.find(x=>x.leader===A.leader).p;const pr=k.producer();await pr.connect();
  for(const rack of [null,L.ME]){const c=k.consumer({groupId:'e2e-'+L.ME+'-'+rack+'-'+Date.now(),...(rack?{rackId:rack}:{}),maxWaitTimeInMs:500});await c.connect();await c.subscribe({topic:A.topic,fromBeginning:false});
    const sent={},lat=[];let ready=false;c.run({eachMessage:async({message:m})=>{const s=sent[m.value.toString()];if(s)lat.push(L.now()-s)}});
    await L.sleep(8000);for(let i=0;i<A.n;i++){const id=rack+':'+i;sent[id]=L.now();await pr.send({topic:A.topic,acks:-1,messages:[{partition:p,value:id}]});await L.sleep(100)}
    await L.sleep(3000);await c.disconnect();out['rack_'+rack]=L.stats(lat)}await pr.disconnect()}
if(A.op==='offsets')out.offsets=(await ad.fetchTopicOffsets(A.topic)).map(o=>o.high+'/'+o.low).join(' ');
await ad.disconnect();return out;
