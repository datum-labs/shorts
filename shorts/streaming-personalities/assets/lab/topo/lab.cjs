// Topology permutations lab. node lab.cjs deploy|destroy|hosts [filter]
const {execFileSync}=require('child_process');const P=['--project',process.env.DATUM_PROJECT];
const M={dfw:'us-central-1',iad:'us-east-1',sjc:'us-west-1'};const host=(w,m)=>`${w}-p-${M[m]}-0.instances.datum.internal`;
const env=o=>Object.entries(o).map(([name,value])=>({name,value:String(value)}));
const W=[];const wl=(name,m,containers,type='datumcloud-d1-micro-1')=>W.push({apiVersion:'compute.datumapis.com/v1alpha',kind:'Workload',metadata:{name},spec:{placements:[{name:'p',locations:[{name:M[m]}],scaleSettings:{minReplicas:1}}],template:{spec:{networkInterfaces:[{network:{name:'default'}}],runtime:{class:'general-purpose',resources:{instanceType:type},sandbox:{containers}}}}}});
const ACC='accounts { SYS: { users: [{user: sys, password: sys}] }, APP: { jetstream: enabled, users: [{user: app, password: app}] } }\nsystem_account: SYS\nno_auth_user: app';
const nats=(name,m,conf)=>wl(name,m,[{name:'nats',image:'docker.io/library/nats:2.15.3-alpine',command:['sh','-c'],args:[`mkdir -p /data/js; cat >/tmp/n.conf <<'C'\n${conf}\nC\nexec nats-server -c /tmp/n.conf`]}]);
const H={};
// A) Local-quorum clusters: 3 nodes per metro, gateways between metros.
const LC={};for(const m in M)LC[m]=[0,1,2].map(i=>host(`t-nl-${m}${i}`,m));
for(const m in M)for(let i=0;i<3;i++)nats(`t-nl-${m}${i}`,m,`server_name: nl-${m}${i}\nlisten: "[::]:4222"\nhttp: "[::]:8222"\njetstream { store_dir: /data/js, max_mem: 64M, max_file: 1G }
cluster { name: ${m}, listen: "[::]:6222", routes: [${LC[m].map(h=>`"nats://${h}:6222"`).join(',')}] }
gateway { name: ${m}, listen: "[::]:7222", gateways: [${Object.keys(M).map(o=>`{name:${o},urls:[${LC[o].map(h=>`"nats://${h}:7222"`).join(',')}]}`).join(',')}] }\n${ACC}`);
H.nl=LC;
// B) Stretched 5-node cluster: dfw x2, iad x2, sjc x1, tagged by metro.
const SY=[['dfw',0],['dfw',1],['iad',0],['iad',1],['sjc',0]].map(([m,i])=>({m,i,h:host(`t-ny-${m}${i}`,m)}));
for(const n of SY)nats(`t-ny-${n.m}${n.i}`,n.m,`server_name: ny-${n.m}${n.i}\nserver_tags: ["metro:${n.m}"]\nlisten: "[::]:4222"\nhttp: "[::]:8222"\njetstream { store_dir: /data/js, max_mem: 64M, max_file: 1G }
cluster { name: y, listen: "[::]:6222", routes: [${SY.map(x=>`"nats://${x.h}:6222"`).join(',')}] }\n${ACC}`);
H.ny=Object.fromEntries(SY.map(n=>[n.m+n.i,n.h]));
// C) Kafka: 3 combined nodes in DFW (local quorum) + 1 broker-only node in IAD (rack iad). Plus 1-node cluster in IAD fed by MirrorMaker 2.
const KD=[0,1,2].map(i=>host(`t-k-dfw${i}`,'dfw')),KI=host('t-k-iad3','iad'),KT=host('t-kmm-iad','iad');
const kenv=(id,h,roles,rack)=>env({CLUSTER_ID:'VG9wb0xhYkthZmthRGZ3MQ',KAFKA_NODE_ID:id,KAFKA_PROCESS_ROLES:roles,KAFKA_LISTENERS:roles.includes('controller')?'PLAINTEXT://[::]:9092,CONTROLLER://[::]:9093':'PLAINTEXT://[::]:9092',
 KAFKA_ADVERTISED_LISTENERS:`PLAINTEXT://${h}:9092`+(roles.includes('controller')?`,CONTROLLER://${h}:9093`:''),KAFKA_CONTROLLER_QUORUM_VOTERS:KD.map((x,i)=>`${i+1}@${x}:9093`).join(','),KAFKA_CONTROLLER_LISTENER_NAMES:'CONTROLLER',
 KAFKA_LISTENER_SECURITY_PROTOCOL_MAP:'CONTROLLER:PLAINTEXT,PLAINTEXT:PLAINTEXT',KAFKA_INTER_BROKER_LISTENER_NAME:'PLAINTEXT',KAFKA_BROKER_RACK:rack,KAFKA_OFFSETS_TOPIC_REPLICATION_FACTOR:3,KAFKA_TRANSACTION_STATE_LOG_REPLICATION_FACTOR:3,KAFKA_TRANSACTION_STATE_LOG_MIN_ISR:2,
 KAFKA_HEAP_OPTS:'-Xmx640m -Xms256m',KAFKA_LOG_CLEANER_DEDUPE_BUFFER_SIZE:8388608,KAFKA_GROUP_INITIAL_REBALANCE_DELAY_MS:0,KAFKA_AUTO_LEADER_REBALANCE_ENABLE:'true',KAFKA_LEADER_IMBALANCE_CHECK_INTERVAL_SECONDS:30});
