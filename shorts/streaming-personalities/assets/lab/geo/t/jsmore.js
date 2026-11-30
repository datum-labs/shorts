const {connect,StringCodec}=L.nats,sc=StringCodec();const nc=await connect({servers:L.H[L.ME][A.kind]+':4222'});const jsm=await nc.jetstreamManager(),js=nc.jetstream();
for(let i=0;i<20;i++)await js.publish('ord.x',sc.encode('more'+i));await L.sleep(30000);const o={};
for(const s of ['ORD','ORD_SJC','ORD_IAD']){const i=await jsm.streams.info(s);o[s]={last:i.state.last_seq,msgs:i.state.messages,lag:i.mirror&&i.mirror.lag,active_ms:i.mirror&&Math.round(i.mirror.active/1e6),err:i.mirror&&i.mirror.error}}
await nc.close();return o;
