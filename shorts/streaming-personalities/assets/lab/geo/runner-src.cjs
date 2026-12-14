// Runner bundled into the cli container: reads a JS async-function body from stdin and runs it with libs.
const kafkajs=require('kafkajs'),nats=require('nats'),nsq=require('nsqjs');
const L={kafkajs,nats,nsq,sleep:ms=>new Promise(r=>setTimeout(r,ms)),now:()=>Number(process.hrtime.bigint()/1000n)/1000,
  pct(a,p){a=[...a].sort((x,y)=>x-y);return a.length?+a[Math.min(a.length-1,Math.floor(a.length*p))].toFixed(2):null},
  stats(a){return {n:a.length,p50:L.pct(a,.5),p90:L.pct(a,.9),p99:L.pct(a,.99),max:L.pct(a,1)}},
  H:JSON.parse(process.env.HOSTS||'{}'),ME:process.env.METRO};
let src='';process.stdin.on('data',d=>src+=d).on('end',async()=>{
  const AF=Object.getPrototypeOf(async function(){}).constructor;
  const t=setTimeout(()=>{console.log(JSON.stringify({metro:L.ME,error:'timeout'}));process.exit(3)},+(process.env.TMO||240000));
  try{const r=await new AF('L','require',src)(L,require);console.log(JSON.stringify({metro:L.ME,result:r}))}
  catch(e){console.log(JSON.stringify({metro:L.ME,error:String(e&&e.stack||e)}))}
  clearTimeout(t);process.exit(0)});
