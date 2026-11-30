// Minimal NATS-over-WebSocket client via HTTPS proxy CONNECT. Usage: node wsnats.cjs host op...
const http=require('http'),tls=require('tls'),crypto=require('crypto');
const host=process.argv[2],px=new URL(process.env.HTTPS_PROXY);
function ws(){return new Promise((res,rej)=>{const t0=Date.now();http.request({host:px.hostname,port:px.port,method:'CONNECT',path:host+':443'}).on('connect',(r,sock)=>{
 const s=tls.connect({socket:sock,servername:host},()=>{const key=crypto.randomBytes(16).toString('base64');
  s.write(`GET / HTTP/1.1\r\nHost: ${host}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: ${key}\r\nSec-WebSocket-Version: 13\r\nSec-WebSocket-Protocol: nats\r\n\r\n`)});
 let buf=Buffer.alloc(0),up=false;const c={text:'',on:null,send(str){const p=Buffer.from(str),m=crypto.randomBytes(4);let h;if(p.length<126)h=Buffer.from([0x82,0x80|p.length]);else{h=Buffer.alloc(4);h[0]=0x82;h[1]=0x80|126;h.writeUInt16BE(p.length,2)}
   const x=Buffer.from(p.map((b,i)=>b^m[i%4]));s.write(Buffer.concat([h,m,x]))},close(){s.destroy()}};
 s.on('data',d=>{buf=Buffer.concat([buf,d]);if(!up){const i=buf.indexOf('\r\n\r\n');if(i<0)return;const hd=buf.slice(0,i).toString();if(!/ 101 /.test(hd))return rej(hd);up=true;buf=buf.slice(i+4);c.connectMs=Date.now()-t0;res(c)}
  while(buf.length>=2){let len=buf[1]&127,off=2;if(len===126){len=buf.readUInt16BE(2);off=4}else if(len===127){len=Number(buf.readBigUInt64BE(2));off=10}if(buf.length<off+len)break;const p=buf.slice(off,off+len).toString();buf=buf.slice(off+len);c.text+=p;c.on&&c.on(p)}})
 s.on('error',rej)}).on('error',rej).end()})}
const wait=(c,re,ms=5000)=>new Promise((res,rej)=>{const t=setTimeout(()=>rej(new Error('timeout '+re)),ms);const chk=()=>{if(re.test(c.text)){clearTimeout(t);c.on=null;res()}};c.on=chk;chk()});
(async()=>{const op=process.argv[3]||'info';const a=await ws();await wait(a,/INFO/);const info=JSON.parse(a.text.match(/INFO (\{.*\})/)[1]);
 const out={wsConnectMs:a.connectMs,server:info.server_name,connect_urls:info.connect_urls,ws_connect_urls:info.ws_connect_urls};
 a.send('CONNECT {"verbose":false,"protocol":1,"headers":true,"no_responders":true}\r\nPING\r\n');await wait(a,/PONG/);
 if(op==='req'){// request to 'work' queue (responders in Compute reply with their metro)
   a.send('SUB _r.> 1\r\n');const lat=[],who={};for(let i=0;i<Number(process.argv[4]||20);i++){a.text='';const t=Date.now();a.send(`PUB work _r.${i} 1\r\nr\r\n`);try{await wait(a,new RegExp('MSG _r\\.'+i+' 1 \\d+\\r\\n(\\w+)'),4000);const m=a.text.match(new RegExp('MSG _r\\.'+i+' 1 \\d+\\r\\n(\\w+)'));who[m[1]]=(who[m[1]]||0)+1;lat.push(Date.now()-t)}catch{who.timeout=(who.timeout||0)+1}}
   lat.sort((x,y)=>x-y);out.requests=who;out.rttP50=lat[lat.length>>1]}
 console.log(JSON.stringify(out));a.close();process.exit(0)})().catch(e=>{console.log('ERR',String(e));process.exit(1)});
