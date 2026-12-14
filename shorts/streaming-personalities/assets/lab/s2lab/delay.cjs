// TCP proxy adding one-way delay D ms each direction: node delay.cjs listenPort targetPort D
const net=require('net');const [lp,tp,D]=process.argv.slice(2).map(Number);
net.createServer(c=>{const u=net.connect(tp,'127.0.0.1');const pipe=(a,b)=>{a.on('data',d=>setTimeout(()=>b.write(d),D));a.on('end',()=>setTimeout(()=>b.end(),D));a.on('error',()=>b.destroy())};pipe(c,u);pipe(u,c)}).listen(lp,'127.0.0.1');
