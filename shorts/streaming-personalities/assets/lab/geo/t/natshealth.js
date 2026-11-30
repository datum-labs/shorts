const g=async(u)=>{try{return await (await fetch(u)).json()}catch(e){return String(e)}};
const v=await g(`http://[${''}]`).catch(()=>0);
const h=L.H[L.ME].nats;const gw=await g(`http://${h}:8222/gatewayz`),js=await g(`http://${h}:8222/jsz`);
return {gw:Object.fromEntries(Object.entries(gw.outbound_gateways||{}).map(([k,v])=>[k,v.connection&&v.connection.rtt])),meta:js.meta_cluster};
