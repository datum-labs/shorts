// A:{role:'writer'|'mirror', sec, n}
const SRC=`http://${L.H.dfw.s2}:8081/v1`,DST=`http://${L.H.sjc.s2}:8081/v1`;const SB='dfw-home-basin',DB='sjc-home-basin',SS='mirsrc',DS='mirror-of-dfw-mirsrc';
const j=(u,b,basin,m='POST')=>fetch(u,{method:m,headers:{'content-type':'application/json','s2-basin':basin},body:b&&JSON.stringify(b)}).then(async r=>({s:r.status,j:await r.json().catch(()=>null)}));
const out={};
if(A.role==='writer'){for(let i=0;i<A.n;i++){await j(`${SRC}/streams/${SS}/records`,{records:[{body:JSON.stringify({i,t:Date.now()})}]},SB);if(A.gap)await L.sleep(A.gap)}out.wrote=A.n}
if(A.role==='mirror'){let pos=0,won=0,lost=0,lat=[];const end=Date.now()+A.sec*1000;
 const t=await j(`${DST}/streams/${DS}/records/tail`,null,DB,'GET');pos=t.j&&t.j.tail?t.j.tail.seq_num:0;
 while(Date.now()<end){const r=await j(`${SRC}/streams/${SS}/records?seq_num=${pos}&count=100&wait=2&clamp=true`,null,SB,'GET');const recs=(r.j&&r.j.records)||[];if(!recs.length)continue;
  const a=await j(`${DST}/streams/${DS}/records`,{match_seq_num:pos,records:recs.map(x=>({body:x.body,timestamp:x.timestamp}))},DB);
  if(a.s===200){won++;for(const x of recs){try{lat.push(Date.now()-JSON.parse(x.body).t)}catch{}}pos=a.j.end.seq_num}
  else if(a.s===412&&a.j&&a.j.seq_num_mismatch!==undefined){lost++;pos=a.j.seq_num_mismatch}else{out.err=a.s+' '+JSON.stringify(a.j);await L.sleep(500)}}
 Object.assign(out,{batchesWon:won,batchesLost412:lost,endPos:pos,lagMs:L.stats(lat)})}
if(A.role==='verify'){const s=await j(`${SRC}/streams/${SS}/records?seq_num=0&count=1000`,null,SB,'GET'),d=await j(`${DST}/streams/${DS}/records?seq_num=0&count=1000`,null,DB,'GET');
 const a=s.j.records.map(r=>r.seq_num+r.body),b=d.j.records.map(r=>r.seq_num+r.body);out.src=a.length;out.dst=b.length;out.identical=JSON.stringify(a)===JSON.stringify(b)}
return out;