for(let i=0;i<3;i++)wl(`t-k-dfw${i}`,'dfw',[{name:'kafka',image:'docker.io/apache/kafka:4.4.0',env:kenv(i+1,KD[i],'broker,controller','dfw')}],'datumcloud/d1-standard-2');
wl('t-k-iad3','iad',[{name:'kafka',image:'docker.io/apache/kafka:4.4.0',env:kenv(4,KI,'broker','iad')}],'datumcloud/d1-standard-2');
const mm2=`clusters = dfw, iad
dfw.bootstrap.servers = ${KD.map(h=>h+':9092').join(',')}
iad.bootstrap.servers = ${KT}:9092
dfw->iad.enabled = true
dfw->iad.topics = orders.*
replication.factor = 1
sync.group.offsets.enabled = true
sync.group.offsets.interval.seconds = 5
emit.checkpoints.interval.seconds = 5
offset.lag.max = 0
refresh.topics.interval.seconds = 10
checkpoints.topic.replication.factor = 1
heartbeats.topic.replication.factor = 1
offset-syncs.topic.replication.factor = 1
offset.storage.replication.factor = 1
config.storage.replication.factor = 1
status.storage.replication.factor = 1`;
wl('t-kmm-iad','iad',[{name:'kafka',image:'docker.io/apache/kafka:4.4.0',env:env({CLUSTER_ID:'VG9wb0xhYk1NMklhZFRndA',KAFKA_NODE_ID:1,KAFKA_PROCESS_ROLES:'broker,controller',KAFKA_LISTENERS:'PLAINTEXT://[::]:9092,CONTROLLER://[::]:9093',KAFKA_ADVERTISED_LISTENERS:`PLAINTEXT://${KT}:9092,CONTROLLER://${KT}:9093`,KAFKA_CONTROLLER_QUORUM_VOTERS:`1@${KT}:9093`,KAFKA_CONTROLLER_LISTENER_NAMES:'CONTROLLER',KAFKA_LISTENER_SECURITY_PROTOCOL_MAP:'CONTROLLER:PLAINTEXT,PLAINTEXT:PLAINTEXT',KAFKA_INTER_BROKER_LISTENER_NAME:'PLAINTEXT',KAFKA_OFFSETS_TOPIC_REPLICATION_FACTOR:1,KAFKA_TRANSACTION_STATE_LOG_REPLICATION_FACTOR:1,KAFKA_TRANSACTION_STATE_LOG_MIN_ISR:1,KAFKA_HEAP_OPTS:'-Xmx512m -Xms256m'})},
 {name:'mm2',image:'docker.io/apache/kafka:4.4.0',command:['sh','-c'],args:[`cat >/tmp/mm2.properties <<'C'\n${mm2}\nC\nsleep 60; export KAFKA_HEAP_OPTS="-Xmx512m"; exec /opt/kafka/bin/connect-mirror-maker.sh /tmp/mm2.properties`]}],'datumcloud/d1-standard-2');
H.kd=KD;H.ki=KI;H.kt=KT;
const [cmd,f='']=process.argv.slice(2),sel=W.filter(w=>w.metadata.name.includes(f));
if(cmd==='hosts')console.log(JSON.stringify(H));
if(cmd==='deploy')for(const w of sel)execFileSync('datumctl',['apply',...P,'-f','-'],{input:JSON.stringify(w),stdio:['pipe','inherit','inherit']});
if(cmd==='destroy')for(const w of sel)execFileSync('datumctl',['delete','workload',w.metadata.name,...P,'--wait=false'],{stdio:'inherit'});
console.error(sel.length+' workloads');
