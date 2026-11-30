const {execFileSync}=require('child_process');const M={dfw:'us-central-1',iad:'us-east-1',sjc:'us-west-1'};const START=Math.floor(Date.now()/1000)+(+process.argv[2]||200);
const BS=Object.entries(M).map(([m,l])=>`g-kafka-${m}-p-${l}-0.instances.datum.internal:9092`).join(',');
for(const [m,l] of Object.entries(M)){const K='/opt/kafka/bin';const s=`set -e; B=${BS}; now(){ date +%s; }
${m==='dfw'?`sleep $(( ${START}-60-$(now) )) || true; ${K}/kafka-topics.sh --bootstrap-server $B --create --if-not-exists --topic shareq --partitions 1 --replication-factor 3; ${K}/kafka-topics.sh --bootstrap-server $B --describe --topic shareq`:''}
sleep $(( ${START}-$(now) )) || true; echo "START $(now)"
${m==='dfw'?`(sleep 20; seq 1 900 | ${K}/kafka-console-producer.sh --bootstrap-server $B --topic shareq; echo "PRODUCED 900 $(now)") &`:''}
${K}/kafka-console-share-consumer.sh --bootstrap-server $B --topic shareq --group sg --timeout-ms 45000 > /tmp/got 2>/tmp/err || true
echo "COUNT ${m} $(wc -l </tmp/got) first=$(head -1 /tmp/got) last=$(tail -1 /tmp/got)"; tail -3 /tmp/err; sleep 86400`;
 execFileSync('datumctl',['apply','--project',process.env.DATUM_PROJECT,'-f','-'],{input:JSON.stringify({apiVersion:'compute.datumapis.com/v1alpha',kind:'Workload',metadata:{name:'g-kshare-'+m},spec:{placements:[{name:'p',locations:[{name:l}],scaleSettings:{minReplicas:1}}],template:{spec:{networkInterfaces:[{network:{name:'default'}}],runtime:{class:'general-purpose',resources:{instanceType:'datumcloud/d1-standard-2'},sandbox:{containers:[{name:'k',image:'docker.io/apache/kafka:4.4.0',command:['sh','-c'],args:[s]}]}}}}}}),stdio:['pipe','inherit','inherit']})}
console.log('START',START);
