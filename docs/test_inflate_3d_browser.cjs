// Run: node docs/test_inflate_3d_browser.cjs [chromium executable]
const http=require('node:http'),fs=require('node:fs'),path=require('node:path'),{spawn}=require('node:child_process');
const root=__dirname;
function browserTest(){
  const $=id=>document.getElementById("infl-"+id),assert=(v,msg)=>{if(!v)throw Error(msg);};
  const wait=async(fn,msg)=>{for(let i=0;i<500;i++){const v=fn();if(v)return v;await new Promise(r=>setTimeout(r,25));}throw Error(msg+"; "+$("status").textContent);};
  const out=document.createElement("pre");out.id="infl-test-result";out.textContent="RUNNING";document.body.append(out);
  function stats(data,n){
    const alpha=i=>data[i*4+3]>=128,seen=new Uint8Array(n*n),groups=[],holes=[];let top=n,bottom=-1;
    for(let i=0;i<n*n;i++)if(alpha(i)){top=Math.min(top,i/n|0);bottom=Math.max(bottom,i/n|0);}
    for(let i=0;i<n*n;i++){
      if(seen[i])continue;const solid=alpha(i),queue=[i];seen[i]=1;let edge=false;
      for(let j=0;j<queue.length;j++){
        const p=queue[j],x=p%n,y=p/n|0;
        if(x===0||y===0||x===n-1||y===n-1)edge=true;
        for(const q of [x?p-1:-1,x+1<n?p+1:-1,y?p-n:-1,y+1<n?p+n:-1])if(q>=0&&!seen[q]&&alpha(q)===solid){seen[q]=1;queue.push(q);}
      }
      if(solid)groups.push(queue.length);else if(!edge)holes.push(queue);
    }
    return {top,bottom,islands:groups.filter(x=>x>=2).length,groups,holes};
  }
  function diff(a,b,n,from,to,dy=0){
    let changed=0;for(let y=from;y<to;y++)for(let x=0;x<n;x++){
      const j=y+dy;if(j<0||j>=n)continue;
      const p=(y*n+x)*4,q=(j*n+x)*4;
      if(a[p+3]!==b[q+3]||(a[p+3]&&[0,1,2].some(k=>a[p+k]!==b[q+k])))changed++;
    }return changed;
  }
  const contact=document.createElement("canvas");contact.width=1536;contact.height=440;const c=contact.getContext("2d");c.fillStyle="#20242c";c.fillRect(0,0,contact.width,contact.height);c.imageSmoothingEnabled=false;
  function tile(src,x,y,label,sx=0,sy=0,sw=src.width,sh=src.height){
    const scale=Math.min(124/sw,124/sh),dw=Math.round(sw*scale),dh=Math.round(sh*scale);
    c.fillStyle="#343b48";c.fillRect(x,y+22,128,128);c.drawImage(src,sx,sy,sw,sh,x+(128-dw)/2,y+22+(128-dh)/2,dw,dh);
    c.fillStyle="#fff";c.font="13px monospace";c.fillText(label,x+2,y+15);
  }
  (async()=>{
    $("tab3").click();await wait(()=>!$("png").disabled,"initial build");assert($("tab3").getAttribute("aria-selected")==="true"&&document.getElementById("gif-maker").hidden,"tab integration");
    $("play").checked=false;$("motion").value="walk";$("outline").checked=true;
    const blobs=[],old=URL.createObjectURL,oldClick=HTMLAnchorElement.prototype.click;
    URL.createObjectURL=function(b){blobs.push(b);return old.call(URL,b);};HTMLAnchorElement.prototype.click=function(){};
    const errors=[],results=[];
    function check(ok,msg){if(!ok)errors.push(msg);}
    try{
      for(const [idx,name] of ["polar_bear","highland_cow"].entries()){
        if($("builtin").value!==name){$("builtin").value=name;$("builtin").dispatchEvent(new Event("change"));await wait(()=>!$("png").disabled,"load "+name);}
        const panel=$("panel"),capture=panel.captureInflator;
        assert(typeof capture==="function","capture helper");
        const y=idx*220;c.fillStyle="#fff";c.font="bold 16px monospace";c.fillText(name,8,y+18);
        tile(capture("input"),8,y+30,"INPUT");tile(capture("normal"),146,y+30,"NORMAL");tile(capture("orbit"),284,y+30,"3/4 ORBIT");
        for(const n of [64,128]){
          blobs.length=0;$("size").value=String(n);$("png").click();
          const png=await wait(()=>blobs.find(b=>b.type==="image/png"),"PNG "+name+" "+n);
          const bitmap=await createImageBitmap(png);assert(bitmap.width===8*n&&bitmap.height===n,"8-frame strip");
          const sheet=document.createElement("canvas");sheet.width=8*n;sheet.height=n;const s=sheet.getContext("2d");s.drawImage(bitmap,0,0);
          const frames=Array.from({length:8},(_,i)=>s.getImageData(i*n,0,n,n).data),st=frames.map(f=>stats(f,n)),rest=st[0],motion=[],head=[];
          const upperEnd=rest.top+Math.floor((rest.bottom-rest.top+1)*.40),lowerStart=rest.top+Math.floor((rest.bottom-rest.top+1)*.58);
          const restHoles=new Set(rest.holes.flat());
          for(let i=0;i<8;i++){
            const m=st[i],dy=m.top-rest.top,tag=name+" "+n+" frame "+i;
            check(m.islands===1,tag+" islands="+m.groups.join(","));
            check(m.bottom===rest.bottom,tag+" ground jitter");
            // Compare enclosed transparency after removing the whole-frame Y offset.
            const newHoles=m.holes.flat().filter(p=>!restHoles.has(p-dy*n)).length;
            check(newHoles===0,tag+" new enclosed transparent pixels="+newHoles);
            const hdiff=diff(frames[0],frames[i],n,rest.top,upperEnd,dy);head.push(hdiff);check(hdiff===0,tag+" upper head changed "+hdiff+"px");
            const j=(i+1)%8;motion.push(diff(frames[i],frames[j],n,lowerStart,n,st[j].top-st[i].top));
            if(n===128)tile(sheet,422+i*138,y+30,"WALK "+(i+1),i*n,0,n,n);
          }
          check(Math.max(...motion)>=40,name+" "+n+" lower-body motion <40px");
          results.push({name,size:n,islands:st.map(m=>m.islands),holePixels:st.map(m=>m.holes.flat().length),baseline:rest.bottom,motion,head});
        }
        blobs.length=0;$("glb").click();const glb=await wait(()=>blobs.find(b=>b.type==="model/gltf-binary"),"GLB "+name);
        const buf=await glb.arrayBuffer(),d=new DataView(buf);assert(d.getUint32(0,true)===0x46546c67&&d.getUint32(8,true)===buf.byteLength,"GLB header");
        const j=JSON.parse(new TextDecoder().decode(new Uint8Array(buf,20,d.getUint32(12,true))));assert(j.meshes.length>=5&&j.animations.length===1,"GLB separate parts and animation");
        for(const im of j.images){const v=j.bufferViews[im.bufferView],offset=28+d.getUint32(12,true)+v.byteOffset;const tex=await createImageBitmap(new Blob([buf.slice(offset,offset+v.byteLength)],{type:"image/png"}));assert(tex.width>0,"embedded PNG decodes");tex.close();}
      }
      $("auto").click();assert($("png").disabled&&$("glb").disabled,"stale exports blocked");$("build").click();assert(!$("png").disabled,"rebuild");
      $("tab2").click();assert($("tab2").getAttribute("aria-selected")==="true"&&!document.getElementById("gif-maker").hidden,"return to 2D");
    }finally{
      URL.createObjectURL=old;HTMLAnchorElement.prototype.click=oldClick;
      const data=await new Promise(resolve=>contact.toBlob(resolve,"image/png"));
      const response=await fetch("/__infl_contact.png",{method:"POST",body:data});assert(response.ok,"save audit contact sheet");
      console.log("REAL_MASCOT_RESULTS",JSON.stringify(results));
    }
    if(errors.length)throw Error(errors.join(" | ")+" RESULTS "+JSON.stringify(results));
    out.textContent="PASS_INFLATE_BROWSER";
  })().catch(e=>out.textContent="FAIL_INFLATE_BROWSER: "+e.stack);
}
const injected='('+browserTest.toString()+')();';
const types={'.html':'text/html','.js':'application/javascript','.png':'image/png','.css':'text/css','.svg':'image/svg+xml'};
const auditPath=path.resolve(root,'../target/visual-audit/inflate_3d_real_mascots.png');
const server=http.createServer((req,res)=>{
  if(req.url==='/__infl_contact.png'&&req.method==='POST'){
    const chunks=[];let total=0;
    req.on('data',b=>{total+=b.length;if(total>16*1024*1024)req.destroy();else chunks.push(b);});
    req.on('end',()=>{const png=Buffer.concat(chunks);if(!png.subarray(0,8).equals(Buffer.from([137,80,78,71,13,10,26,10]))){res.writeHead(400).end();return;}fs.mkdirSync(path.dirname(auditPath),{recursive:true});fs.writeFileSync(auditPath,png);res.writeHead(200).end('saved');});
    return;
  }
  if(req.url==='/__infl_test.js'){res.setHeader('Content-Type','application/javascript');res.end(injected);return;}
  const url=new URL(req.url,'http://localhost'),file=path.resolve(root,'.'+(url.pathname==='/'?'/index.html':url.pathname));
  if(!file.startsWith(root+path.sep)){res.writeHead(403).end();return;}
  fs.readFile(file,(err,data)=>{if(err){res.writeHead(404).end();return;}
    res.setHeader('Content-Type',types[path.extname(file)]||'application/octet-stream');
    res.end(file===path.join(root,'index.html')?data.toString().replace('</body>','<script src="/__infl_test.js"></script></body>'):data);
  });
});
// Real-time DevTools polling avoids --dump-dom virtual-time races with
// asynchronous GPU uploads, PNG encoding and the contact-sheet POST.
// Node 22 supplies fetch and WebSocket; no Playwright/Puppeteer dependency.
const os=require('node:os');
const delay=ms=>new Promise(resolve=>setTimeout(resolve,ms));
server.listen(0,'127.0.0.1',async()=>{
  const profile=fs.mkdtempSync(path.join(os.tmpdir(),'diypets-infl-'));
  const exe=process.argv[2]||process.env.CHROME_BIN||'chromium';
  const url='http://127.0.0.1:'+server.address().port+'/';
  const chrome=spawn(exe,['--headless=new','--no-sandbox','--disable-dev-shm-usage','--disable-background-networking','--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--remote-debugging-port=0','--user-data-dir='+profile,url]);
  let stderr='',spawnError=null,ws=null,seq=0;
  chrome.stderr.on('data',b=>{stderr=(stderr+b).slice(-5000);});chrome.on('error',e=>spawnError=e);
  const pending=new Map();
  function call(method,params={}){
    return new Promise((resolve,reject)=>{const id=++seq;const timer=setTimeout(()=>{pending.delete(id);reject(Error('CDP timeout: '+method));},10000);
      pending.set(id,{resolve,reject,timer});ws.send(JSON.stringify({id,method,params}));});
  }
  try{
    const portFile=path.join(profile,'DevToolsActivePort');let port;
    for(let i=0;i<200;i++){if(spawnError)throw spawnError;if(chrome.exitCode!==null)throw Error('Chrome exited');if(fs.existsSync(portFile)){port=fs.readFileSync(portFile,'utf8').split('\n')[0];if(port)break;}await delay(50);}
    if(!port)throw Error('Chrome did not expose DevTools');
    let page;
    for(let i=0;i<100;i++){const targets=await (await fetch('http://127.0.0.1:'+port+'/json/list')).json();page=targets.find(t=>t.type==='page'&&t.url.startsWith(url));if(page)break;await delay(100);}
    if(!page)throw Error('No test page');
    ws=new WebSocket(page.webSocketDebuggerUrl);
    await new Promise((resolve,reject)=>{ws.addEventListener('open',resolve,{once:true});ws.addEventListener('error',()=>reject(Error('CDP socket failed')),{once:true});});
    ws.addEventListener('message',event=>{const msg=JSON.parse(event.data);const p=pending.get(msg.id);if(p){pending.delete(msg.id);clearTimeout(p.timer);if(msg.error)p.reject(Error(msg.error.message));else p.resolve(msg.result);}});
    let result;
    for(let i=0;i<600;i++){
      const reply=await call('Runtime.evaluate',{expression:'document.getElementById("infl-test-result")?.textContent || ""',returnByValue:true});
      result=reply.result.value;
      if(result&&result!=='RUNNING')break;
      await delay(100);
    }
    if(result!=='PASS_INFLATE_BROWSER')throw Error(result||'No browser test result');
    if(!fs.existsSync(auditPath))throw Error('Missing visual audit PNG');
    console.log('PASS_INFLATE_BROWSER: polar bear + highland cow, 64/128px topology, head, motion, GLB and contact sheet');
  }catch(e){console.error(e.message,stderr.slice(-1000));process.exitCode=1;}
  finally{
    if(ws)ws.close();for(const p of pending.values())clearTimeout(p.timer);
    if(chrome.exitCode===null)chrome.kill('SIGKILL');server.close();
    await new Promise(resolve=>{if(chrome.exitCode!==null||spawnError)resolve();else{chrome.once('close',resolve);setTimeout(resolve,1000).unref();}});
    fs.rmSync(profile,{recursive:true,force:true,maxRetries:3,retryDelay:100});
  }
});
