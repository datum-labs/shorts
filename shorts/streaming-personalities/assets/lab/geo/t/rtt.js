const net=require('net');const out={};
const ports={nats:4222,natsx:4222,nsq:4150,kafka:9092,s2:9000,cli:8000};
for(const m in L.H)for(const svc in L.H[m]){const a=[];
 for(let i=0;i<8;i++){const t=L.now();await new Promise(res=>{const s=net.connect({host:L.H[m][svc],port:ports[svc]},()=>{a.push(L.now()-t);s.destroy();res()});s.on('error',e=>{a.push('ERR '+e.code);res()})})}
 out[m+'/'+svc]=a.some(x=>typeof x==='string')?a.filter(x=>typeof x==='string')[0]:L.stats(a.slice(2)).p50}
return out;
