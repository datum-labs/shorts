for(const m of ['dfw','iad','sjc']){await fetch(`http://${L.H[m].nsq}:4151/topic/create?topic=${A.topic}`,{method:'POST'});await fetch(`http://${L.H[m].nsq}:4151/channel/create?topic=${A.topic}&channel=work`,{method:'POST'})}
await L.sleep(2000);const r=await (await fetch(`http://${L.H.dfw.nsq}:4161/lookup?topic=${A.topic}`)).json();return r.producers.map(p=>p.broadcast_address.split('-')[2]);
