const http=require('http'),fs=require('fs'),{spawn}=require('child_process'),T=process.env.TOKEN,jobs={};let n=0;
http.createServer((q,r)=>{if(q.url.endsWith('/who'))return r.end(process.env.METRO+'\n');if(q.headers['x-lab-token']!==T){r.writeHead(403);return r.end()}
let b=[];q.on('data',d=>b.push(d)).on('end',()=>{b=Buffer.concat(b);const u=q.url.replace(/^\/[a-z]+/,'');
if(u==='/up'){fs.writeFileSync('/tmp/runner.cjs',require('zlib').gunzipSync(b));return r.end('ok '+b.length)}
if(u==='/run'){const id=++n,j=jobs[id]={out:'',done:false},p=spawn('node',['/tmp/runner.cjs'],{env:{...process.env,TMO:q.headers['x-tmo']||'600000'}});p.stdout.on('data',d=>j.out+=d);p.stderr.on('data',d=>j.out+=d);p.on('close',()=>j.done=true);p.stdin.end(b);return r.end(String(id))}
const m=u.match(/^\/job\/(\d+)/);if(m)return r.end(JSON.stringify(jobs[m[1]]||null));r.writeHead(404);r.end()})}).listen(8000,'::')
