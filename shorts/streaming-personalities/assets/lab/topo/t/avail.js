const {connect,StringCodec}=L.nats,sc=StringCodec();const nc=await connect({servers:A.servers});const jsm=await nc.jetstreamManager(),js=nc.jetstream();const out={};
for(const [n,subj] of A.streams){const o={};try{const i=await jsm.streams.info(n);o.msgs=i.state.messages;o.leader=i.cluster.leader}catch(e){o.info='ERR '+e.message}
 const t=L.now();try{o.pubSeq=(await js.publish(subj,sc.encode('after-loss'),{timeout:4000})).seq;o.pubMs=+(L.now()-t).toFixed(1)}catch(e){o.pub='ERR '+e.message}out[n]=o}
try{const j=await (await fetch(`http://${A.mon}:8222/jsz`)).json();out.meta={leader:j.meta_cluster.leader,size:j.meta_cluster.cluster_size}}catch(e){out.meta=String(e)}
await nc.close();return out;
