const r=await (await fetch(`http://${L.H.dfw.nsq}:4161/lookup?topic=${A.topic}`)).json();return r.producers.map(p=>p.broadcast_address);
