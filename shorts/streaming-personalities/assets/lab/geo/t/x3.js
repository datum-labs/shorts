const {connect,StringCodec}=L.nats,sc=StringCodec();const nc=await connect({servers:L.H[L.ME].natsx+':4222'});const jsm=await nc.jetstreamManager(),js=nc.jetstream();
if(A.pub)for(let i=0;i<A.pub;i++)await js.publish('x3.r',sc.encode('r'+i));
const i=await jsm.streams.info('X3');const o={msgs:i.state.messages,first:i.state.first_seq,last:i.state.last_seq,leader:i.cluster.leader,replicas:(i.cluster.replicas||[]).map(r=>r.name+(r.current?':current':':behind')+(r.offline?':offline':'')+':lag'+(r.lag||0))};
try{const m=await jsm.streams.getMessage('X3',{seq:i.state.first_seq});o.firstBody=sc.decode(m.data)}catch(e){o.firstBody='ERR '+e.message}await nc.close();return o;
