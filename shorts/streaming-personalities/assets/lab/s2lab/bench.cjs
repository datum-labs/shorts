// node bench.cjs URL : sequential append p50, then concurrent unary throughput
const U=process.argv[2]+'/v1',b='bench'+Date.now()%1e6,h={'content-type':'application/json','s2-basin':b};
const ap=()=>fetch(U+'/streams/s/records',{method:'POST',headers:h,body:JSON.stringify({records:[{body:'x'.repeat(200)}]})}).then(r=>r.text());
(async()=>{await fetch(U+'/basins',{method:'POST',headers:h,body:JSON.stringify({basin:b,config:{create_stream_on_append:true}})});await ap();
const lat=[];for(let i=0;i<30;i++){const t=performance.now();await ap();lat.push(performance.now()-t)}lat.sort((a,c)=>a-c);
let n=0;const t0=performance.now();await Promise.all(Array.from({length:32},async()=>{while(performance.now()-t0<5000){await ap();n++}}));
console.log(JSON.stringify({p50:+lat[15].toFixed(1),p90:+lat[27].toFixed(1),conc32_appends_per_s:Math.round(n/((performance.now()-t0)/1000))}))})();
