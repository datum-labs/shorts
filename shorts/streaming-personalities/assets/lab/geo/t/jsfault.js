const {connect,StringCodec}=L.nats,sc=StringCodec();const nc=await connect({servers:L.H[L.ME][A.kind]+':4222'});const jsm=await nc.jetstreamManager(),js=nc.jetstream();const out={};
const tr=async(k,f)=>{const t=L.now();try{out[k]=await f()}catch(e){out[k]='ERR '+(e.message||e)}out[k+'_ms']=+(L.now()-t).toFixed(1)};
await tr('ordInfo',async()=>(await jsm.streams.info('ORD')).state.messages);
await tr('mirrorInfo',async()=>(await jsm.streams.info('ORD_SJC')).state.messages);
await tr('mirrorRead',async()=>{const m=await jsm.streams.getMessage('ORD_SJC',{seq:5});return sc.decode(m.data)});
await tr('pubOrd',async()=>(await js.publish('ord.x',sc.encode('during-outage'),{timeout:4000})).seq);
await tr('createNew',async()=>(await jsm.streams.add({name:'NEW_'+L.ME+Date.now()%1000,subjects:['new.'+Date.now()],placement:{cluster:L.ME}})).config.name);
await tr('meta',async()=>{const j=await (await fetch(`http://${L.H[L.ME].nats}:8222/jsz`)).json();return {leader:j.meta_cluster.leader,size:j.meta_cluster.cluster_size}});
await nc.close();return out;
