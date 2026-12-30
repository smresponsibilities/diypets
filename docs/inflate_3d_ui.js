/* Browser-only UI; the math core remains independently testable. */
(function studio(){
  "use strict";
  const C=Inflate3D,$=id=>document.getElementById("infl-"+id),panel=$("panel"),editor=$("editor"),canvas=$("view"),ctx=editor.getContext("2d");
  let rgba,mask,brushMask,labels,w,h,parts=[],gpu=[],renderer=null,pivots={},yaw=0,pitch=0,dirty=true,loading=0,active=false,raf=0,drag=null,orbit=null;
  const inflation=C.inflationDefaults.slice();
  function status(s){$("status").textContent=s;}
  const opts=()=>({depth:+$("depth").value,offset:+$("offset").value,infer:$("infer").checked,pivots,inflation});
  function makeCanvas(w,h){const c=document.createElement("canvas");c.width=w;c.height=h;return c;}
  function textureCanvas(data,w,h){const c=makeCanvas(w,h);c.getContext("2d").putImageData(new ImageData(data,w,h),0,0);return c;}
  function redraw(){
    if(!labels)return;
    const c=textureCanvas(rgba,w,h),overlay=new Uint8ClampedArray(rgba);
    for(let i=0;i<labels.length;i++)if(labels[i]!==255){const col=parseInt(C.colors[labels[i]].slice(1),16);overlay.set([col>>16,(col>>8)&255,col&255,100],i*4);}
    ctx.clearRect(0,0,w,h);ctx.drawImage(c,0,0);ctx.drawImage(textureCanvas(overlay,w,h),0,0);
    if($("tool").value==="pivot")for(const part of parts){if(!part.id)continue;const p=screenPivot(part);ctx.fillStyle=C.colors[part.id];ctx.fillRect(p[0]-1.5,p[1]-1.5,3,3);ctx.strokeStyle="#111";ctx.strokeRect(p[0]-1.5,p[1]-1.5,3,3);if(part.id===+$("part").value){ctx.strokeStyle="#fff";ctx.strokeRect(p[0]-2.5,p[1]-2.5,5,5);}}
  }
  function mark(){dirty=true;$("png").disabled=$("glb").disabled=true;status("Mask changed — rebuild the mesh to export.");redraw();}
  function auto(){if(!mask)return;labels=C.segment(mask,w,h,+$("facing").value);pivots={};mark();}
  async function load(src,builtin){
    const token=++loading;status("Loading image…");$("png").disabled=$("glb").disabled=true;dirty=true;
    try{
      const img=new Image();img.src=src;await img.decode();if(token!==loading)return;
      const sw=builtin?Math.floor(img.naturalWidth/9):img.naturalWidth,sh=img.naturalHeight;
      if(!sw||!sh||img.naturalWidth*img.naturalHeight>32000000)throw Error("Image is empty or exceeds 32 megapixels");
      const scale=Math.min(1,128/Math.max(sw,sh)),nw=Math.max(1,Math.round(sw*scale)),nh=Math.max(1,Math.round(sh*scale));
      const temp=makeCanvas(nw,nh),t=temp.getContext("2d");t.imageSmoothingEnabled=false;t.drawImage(img,0,0,sw,sh,0,0,nw,nh);
      const data=t.getImageData(0,0,nw,nh).data,b=C.bounds(C.alphaMask(data),nw,nh);if(!b)throw Error("No opaque pixels found");
      if(b.width<2||b.height<2)throw Error("Mascot must be at least 2×2 opaque pixels");
      const pad=5;w=b.width+pad*2;h=b.height+pad*2;
      const c=makeCanvas(w,h);c.getContext("2d").drawImage(temp,b.l,b.t,b.width,b.height,pad,pad,b.width,b.height);
      rgba=c.getContext("2d").getImageData(0,0,w,h).data;mask=C.alphaMask(rgba);brushMask=C.alphaMask(rgba,1);parts=[];editor.width=w;editor.height=h;
      if(builtin)$("facing").value="-1";auto();rebuild();
    }catch(e){if(token===loading)status(e.message);}
  }
  function point(e){const r=editor.getBoundingClientRect();return [(e.clientX-r.left)*w/r.width-.5,(e.clientY-r.top)*h/r.height-.5];}
  function screenPivot(part){return [part.pivot[0]+w/2-.5,h/2-part.pivot[1]-.5];}
  function movePivot(id,p){
    const part=parts.find(q=>q.id===id),shift=part?.inferred?3:0;
    const next=p.map((v,i)=>Math.max(0,Math.min((i?h:w)-1,v)));
    pivots[id]=[next[0]-shift,next[1]];
    if(part&&!dirty){
      part.pivot[0]=next[0]+.5-w/2;part.pivot[1]=h/2-next[1]-.5;C.refreshClearance(part);
      for(const q of parts)if(q.inferred&&q.id===id+1&&!pivots[q.id]){
        q.pivot[0]=part.pivot[0]+3;q.pivot[1]=part.pivot[1];C.refreshClearance(q);
      }
      status("Pivot updated live · "+part.name);draw(0);redraw();
    }else mark();
  }
  editor.addEventListener("pointerdown",e=>{
    if(!labels)return;e.preventDefault();editor.setPointerCapture(e.pointerId);const p=point(e);let id=+$("part").value;
    if($("tool").value==="pivot"){
      let best=5;
      for(const part of parts){if(!part.id)continue;const q=screenPivot(part),d=Math.hypot(p[0]-q[0],p[1]-q[1]);if(d<best){best=d;id=part.id;}}
      if(!id)return;$("part").value=String(id);drag={id:e.pointerId,kind:"pivot",part:id,p};movePivot(id,p);return;
    }
    drag={id:e.pointerId,kind:"brush",p};C.paint(labels,brushMask,w,h,...p,+$("brush").value,id);mark();
  });
  editor.addEventListener("pointermove",e=>{
    if(!drag||drag.id!==e.pointerId)return;const p=point(e);
    if(drag.kind==="pivot"){movePivot(drag.part,p);return;}
    const a=drag.p,n=Math.max(1,Math.ceil(Math.hypot(p[0]-a[0],p[1]-a[1])));
    for(let i=1;i<=n;i++)C.paint(labels,brushMask,w,h,a[0]+(p[0]-a[0])*i/n,a[1]+(p[1]-a[1])*i/n,+$("brush").value,+$("part").value);
    drag.p=p;mark();
  });
  function finishDrag(){
    const previous=drag;drag=null;
    if(previous?.kind!=="pivot"||dirty||!renderer)return;
    const {gl}=renderer;
    for(const e of gpu){const p=e.part;if(p.id!==previous.part&&!(p.inferred&&p.id===previous.part+1&&!pivots[p.id]))continue;
      C.skinWeights(p);C.refreshClearance(p);gl.bindBuffer(gl.ARRAY_BUFFER,e.buffers[3]);gl.bufferData(gl.ARRAY_BUFFER,p.geometry.weights,gl.STATIC_DRAW);
    }
    draw(0);redraw();
  }
  for(const event of ["pointerup","pointercancel","lostpointercapture"])editor.addEventListener(event,finishDrag);
  $("tool").onchange=$("part").onchange=redraw;
  function initRenderer(){
    const gl=canvas.getContext("webgl",{alpha:true,antialias:false,preserveDrawingBuffer:true,premultipliedAlpha:false});
    if(!gl)throw Error("WebGL unavailable. Enable hardware acceleration.");
    const uint=gl.getExtension("OES_element_index_uint");
    function shader(type,source){const s=gl.createShader(type);gl.shaderSource(s,source);gl.compileShader(s);if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(s));return s;}
    const vs=shader(gl.VERTEX_SHADER,`attribute vec3 aPosition,aNormal;attribute vec2 aUV;attribute vec4 aWeights;
      uniform mat4 rootModel,model;uniform vec2 orbit;uniform float extent;varying vec2 uv;varying vec3 n;
      vec3 rotate(vec3 p){float cy=cos(orbit.x),sy=sin(orbit.x),cx=cos(orbit.y),sx=sin(orbit.y);
      vec3 q=vec3(cy*p.x+sy*p.z,p.y,-sy*p.x+cy*p.z);return vec3(q.x,cx*q.y-sx*q.z,sx*q.y+cx*q.z);}
      void main(){vec4 bind=vec4(aPosition,1.);vec3 p=rotate((aWeights.x*(rootModel*bind)+aWeights.y*(model*bind)).xyz);gl_Position=vec4(p.xy/extent,-p.z/(extent*2.),1.);uv=aUV;n=rotate(aWeights.x*(mat3(rootModel)*aNormal)+aWeights.y*(mat3(model)*aNormal));}`);
    const fs=shader(gl.FRAGMENT_SHADER,`precision mediump float;uniform sampler2D tex;uniform int shade;varying vec2 uv;varying vec3 n;
      void main(){vec3 normal=normalize(n);vec3 color=texture2D(tex,uv).rgb;float l=max(0.,dot(normal,normalize(vec3(-.4,.7,1.))));
      if(shade==1)color*=l>.7?1.:l>.3?.83:.63;else if(shade==2)color=normal*.5+.5;gl_FragColor=vec4(color,1.);}`);
    const program=gl.createProgram();gl.attachShader(program,vs);gl.attachShader(program,fs);gl.linkProgram(program);
    if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(program));
    gl.deleteShader(vs);gl.deleteShader(fs);gl.useProgram(program);gl.enable(gl.DEPTH_TEST);gl.depthFunc(gl.LEQUAL);
    const attrs=Object.fromEntries(["aPosition","aNormal","aUV","aWeights"].map(n=>[n,gl.getAttribLocation(program,n)]));
    const uniforms=Object.fromEntries(["rootModel","model","orbit","extent","shade","tex"].map(n=>[n,gl.getUniformLocation(program,n)]));
    return {gl,uint,attrs,uniforms,program};
  }
  function release(items){if(!renderer)return;const {gl}=renderer;for(const p of items){for(const b of p.buffers)gl.deleteBuffer(b);gl.deleteTexture(p.tex);}}
  function upload(newParts){
    const {gl,uint}=renderer,items=[];
    try{for(const p of newParts){
      const g=p.geometry,entry={part:p,buffers:[],tex:null};items.push(entry);
      function buffer(target,data){const b=gl.createBuffer();entry.buffers.push(b);gl.bindBuffer(target,b);gl.bufferData(target,data,gl.STATIC_DRAW);return b;}
      buffer(gl.ARRAY_BUFFER,g.position);buffer(gl.ARRAY_BUFFER,g.normal);buffer(gl.ARRAY_BUFFER,g.uv);buffer(gl.ARRAY_BUFFER,g.weights);
      const wide=g.position.length/3>65535;if(wide&&!uint)throw Error("Device does not support 32-bit mesh indices");
      buffer(gl.ELEMENT_ARRAY_BUFFER,wide?g.indices:new Uint16Array(g.indices));entry.type=wide?gl.UNSIGNED_INT:gl.UNSIGNED_SHORT;
      const tex=entry.tex=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,tex);gl.pixelStorei(gl.UNPACK_ALIGNMENT,1);
      gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,w,h,0,gl.RGBA,gl.UNSIGNED_BYTE,p.texture);
      for(const k of [gl.TEXTURE_MIN_FILTER,gl.TEXTURE_MAG_FILTER])gl.texParameteri(gl.TEXTURE_2D,k,gl.NEAREST);
      for(const k of [gl.TEXTURE_WRAP_S,gl.TEXTURE_WRAP_T])gl.texParameteri(gl.TEXTURE_2D,k,gl.CLAMP_TO_EDGE);
    }return items;}catch(e){release(items);throw e;}
  }
  function rebuild(){
    if(!labels)return;
    try{
      const t=performance.now(),next=C.build(rgba,labels,w,h,opts()),ms=performance.now()-t;
      if(!renderer)renderer=initRenderer();const items=upload(next);release(gpu);gpu=items;parts=next;dirty=false;
      $("png").disabled=$("glb").disabled=false;
      const inferred=parts.filter(p=>p.inferred).map(p=>p.name);
      redraw();status(parts.length+" closed parts · "+parts.reduce((n,p)=>n+p.geometry.indices.length/3,0).toLocaleString()+" triangles · "+ms.toFixed(1)+" ms build"+(inferred.length?" · inferred: "+inferred.join(", "):""));draw(0);
    }catch(e){status("Build failed: "+e.message);}
  }
  function draw(phase,side=false,mode=$("motion").value,bake=false){
    if(!renderer||!parts.length)return;
    const {gl,attrs,uniforms,program}=renderer,span=Math.max(w,h),extent=span*.78;
    gl.viewport(0,0,canvas.width,canvas.height);gl.clearColor(0,0,0,0);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);gl.useProgram(program);
    gl.uniform2f(uniforms.orbit,side?0:yaw,side?0:pitch);gl.uniform1f(uniforms.extent,extent);gl.uniform1i(uniforms.shade,+$("shade").value);gl.uniform1i(uniforms.tex,0);
    for(const e of gpu){
      const matrices=C.skinMatrices(e.part,mode,phase,span,bake);
      gl.uniformMatrix4fv(uniforms.rootModel,false,matrices.root);gl.uniformMatrix4fv(uniforms.model,false,matrices.limb);
      for(const [i,name] of ["aPosition","aNormal","aUV","aWeights"].entries()){gl.bindBuffer(gl.ARRAY_BUFFER,e.buffers[i]);gl.enableVertexAttribArray(attrs[name]);gl.vertexAttribPointer(attrs[name],i===3?4:i===2?2:3,gl.FLOAT,false,0,0);}
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,e.buffers[4]);gl.activeTexture(gl.TEXTURE0);gl.bindTexture(gl.TEXTURE_2D,e.tex);gl.drawElements(gl.TRIANGLES,e.part.geometry.indices.length,e.type,0);
    }
  }
  function tick(t){if(!active)return;draw($("play").checked?(t%1000)/1000*Math.PI*2:0);raf=requestAnimationFrame(tick);}
  canvas.addEventListener("pointerdown",e=>{canvas.setPointerCapture(e.pointerId);orbit={id:e.pointerId,x:e.clientX,y:e.clientY};});
  canvas.addEventListener("pointermove",e=>{if(!orbit||orbit.id!==e.pointerId)return;yaw+=(e.clientX-orbit.x)*.012;pitch=Math.max(-Math.PI/2,Math.min(Math.PI/2,pitch+(e.clientY-orbit.y)*.012));orbit.x=e.clientX;orbit.y=e.clientY;});
  for(const event of ["pointerup","pointercancel","lostpointercapture"])canvas.addEventListener(event,()=>orbit=null);
  function download(blob,name){const url=URL.createObjectURL(blob),a=document.createElement("a");a.href=url;a.download=name;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);}
  function blob(c){return new Promise((resolve,reject)=>c.toBlob(b=>b?resolve(b):reject(Error("PNG encoding failed")),"image/png"));}
  function bakeSheet(size,mode=$("motion").value){
    const frame=makeCanvas(size,size),f=frame.getContext("2d"),sheet=makeCanvas(size*8,size),s=sheet.getContext("2d");
    f.imageSmoothingEnabled=false;
    const frames=[];
    // A fixed side camera and flat source texture prevent lighting changes on
    // the face. The 3D preview's selected shading is restored after export.
    const shade=$("shade").value;$("shade").value="0";
    try{
      for(let i=0;i<8;i++){
        draw(i*Math.PI/4,true,mode,true);f.clearRect(0,0,size,size);f.drawImage(canvas,0,0,size,size);
        const im=f.getImageData(0,0,size,size);
        for(let j=0;j<im.data.length;j+=4){if(im.data[j+3]<128)im.data.fill(0,j,j+4);else im.data[j+3]=255;}
        if($("outline").checked){
          // Reuse the existing pixel-art lock: only exposed bright pixels
          // receive dark ink; existing dark outlines are not thickened.
          if(typeof applyCrispOutlineLock==="function")applyCrispOutlineLock(im.data,size,size,[27,24,31]);
          else im.data.set(C.outline(im.data,size,size));
          if(i>0)im.data.set(C.repairPinholes(im.data,size,size,frames[0].data));
        }
        frames.push(im);
      }
      function bottom(data){for(let y=size-1;y>=0;y--)for(let x=0;x<size;x++)if(data[(y*size+x)*4+3])return y;return -1;}
      const baseline=Math.min(size-2,Math.max(...frames.map(im=>bottom(im.data))));
      for(let i=0;i<8;i++){
        const im=frames[i],dy=mode==="hop"?0:baseline-bottom(im.data);
        // Whole-frame integer translation only; no resampling or 2D limb edits.
        s.putImageData(im,i*size,dy,0,Math.max(0,-dy),size,Math.min(size,size-dy)-Math.max(0,-dy));
      }
      return sheet;
    }finally{$("shade").value=shade;draw(0);}
  }
  $("png").onclick=async()=>{
    if(dirty||!parts.length)return;
    try{const size=+$("size").value,mode=$("motion").value;download(await blob(bakeSheet(size,mode)),"diypets-"+mode+"-"+size+".png");}
    catch(e){status("PNG export failed: "+e.message);}
  };
  $("glb").onclick=async()=>{
    if(dirty||!parts.length)return;
    try{
      const snapshot=parts.map(p=>({...p,pivot:p.pivot.slice(),geometry:{...p.geometry,joints:p.geometry.joints.slice(),weights:p.geometry.weights.slice()}})),sw=w,sh=h,mode=$("motion").value;
      const pngs=await Promise.all(snapshot.map(async p=>new Uint8Array(await (await blob(textureCanvas(p.texture,sw,sh))).arrayBuffer())));
      download(new Blob([C.glb(snapshot,pngs,sw,sh,mode)],{type:"model/gltf-binary"}),"diypets-"+mode+".glb");
    }catch(e){status("GLB export failed: "+e.message);}
  };
  $("builtin").onchange=()=>load("sprites/"+$("builtin").value+".png",true);
  $("file").onchange=async e=>{const file=e.target.files[0];if(!file)return;const url=URL.createObjectURL(file);try{await load(url,false);}finally{URL.revokeObjectURL(url);e.target.value="";}};
  $("auto").onclick=auto;$("build").onclick=rebuild;$("reset").onclick=()=>{yaw=pitch=0;};$("facing").onchange=auto;
  for(const k of ["depth","offset","infer"])$(k).onchange=()=>{if(labels)mark();};
  C.names.forEach((n,i)=>{const o=document.createElement("option");o.value=i;o.textContent=n;o.style.color=C.colors[i];$("part").append(o);
    const label=document.createElement("label"),range=document.createElement("input"),value=document.createElement("output");
    range.type="range";range.min=".15";range.max="2";range.step=".01";range.value=String(inflation[i]);range.id="infl-c-"+i;value.textContent=range.value;
    label.append(n+" ",range,value);$("part-inflation").append(label);
    range.oninput=()=>{inflation[i]=+range.value;value.textContent=range.value;if(labels)mark();};range.onchange=()=>{if(labels)rebuild();};
  });
  // Read-only capture helpers for the real-mascot browser regression.
  panel.captureInflator=(kind)=>{if(dirty)throw Error("Rebuild first");const old=[$("shade").value,yaw,pitch];try{if(kind==="input")return textureCanvas(rgba,w,h);if(kind==="sheet")return bakeSheet(128,"walk");$("shade").value=kind==="normal"?"2":"1";yaw=kind==="normal"?0:.62;pitch=kind==="normal"?0:.22;draw(0);const c=makeCanvas(canvas.width,canvas.height);c.getContext("2d").drawImage(canvas,0,0);return c;}finally{[$("shade").value,yaw,pitch]=old;draw(0);}};
  panel.inflatorState=()=>({cache:C.cacheStats(),pivots:parts.map(p=>({id:p.id,x:screenPivot(p)[0],y:screenPivot(p)[1],clearance:p.clearance||0,checkedTriangles:p.clearanceTriangles||0,inflation:p.inflation})),w,h});
  const tabs=[$("tab2"),$("tab3")];
  function setTab(on){
    active=on;panel.hidden=!on;document.getElementById("gif-maker").hidden=on;
    tabs.forEach((t,i)=>{t.classList.toggle("active",i===+on);t.setAttribute("aria-selected",String(i===+on));t.tabIndex=i===+on?0:-1;});
    cancelAnimationFrame(raf);
    if(on){if(!rgba)load("sprites/"+$("builtin").value+".png",true);raf=requestAnimationFrame(tick);}
  }
  tabs.forEach((t,i)=>{t.onclick=()=>setTab(Boolean(i));t.onkeydown=e=>{if(["ArrowLeft","ArrowRight","Home","End"].includes(e.key)){e.preventDefault();const j=e.key==="Home"?0:e.key==="End"?1:1-i;setTab(Boolean(j));tabs[j].focus();}};});
  canvas.addEventListener("webglcontextlost",e=>{e.preventDefault();cancelAnimationFrame(raf);renderer=null;gpu=[];dirty=true;$("png").disabled=$("glb").disabled=true;status("WebGL context lost. Rebuild after restoration.");});
  canvas.addEventListener("webglcontextrestored",()=>{if(labels)rebuild();if(active)raf=requestAnimationFrame(tick);});
})();
