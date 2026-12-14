const {connect,StringCodec}=L.nats,sc=StringCodec();const nc=await connect({servers:L.H[L.ME][A.kind]+':4222'});const jsm=await nc.jetstreamManager(),js=nc.jetstream();const out={};
for(const s of ['ORD','ORD_SJC','ORD_IAD']){try{const i=await jsm.streams.info(s);out[s]={first:i.state.first_seq,last:i.state.last_seq,msgs:i.state.messages,leader:i.cluster.leader,lag:i.mirror&&i.mirror.lag}}catch(e){out[s]='ERR '+e.message}}
if(A.pub){try{out.pub=(await js.publish('ord.x',sc.encode('after-restore'))).seq}catch(e){out.pub='ERR '+e.message};await L.sleep(3000);for(const s of ['ORD_SJC']){const i=await jsm.streams.info(s);out[s+'_after']={last:i.state.last_seq,msgs:i.state.messages,lag:i.mirror&&i.mirror.lag}}}
await nc.close();return out;
