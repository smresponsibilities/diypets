// Run: node docs/test_inflate_3d_browser.cjs [chromium executable]
const http=require('node:http'),fs=require('node:fs'),path=require('node:path'),{spawn}=require('node:child_process');
const root=__dirname;
const {auditGLB}=require('./test_inflate_3d.cjs');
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
          check(Math.min(...motion)>=40,name+" "+n+" lower-body motion <40px");
          results.push({name,size:n,islands:st.map(m=>m.islands),holePixels:st.map(m=>m.holes.flat().length),baseline:rest.bottom,motion,head});
        }
        blobs.length=0;$("glb").click();const glb=await wait(()=>blobs.find(b=>b.type==="model/gltf-binary"),"GLB "+name);
        const buf=await glb.arrayBuffer(),d=new DataView(buf);assert(d.getUint32(0,true)===0x46546c67&&d.getUint32(8,true)===buf.byteLength,"GLB header");
        const audited=auditGLB(buf),j=audited.g;assert(j.meshes.length>=5&&j.animations.length===1&&audited.joints>=5,"GLB separate parts and skeletal animation");
        results.push({name,glbJoints:audited.joints,glbAccessors:audited.accessors,glbBytes:buf.byteLength});
        const saved=await fetch("/__infl_glb/"+name,{method:"POST",body:glb});assert(saved.ok,"save verified real GLB");
        for(const im of j.images){const v=j.bufferViews[im.bufferView],offset=28+d.getUint32(12,true)+v.byteOffset;const tex=await createImageBitmap(new Blob([buf.slice(offset,offset+v.byteLength)],{type:"image/png"}));assert(tex.width>0,"embedded PNG decodes");tex.close();}
      }
      // Exercise the real UI handlers with synthetic pointer events; pointer
      // capture is supplied by Chromium for real input, so stub it here.
      const panel=$("panel"),editor=$("editor"),before=panel.inflatorState(),part=before.pivots.find(p=>p.id===1);
      assert(part,"front leg pivot");$("tool").value="pivot";$("tool").dispatchEvent(new Event("change"));$("part").value="1";
      const rect=editor.getBoundingClientRect(),oldCapture=editor.setPointerCapture;
      editor.setPointerCapture=()=>{};
      try{
        function dispatch(type,x,y){editor.dispatchEvent(new PointerEvent(type,{pointerId:42,bubbles:true,clientX:rect.left+(x+.5)*rect.width/before.w,clientY:rect.top+(y+.5)*rect.height/before.h}));}
        dispatch("pointerdown",part.x,part.y);dispatch("pointermove",part.x+2,part.y+1);dispatch("pointerup",part.x+2,part.y+1);
      }finally{editor.setPointerCapture=oldCapture;}
      const after=panel.inflatorState(),moved=after.pivots.find(p=>p.id===1);
      assert(Math.abs(moved.x-part.x-2)<.2&&Math.abs(moved.y-part.y-1)<.2,"live pivot moves");
      assert(after.cache.solves===before.cache.solves&&!$("glb").disabled,"pivot drag reuses PDE and updates export");
      const slider=$("c-1");slider.value=".9";slider.dispatchEvent(new Event("input"));assert($("glb").disabled,"inflation change invalidates export");
      slider.dispatchEvent(new Event("change"));assert(!$("glb").disabled&&panel.inflatorState().pivots.find(p=>p.id===1).inflation===.9,"part inflation slider rebuild");
      results.push({ui:"pivot drag, cache reuse, part inflation slider",passed:true});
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
    await fetch("/__infl_result",{method:"POST",body:out.textContent+"\n"+JSON.stringify(results)});
  })().catch(async e=>{out.textContent="FAIL_INFLATE_BROWSER: "+e.stack;await fetch("/__infl_result",{method:"POST",body:out.textContent});});
}
const injected=auditGLB.toString()+'\n('+browserTest.toString()+')();';
const types={'.html':'text/html','.js':'application/javascript','.png':'image/png','.css':'text/css','.svg':'image/svg+xml'};
const auditPath=path.resolve(root,'../target/visual-audit/inflate_3d_real_mascots.png');
let finish;
const completed=new Promise(resolve=>finish=resolve);
const server=http.createServer((req,res)=>{
  if(req.method==='POST'&&['/__infl_glb/polar_bear','/__infl_glb/highland_cow'].includes(req.url)){
    const chunks=[];let total=0;
    req.on('data',b=>{total+=b.length;if(total>32*1024*1024)req.destroy();else chunks.push(b);});
    req.on('end',()=>{try{const glb=Buffer.concat(chunks);auditGLB(glb.buffer.slice(glb.byteOffset,glb.byteOffset+glb.byteLength));fs.mkdirSync(path.dirname(auditPath),{recursive:true});fs.writeFileSync(path.join(path.dirname(auditPath),req.url.split('/').pop()+'.glb'),glb);res.writeHead(200).end('saved');}catch(e){res.writeHead(400).end(e.message);}});return;
  }
  if(req.url==='/__infl_result'&&req.method==='POST'){
    let value='';req.on('data',b=>{value+=b;if(value.length>100000)req.destroy();});
    req.on('end',()=>{res.writeHead(200).end('received');finish(value);});return;
  }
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
// Wait for an explicit completion POST, not a virtual clock or a debugging
// port. Chromium can run normally in headless mode without external packages.
const os=require('node:os');
server.listen(0,'127.0.0.1',async()=>{
  const profile=fs.mkdtempSync(path.join(os.tmpdir(),'diypets-infl-'));
  const exe=process.argv[2]||process.env.CHROME_BIN||'chromium';
  const url='http://127.0.0.1:'+server.address().port+'/';
  const chrome=spawn(exe,['--headless=new','--no-sandbox','--disable-dev-shm-usage','--disable-background-networking','--no-first-run','--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--user-data-dir='+profile,url]);
  let stderr='',timer;
  chrome.stderr.on('data',b=>{stderr=(stderr+b).slice(-5000);});
  chrome.on('error',e=>finish('Chrome spawn failed: '+e.message));
  chrome.on('exit',code=>finish('Chrome exited before completion: '+code));
  try{
    timer=setTimeout(()=>finish('Timed out waiting for browser completion'),90000);
    const result=await completed;
    if(!result.startsWith('PASS_INFLATE_BROWSER\n'))throw Error(result);
    console.log('REAL_MASCOT_RESULTS',result.slice('PASS_INFLATE_BROWSER\n'.length));
    if(!fs.existsSync(auditPath)||!["polar_bear","highland_cow"].every(n=>fs.existsSync(path.join(path.dirname(auditPath),n+".glb"))))throw Error("Missing visual audit or real GLB files");
    console.log('PASS_INFLATE_BROWSER: polar bear + highland cow, 64/128px topology, head, motion, GLB and contact sheet');
  }catch(e){console.error(e.message,stderr.slice(-1200));process.exitCode=1;}
  finally{
    clearTimeout(timer);if(chrome.exitCode===null)chrome.kill('SIGKILL');server.close();
    // Keep cleanup best effort: browser subprocesses can retain profile files.
    try{fs.rmSync(profile,{recursive:true,force:true,maxRetries:3,retryDelay:100});}catch(e){console.warn('Temporary profile cleanup:',e.message);}
  }
});
