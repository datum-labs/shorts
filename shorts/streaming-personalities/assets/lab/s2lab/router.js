const http=require('http'),ME=process.env.METRO,P=JSON.parse(process.env.PEERS),T=process.env.TOKEN;let owner=null,changes=[];
async function probe(){const rs=await Promise.all(Object.entries(P).map(async([m,h])=>{try{const r=await fetch(`http://${h}:80/health`,{signal:AbortSignal.timeout(900)});return r.status===200?[m,h]:null}catch{return null}}));
 const o=rs.find(Boolean)||null;if((o&&o[0])!==(owner&&owner[0]))changes.push([Date.now(),o&&o[0]]);owner=o}
setInterval(probe,500);probe();
http.createServer((q,r)=>{if(q.url==='/who'){return r.end(JSON.stringify({router:ME,owner:owner&&owner[0],changes:changes.slice(-10)})+'\n')}
 if(q.headers['x-lab-token']!==T){r.writeHead(403);return r.end()}
 if(!owner){r.writeHead(503,{'x-router':ME});return r.end('no owner\n')}
 const h={...q.headers};delete h['x-lab-token'];h.host=owner[1];
 const p=http.request({host:owner[1],port:80,path:q.url,method:q.method,headers:h},pr=>{r.writeHead(pr.statusCode,{...pr.headers,'x-s2-owner':owner[0],'x-router':ME});pr.pipe(r)});
 p.on('error',e=>{if(!r.headersSent)r.writeHead(502,{'x-router':ME});r.end(String(e))});q.pipe(p)}).listen(8090,'::');
