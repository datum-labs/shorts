const U='http://127.0.0.1:8832/v1',h={'content-type':'application/json','s2-basin':'many-streams'};const pid=+process.argv[2];const fs=require('fs');
const rss=()=>Math.round(+fs.readFileSync(`/proc/${pid}/status`,'utf8').match(/VmRSS:\s+(\d+)/)[1]/1024);
(async()=>{await fetch(U+'/basins',{method:'POST',headers:h,body:JSON.stringify({basin:'many-streams',config:{create_stream_on_append:true}})});
console.log('start rssMB',rss());let n=0;const t0=Date.now();
for(const target of [1000,5000,20000]){await Promise.all(Array.from({length:64},async()=>{while(n<target){const i=n++;const r=await fetch(U+`/streams/sess-${i}/records`,{method:'POST',headers:h,body:JSON.stringify({records:[{body:'hello'}]})});if(r.status!==200&&!globalThis.e){globalThis.e=1;console.log('err',r.status,await r.text())}}}));
 console.log(JSON.stringify({streams:target,rssMB:rss(),sec:(Date.now()-t0)/1000}))}
await new Promise(r=>setTimeout(r,70000));console.log(JSON.stringify({after70sIdle_rssMB:rss()}));
const l=await (await fetch(U+'/streams?prefix=sess-1999&limit=5',{headers:h})).json();console.log('list prefix sess-1999',l.streams.map(s=>s.name).join(','))})();
