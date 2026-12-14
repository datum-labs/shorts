// Geo pub/sub lab generator. Usage: node lab.cjs deploy|destroy [filter]
const {execFileSync}=require('child_process'),fs=require('fs'),z=require('zlib');
const P=['--project',process.env.DATUM_PROJECT];
const M={dfw:'us-central-1',iad:'us-east-1',sjc:'us-west-1'};
const host=(wl,m)=>`${wl}-p-${M[m]}-0.instances.datum.internal`;
const KAFKA=['dfw','iad','sjc'],LOOKUP=['dfw','sjc'],S2=['dfw','iad','sjc'];
const H={};for(const m in M){H[m]={nats:host('g-nats-'+m,m),natsx:host('g-natsx-'+m,m),nsq:host('g-nsq-'+m,m),cli:host('g-cli-'+m,m)};if(KAFKA.includes(m))H[m].kafka=host('g-kafka-'+m,m);if(S2.includes(m))H[m].s2=host('g-s2-'+m,m)}
const env=o=>Object.entries(o).map(([name,value])=>({name,value:String(value)}));
const sh=(name,image,script,extra={})=>({name,image,command:['sh','-ec'],args:[script],...extra});
function workload(name,m,containers,volumes=[]){return {apiVersion:'compute.datumapis.com/v1alpha',kind:'Workload',metadata:{name,labels:{lab:'geo'}},spec:{placements:[{name:'p',locations:[{name:M[m]}],scaleSettings:{minReplicas:1}}],template:{metadata:{labels:{lab:'geo'}},spec:{volumes,networkInterfaces:[{network:{name:'default'}}],runtime:{class:'general-purpose',resources:{instanceType:'datumcloud/d1-standard-2'},sandbox:{containers}}}}}}}
const W=[];
for(const m in M){
  // NATS: one single-node cluster per metro, joined into a supercluster by gateways. JetStream on. Websocket for ALB tests.
  const gws=Object.keys(M).map(o=>`{name:${o},urls:["nats://${H[o].nats}:7222"]}`).join(',');
  const conf=`server_name: nats-${m}
listen: "[::]:4222"
http: "[::]:8222"
jetstream { store_dir: /data/js, max_mem: 256M, max_file: 2G }
cluster { name: ${m}, listen: "[::]:6222", routes: ["nats://${H[m].nats}:6222"] }
gateway { name: ${m}, listen: "[::]:7222", advertise: "${H[m].nats}:7222", gateways: [${gws}] }
websocket { listen: "[::]:8080", no_tls: true, compression: false }
leafnodes { listen: "[::]:7422" }
accounts { SYS: { users: [{user: sys, password: sys}] }, APP: { jetstream: enabled, users: [{user: app, password: app}] } }
system_account: SYS
no_auth_user: app
`.replace(', no_auth_user: ""','');
  W.push(workload('g-nats-'+m,m,[sh('nats','docker.io/library/nats:2.15.3-alpine',`mkdir -p /data/js; cat >/tmp/n.conf <<'C'\n${conf}C\nexec nats-server -c /tmp/n.conf`)]));
  // NATS stretched: ONE cluster "x" spanning all metros via routes (the pattern NATS docs warn against).
  H[m].natsx=host('g-natsx-'+m,m);
  W.push(workload('g-natsx-'+m,m,[sh('nats','docker.io/library/nats:2.15.3-alpine',`mkdir -p /data/js; cat >/tmp/n.conf <<'C'\nserver_name: x-${m}\nlisten: "[::]:4222"\nhttp: "[::]:8222"\njetstream { store_dir: /data/js, max_mem: 256M, max_file: 2G }\ncluster { name: x, listen: "[::]:6222", routes: [${Object.keys(M).map(o=>'"nats://'+host('g-natsx-'+o,o)+':6222"').join(',')}] }\nC\nexec nats-server -c /tmp/n.conf`)]));
  // NSQ: nsqd in every metro; nsqlookupd in dfw+fra.
  const cs=[{name:'nsqd',image:'docker.io/nsqio/nsq:v1.3.0',command:['/nsqd'],args:['--tcp-address=[::]:4150','--http-address=[::]:4151','--broadcast-address='+H[m].nsq,'--data-path=/tmp',...LOOKUP.map(l=>'--lookupd-tcp-address='+H[l].nsq+':4160')]}];
  if(LOOKUP.includes(m))cs.push({name:'lookupd',image:'docker.io/nsqio/nsq:v1.3.0',command:['/nsqlookupd'],args:['--tcp-address=[::]:4160','--http-address=[::]:4161','--broadcast-address='+H[m].nsq]});
  W.push(workload('g-nsq-'+m,m,cs));
  // Kafka: combined broker/controller in 3 US metros, rack = metro, follower fetching enabled.
  if(KAFKA.includes(m)){const id=KAFKA.indexOf(m)+1;W.push(workload('g-kafka-'+m,m,[{name:'kafka',image:'docker.io/apache/kafka:4.4.0',env:env({CLUSTER_ID:'R2VvTGFiS2Fma2FDbHVzdA',KAFKA_NODE_ID:id,KAFKA_PROCESS_ROLES:'broker,controller',
    KAFKA_LISTENERS:'PLAINTEXT://[::]:9092,CONTROLLER://[::]:9093,EXTERNAL://[::]:9094',KAFKA_ADVERTISED_LISTENERS:`PLAINTEXT://${H[m].kafka}:9092,CONTROLLER://${H[m].kafka}:9093,EXTERNAL://${M[m]}.${process.env.NLB||'pending'}.datumproxy.net:443`,
    KAFKA_CONTROLLER_QUORUM_VOTERS:KAFKA.map((k,i)=>`${i+1}@${H[k].kafka}:9093`).join(','),KAFKA_CONTROLLER_LISTENER_NAMES:'CONTROLLER',KAFKA_LISTENER_SECURITY_PROTOCOL_MAP:'CONTROLLER:PLAINTEXT,PLAINTEXT:PLAINTEXT,EXTERNAL:PLAINTEXT',KAFKA_INTER_BROKER_LISTENER_NAME:'PLAINTEXT',
    KAFKA_BROKER_RACK:m,KAFKA_REPLICA_SELECTOR_CLASS:'org.apache.kafka.common.replica.RackAwareReplicaSelector',KAFKA_OFFSETS_TOPIC_REPLICATION_FACTOR:3,KAFKA_TRANSACTION_STATE_LOG_REPLICATION_FACTOR:3,KAFKA_TRANSACTION_STATE_LOG_MIN_ISR:2,KAFKA_SHARE_COORDINATOR_STATE_TOPIC_REPLICATION_FACTOR:3,KAFKA_SHARE_COORDINATOR_STATE_TOPIC_MIN_ISR:2,
    KAFKA_HEAP_OPTS:'-Xmx640m -Xms256m',KAFKA_LOG_CLEANER_DEDUPE_BUFFER_SIZE:8388608,KAFKA_GROUP_INITIAL_REBALANCE_DELAY_MS:0})}]))}
  // S2 Lite: local rclone S3 + three writers: remote store (dfw), local store, and local WAL + remote store.
  if(S2.includes(m)){const s3=(h)=>env({AWS_ACCESS_KEY_ID:'labkey',AWS_SECRET_ACCESS_KEY:'labsecret',AWS_ENDPOINT_URL_S3:`http://${h}:9000`,AWS_REGION:'us-east-1',AWS_ALLOW_HTTP:'true'});
    const lite=(name,port,args,e)=>({name,image:'ghcr.io/s2-streamstore/s2:latest',args:['lite','--port',String(port),...args],env:e});
    const c=[sh('s3','docker.io/rclone/rclone:1.76.0','mkdir -p /data/lab; exec rclone serve s3 /data --addr "[::]:9000" --auth-key labkey,labsecret'),
      lite('remote',8081,['--bucket','lab','--path','remote-'+m],s3(H.dfw.s2)),
      lite('local',8082,['--bucket','lab','--path','local-'+m],s3(H[m].s2))];
    if(m!=='dfw')c.push(lite('split',8083,['--bucket','lab','--path','split-'+m,'--wal-bucket','lab'],[...s3(H.dfw.s2),...env({S2LITE_WAL_AWS_ENDPOINT_URL_S3:`http://${H[m].s2}:9000`})]));
    W.push(workload('g-s2-'+m,m,c))}
  W.push(workload('g-cli-'+m,m,[sh('cli','docker.io/library/node:22-alpine','cat >/tmp/agent.js <<\'A\'\n'+fs.readFileSync(__dirname+'/agent.js','utf8')+'A\nexec node /tmp/agent.js',{env:env({TOKEN:fs.readFileSync(__dirname+'/.token','utf8').trim(),METRO:m,HOSTS:JSON.stringify(H),NODE_NO_WARNINGS:1})})]));
}

