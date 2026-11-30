// S2 data-model tour against a lite endpoint. node tour.cjs http://127.0.0.1:PORT
const U=process.argv[2]+'/v1',basin='tour-'+Date.now()%1e6,out=[];
const req=async(method,path,body,h={})=>{const r=await fetch(U+path,{method,headers:{'content-type':'application/json','s2-basin':basin,...h},body:body&&JSON.stringify(body)});const t=await r.text();let j;try{j=JSON.parse(t)}catch{j=t}return {s:r.status,j}};
const log=(k,v)=>{out.push([k,v]);console.log(k.padEnd(44),JSON.stringify(v).slice(0,260))};
const ap=(st,b)=>req('POST',`/streams/${encodeURIComponent(st)}/records`,b);
const rd=(st,q='seq_num=0')=>req('GET',`/streams/${encodeURIComponent(st)}/records?${q}`);
const cmd=(op,body)=>({headers:[['',op]],body});
(async()=>{
log('create basin (auto-create on append/read)',(await req('POST','/basins',{basin,config:{create_stream_on_append:true,create_stream_on_read:true,default_stream_config:{retention_policy:{age:3600}}}})).s);
log('get basin config',(await req('GET','/basins/'+basin)).j);
// 1. auto-create + batch atomicity + ack positions
log('append batch of 3 to new stream (auto-create)',(await ap('orders/42',{records:[{body:'a'},{body:'b',headers:[['k','v']]},{body:'c'}]})).j);
log('list streams prefix orders/',(await req('GET','/streams?prefix=orders/')).j);
// 2. match_seq_num optimistic concurrency
log('append match_seq_num=3 (correct)',(await ap('orders/42',{match_seq_num:3,records:[{body:'d'}]})).j.end);
log('append match_seq_num=3 again (stale)',await ap('orders/42',{match_seq_num:3,records:[{body:'dup'}]}));
// 3. fencing token: cooperative
log('fence command record token=writerA',(await ap('orders/42',{records:[cmd('fence','writerA')]})).j.start);
log('append with fencing_token=writerA',(await ap('orders/42',{fencing_token:'writerA',records:[{body:'e'}]})).s);
log('append with fencing_token=writerB',await ap('orders/42',{fencing_token:'writerB',records:[{body:'x'}]}));
log('append WITHOUT token (cooperative?)',(await ap('orders/42',{records:[{body:'rogue'}]})).s);
log('B takes over: fence(writerB) using token writerA',(await ap('orders/42',{fencing_token:'writerA',records:[cmd('fence','writerB')]})).s);
log('old writer A now',await ap('orders/42',{fencing_token:'writerA',records:[{body:'late'}]}));
// 4. reading: everything incl command records
const all=(await rd('orders/42')).j.records;log('read all: seq/body/headers',all.map(r=>[r.seq_num,r.body,r.headers&&r.headers.length?r.headers:undefined]));
// 5. trim
log('trim command to seq 3',(await ap('orders/42',{records:[cmd('trim',Buffer.from(new BigUint64Array([3n]).buffer).reverse().toString())]})).s);
await new Promise(r=>setTimeout(r,1500));
log('read from 0 after trim',(r=>({s:r.s,first:r.j.records&&r.j.records[0]&&r.j.records[0].seq_num}))(await rd('orders/42')));
// 6. tail + read by timestamp / tail_offset
log('check tail',(await req('GET','/streams/orders%2F42/records/tail')).j);
log('read tail_offset=2',(await rd('orders/42','tail_offset=2')).j.records.map(r=>r.seq_num));
const ts=all[2].timestamp;log('read timestamp>=rec2.ts',(await rd('orders/42','timestamp='+ts+'&count=2')).j.records.map(r=>r.seq_num));
// 7. long-poll at tail
let t=Date.now();const lp=rd('orders/42','seq_num=999&clamp=true&wait=5');setTimeout(()=>ap('orders/42',{records:[{body:'woke'}]}),1500);const lr=await lp;log('long-poll wait=5, append at 1.5s',{ms:Date.now()-t,got:lr.j.records&&lr.j.records.map(r=>r.body)});
log('read beyond tail no clamp',(await rd('orders/42','seq_num=999')).s);
// 8. timestamps: client timestamp in past/future, arrival mode
log('client ts in future (capped?)',(await ap('orders/42',{records:[{body:'f',timestamp:Date.now()+3600e3}]})).j.start);
log('client ts in past (clamped up?)',(await ap('orders/42',{records:[{body:'p',timestamp:1000}]})).j.start);
// 9. stream config: delete_on_empty, retention, storage class
log('create stream w/ delete_on_empty 1s, retention 2s',(await req('POST','/streams',{stream:'ephemeral',config:{delete_on_empty:{min_age_secs:1},retention_policy:{age:2}}})).s);
log('get stream config',(await req('GET','/streams/ephemeral')).j);
await ap('ephemeral',{records:[{body:'gone soon'}]});
// 10. batch limits
log('append 1001 records',(await ap('big',{records:Array.from({length:1001},(_,i)=>({body:String(i)}))})).s);
log('append 1000 records',(await ap('big',{records:Array.from({length:1000},(_,i)=>({body:String(i)}))})).j.end);
log('append 1.1MiB record',(await ap('big',{records:[{body:'x'.repeat(1.1*1024*1024)}]})).s);
// 11. unary concurrency: 50 concurrent unary appends ordering
const ps=Array.from({length:50},(_,i)=>ap('conc',{records:[{body:String(i)}]}));const acks=await Promise.all(ps);const order=acks.map(a=>a.j.start.seq_num);
log('50 concurrent unary appends: inversions',order.filter((s,i)=>i&&s<order[i-1]).length);
// 12. stream name with slash in path
log('GET stream with raw slash path',(await req('GET','/streams/orders/42/records?seq_num=0&count=1')).s);
await new Promise(r=>setTimeout(r,4000));
log('ephemeral stream after retention+delete_on_empty',(await req('GET','/streams?prefix=eph')).j);
require('fs').writeFileSync('ev/tour.json',JSON.stringify(out,null,1));
})();
