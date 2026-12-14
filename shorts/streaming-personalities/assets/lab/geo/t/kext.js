const {Kafka,logLevel}=L.kafkajs;const out={};const dns=require('dns').promises;
for(const l of ['us-central-1','us-east-1','us-west-1'])try{out['dns_'+l]=(await dns.lookup(l+'.<nlb-label>.datumproxy.net',{all:true})).map(a=>a.address)}catch(e){out['dns_'+l]=String(e.code)}
const k=new Kafka({clientId:'ext',brokers:[A.boot],logLevel:logLevel.NOTHING,connectionTimeout:5000,requestTimeout:10000,retry:{retries:2}});
try{const ad=k.admin();await ad.connect();const c=await ad.describeCluster();out.brokers=c.brokers.map(b=>b.host+':'+b.port);await ad.disconnect();
 const pr=k.producer();await pr.connect();const lat=[];for(let p=0;p<6;p++){const t=L.now();await pr.send({topic:'geo',acks:-1,messages:[{partition:p,value:'ext-'+L.ME}]});lat.push(+(L.now()-t).toFixed(1))}out.perPartitionAcksAllMs=lat;await pr.disconnect()}catch(e){out.err=String(e.message||e)}
return out;