// Edge tier: ONE workload, one placement, all three metros, behind an anycast ALB. nsqd for HTTP ingest + NATS leaf (websocket) to the local supercluster member.
{const loc2m=Object.fromEntries(Object.entries(M).map(([m,l])=>[l,m]));
 const pick='m=$(hostname | sed -E "s/^g-edge-e-(.*)-[0-9]+$/\\1/"); case $m in '+Object.entries(M).map(([k,l])=>`${l}) N=${H[k].nats};;`).join(' ')+' esac;';
 W.push({apiVersion:'compute.datumapis.com/v1alpha',kind:'Workload',metadata:{name:'g-edge'},spec:{placements:[{name:'e',locations:Object.values(M).map(name=>({name})),scaleSettings:{minReplicas:1}}],template:{spec:{networkInterfaces:[{network:{name:'default'}}],runtime:{class:'general-purpose',resources:{instanceType:'datumcloud/d1-standard-2'},sandbox:{containers:[
  sh('nsqd','docker.io/nsqio/nsq:v1.3.0','exec /nsqd --tcp-address="[::]:4150" --http-address="[::]:4151" --data-path=/tmp --broadcast-address=$(hostname).instances.datum.internal '+LOOKUP.map(l=>'--lookupd-tcp-address='+H[l].nsq+':4160').join(' ')),
  sh('leaf','docker.io/library/nats:2.15.3-alpine',pick+'cat >/tmp/l.conf <<C\nserver_name: leaf-$(hostname)\nlisten: "[::]:4222"\nhttp: "[::]:8222"\nwebsocket { listen: "[::]:8080", no_tls: true, compression: false }\nleafnodes { remotes: [ { url: "nats://app:app@$N:7422" } ] }\nC\nexec nats-server -c /tmp/l.conf')]}}}}}})}
const [cmd,filter='']=process.argv.slice(2),sel=W.filter(w=>w.metadata.name.includes(filter));
if(cmd==='hosts'){console.log(JSON.stringify(H,null,1));return}
if(cmd==='print'){console.log(JSON.stringify(sel,null,1));return}
if(cmd==='deploy'){
  if(0)try{execFileSync('datumctl',['get','configmap','g-runner',...P],{stdio:'ignore'})}catch{execFileSync('datumctl',['create',...P,'-f','-'],{input:JSON.stringify({apiVersion:'v1',kind:'ConfigMap',metadata:{name:'g-runner'},data:{b:z.gzipSync(fs.readFileSync(__dirname+'/runner.cjs'),{level:9}).toString('base64')}}),stdio:['pipe','inherit','inherit']})}
  for(const w of sel)execFileSync('datumctl',['apply',...P,'-f','-'],{input:JSON.stringify(w),stdio:['pipe','inherit','inherit']})}
if(cmd==='destroy')for(const w of sel)execFileSync('datumctl',['delete','workload',w.metadata.name,...P,'--wait=false'],{stdio:'inherit'});
