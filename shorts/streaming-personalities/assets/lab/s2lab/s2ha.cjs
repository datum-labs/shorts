const {execFileSync}=require('child_process'),fs=require('fs');const P=['--project',process.env.DATUM_PROJECT];
const M={dfw:'us-central-1',iad:'us-east-1',sjc:'us-west-1'},host=(w,m)=>`${w}-p-${M[m]}-0.instances.datum.internal`;
const peers=Object.fromEntries(Object.keys(M).map(m=>[m,host('g-s2ha-'+m,m)])),store=host('g-s2-dfw','dfw');
const env=o=>Object.entries(o).map(([name,value])=>({name,value:String(value)}));
const tok=fs.readFileSync(__dirname+'/../geo/.token','utf8').trim();
const [cmd,only]=process.argv.slice(2);
for(const [m,loc] of Object.entries(M)){if(only&&only!==m)continue;const name='g-s2ha-'+m;
 if(cmd==='destroy'){execFileSync('datumctl',['delete','workload',name,...P,'--wait=false'],{stdio:'inherit'});continue}
 const w={apiVersion:'compute.datumapis.com/v1alpha',kind:'Workload',metadata:{name},spec:{placements:[{name:'p',locations:[{name:loc}],scaleSettings:{minReplicas:1}}],template:{spec:{networkInterfaces:[{network:{name:'default'}}],runtime:{class:'general-purpose',resources:{instanceType:'datumcloud/d1-standard-2'},sandbox:{containers:[
  {name:'sup',image:'docker.io/library/alpine:3.20',command:['sh','-c'],args:[fs.readFileSync(__dirname+'/sup.sh','utf8')],env:env({RANK:Object.keys(M).indexOf(m),PEERS:Object.values(peers).join(' '),S2URL:'https://github.com/s2-streamstore/s2/releases/download/s2-cli-v0.50.0/s2-x86_64-unknown-linux-musl.zip',
    AWS_ACCESS_KEY_ID:'labkey',AWS_SECRET_ACCESS_KEY:'labsecret',AWS_ENDPOINT_URL_S3:`http://${store}:9000`,AWS_REGION:'us-east-1',AWS_ALLOW_HTTP:'true'})},
  {name:'router',image:'docker.io/library/node:22-alpine',command:['sh','-c'],args:["cat >/tmp/r.js <<'A'\n"+fs.readFileSync(__dirname+'/router.js','utf8')+"A\nexec node /tmp/r.js"],env:env({METRO:m,PEERS:JSON.stringify(peers),TOKEN:tok})}]}}}}}};
 execFileSync('datumctl',['apply',...P,'-f','-'],{input:JSON.stringify(w),stdio:['pipe','inherit','inherit']})}
