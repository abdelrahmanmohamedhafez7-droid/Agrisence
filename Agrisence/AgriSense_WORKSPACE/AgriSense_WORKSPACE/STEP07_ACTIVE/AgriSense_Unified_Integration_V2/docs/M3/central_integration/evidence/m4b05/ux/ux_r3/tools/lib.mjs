import { createRequire } from "node:module";
export const { chromium } = createRequire(process.env.V2+"/user_web/package.json")("playwright");
const E=process.env;
export const launch=(webgl=true,extra=[])=>chromium.launch({executablePath:E.UX_CHROMIUM,env:{...E,LD_LIBRARY_PATH:E.UX_LIBS,FONTCONFIG_PATH:E.UX_FONTS,FONTCONFIG_FILE:E.UX_FONTS+"/fonts.conf"},args:["--no-sandbox","--disable-dev-shm-usage",...extra,...(webgl?["--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader","--ignore-gpu-blocklist"]:["--disable-gpu","--disable-3d-apis"])]});
export async function open(b,{origin=process.env.ORIGIN_R3??"http://127.0.0.1:8098",user=E.UX_OWNER,lang="en",theme="light",size=[1366,768],scope=null,reduced=false,opts={}}={}){
 const c=await b.newContext({viewport:{width:size[0],height:size[1]},reducedMotion:reduced?"reduce":"no-preference",...opts});
 await c.addInitScript(([l,t,s])=>{if(localStorage.getItem("agrisense.notebook.locale"))return;localStorage.setItem("agrisense.notebook.locale",l);localStorage.setItem("agrisense.notebook.theme",t);if(s)localStorage.setItem("agrisense.notebook.scope",JSON.stringify(s))},[lang,theme,scope]);
 const r=await c.request.post(origin+"/api/bff/session",{data:{username:user,password:E.UX_PASSWORD},headers:{"x-notebook-request":"1",origin}});if(r.status()!==200)throw Error("signin "+r.status());
 const p=await c.newPage();const log={writes:[],reads:[],err:[]};
 p.on("request",q=>{const u=q.url().replace(/^.*\/api\/bff/,"");if(!q.url().includes("/api/bff"))return;(q.method()==="GET"?log.reads:log.writes).push({t:Date.now(),path:u,body:q.method()==="GET"?undefined:q.postData()})});
 p.on("pageerror",e=>log.err.push(String(e)));p.on("console",m=>{if(m.type()==="error")log.err.push(m.text())});
 return {c,p,log,go:(to)=>p.goto(origin+to),api:(path)=>c.request.get(origin+"/api/bff"+path,{headers:{"x-notebook-request":"1"}}).then(async r=>({status:r.status(),body:await r.json().catch(()=>null)}))};
}
export const wait=(ms)=>new Promise(r=>setTimeout(r,ms));
