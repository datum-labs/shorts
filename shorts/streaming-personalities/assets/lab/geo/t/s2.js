const out={};const ports={remote:8081,local:8082,split:8083};
for(const [mode,port] of Object.entries(ports)){if(L.ME==='dfw'&&mode==='split')continue;const u=`http://${L.H[L.ME].s2}:${port}/v1`;const basin='lab-'+L.ME+'-'+mode+'-'+Date.now()%100000;
 try{const j=(p,b,h={})=>fetch(u+p,{method:'POST',headers:{'content-type':'application/json',...h},body:JSON.stringify(b)});
 let r=await j('/basins',{basin});if(r.status>=300){out[mode]='basin '+r.status+' '+await r.text();continue}
 r=await j('/streams',{stream:'s'},{'s2-basin':basin});
 const lat=[];for(let i=0;i<A.n;i++){const t=L.now();r=await j('/streams/s/records',{records:[{body:'r'+i}]},{'s2-basin':basin});if(r.status!==200){lat.push(-1);continue}await r.text();lat.push(L.now()-t)}
 const t=L.now();const rr=await fetch(u+'/streams/s/records?seq_num=0&count=1000',{headers:{'s2-basin':basin}});const body=await rr.json();
 out[mode]={appendAck:L.stats(lat.filter(x=>x>0)),fails:lat.filter(x=>x<0).length,readAllMs:+(L.now()-t).toFixed(1),readCount:body.records&&body.records.length}}catch(e){out[mode]='ERR '+e}}
return out;
