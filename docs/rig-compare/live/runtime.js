
function instrumentLabSource(s){
 const prelude = `let __labTune={stride:1,bend:1,wiggle:1},__labAction="",__labFront=false,__labTrace=null,__labRig=null,__labOwner=-1;
function __labPose(rig,fx,fi,n,amp){
 const a=__labAction||fx,t=2*Math.PI*fi/n,b=rig.bbox,dir=rig.facesLeft?-1:1,scale=amp||1;
 return rig.pins.map(p=>{let dx=0,dy=0;
 if(__labFront&&["idle_bounce","head_bob","wave"].includes(a)){
  const bounce=-Math.max(0,Math.sin(t))*Math.max(1.4,b.bh*.055);
  if(a==="idle_bounce"){dy=bounce*(p.id==="head"?1.2:p.id==="chest"?.9:p.id==="pelvis"?.5:0.15);}
  else if(a==="head_bob"){if(p.id==="head"){dy=Math.sin(t)*Math.max(1.5,b.bh*.055);dx=Math.cos(t)*Math.max(.8,b.bw*.018);}else if(p.id==="chest")dy=Math.sin(t)*.7;}
  else {if(p.id==="l_hand"||p.id==="fl"){dx=Math.sin(t*2)*Math.max(1.8,b.bw*.07);dy=-Math.max(0,Math.sin(t))*Math.max(2,b.bh*.15);}else if(p.id==="head")dy=Math.sin(t)*.8;}
 }else if(rig.bodyType==="bird"){
  const k=a==="run"?2:a==="breathe"?.2:1,phase=t*(a==="run"?2:1),flap=Math.sin(phase),lift=-Math.sin(t)*Math.max(1.6,b.bh*.07)*(a==="breathe"?.6:1);
  dy=lift;if(p.id==="wing"){dy+=flap*Math.max(3,b.bh*.22)*k;dx=-dir*Math.cos(phase)*1.4*k;}if(p.id==="tail")dy-=flap*1.5*k;
 }else if(rig.bodyType==="swimmer"){
  const k=a==="run"?1.65:a==="breathe"?.28:1,phase=t*(a==="run"?2:1),buoy=Math.sin(t)*Math.max(1,b.bh*.045);
  const lag=p.id==="tail"?2.1:p.id==="pelvis"?1.1:p.id==="chest"?.4:0;
  const gain=p.id==="tail"?Math.max(2.7,b.bh*.23):p.id==="pelvis"?Math.max(1.4,b.bh*.09):.45;
  dy=buoy+Math.sin(phase-lag)*gain*k;if(p.id==="tail")dx=-dir*Math.cos(phase-lag)*1.4*k;
 }
 if(["head","tail","wing"].includes(p.id)&&__labTune.wiggle!==1){let wiggle=(__labTune.wiggle-1)*Math.sin(t*2-.7);dy+=wiggle*Math.max(.5,b.bh*.025);}
 return {id:p.id,x:p.x+dx*scale,y:p.y+dy*scale};});
}
function __labCustom(rig){return (__labFront&&["idle_bounce","head_bob","wave"].includes(__labAction))||(__labTune.fixAquatic&&["bird","swimmer"].includes(rig.bodyType)&&["walk","run","breathe"].includes(__labAction));}
function __labTriangle(ax,ay,bx,by,cx,cy){
 if(!__labTrace)return;const tr=__labTrace,w=tr.mw,h=tr.mh;
 function line(x,y,u,v){x*=2;y*=2;u*=2;v*=2;const n=Math.min(2048,Math.max(1,Math.ceil(Math.max(Math.abs(u-x),Math.abs(v-y)))));for(let i=0;i<=n;i++){let xx=Math.round(x+(u-x)*i/n),yy=Math.round(y+(v-y)*i/n);if(xx>=0&&xx<w&&yy>=0&&yy<h){let p=(yy*w+xx)*4;tr.mesh[p]=40;tr.mesh[p+1]=235;tr.mesh[p+2]=255;tr.mesh[p+3]=210;}}}
 line(ax,ay,bx,by);line(bx,by,cx,cy);line(cx,cy,ax,ay);tr.triangles++;
}
function __labSample(dst,sx,sy){
 if(!__labTrace||!__labRig)return;const r=__labRig,x=Math.max(0,Math.min(r.w-1,Math.floor(sx))),y=Math.max(0,Math.min(r.h-1,Math.floor(sy))),i=y*r.w+x;
 __labTrace.owners[dst]=__labOwner>=0?__labOwner:r.grid[i*4+3]?r.geo.domPin[i]:-1;
}
function __labBegin(rig,trace,tune,action,front){__labRig=rig;__labTune=tune;__labAction=action;__labFront=front;__labOwner=-1;__labTrace=trace?{w:rig.w,h:rig.h,mw:rig.w*2,mh:rig.h*2,mesh:new Uint8ClampedArray(rig.w*rig.h*16),owners:new Int16Array(rig.w*rig.h).fill(-1),dy:0,triangles:0}:null;}
`;
 // All instrumentation lives only in dynamically compiled isolated adapters.
 s=prelude+"\n"+s;
 s=s.replace("function computeAnimatedPins(rig, fx, frameIdx, totalFrames, ampScaleOpt) {","function computeAnimatedPins(rig, fx, frameIdx, totalFrames, ampScaleOpt) {\n if(__labCustom(rig))return __labPose(rig,fx,frameIdx,totalFrames,typeof ampScaleOpt==='number'?ampScaleOpt:__labTune.stride);");
 s=s.replaceAll("let ampScale = 1.0;","let ampScale = __labTune.stride;");
 s=s.replace(/const blendR = ([\d.]+);/g,"const blendR = $1 * __labTune.bend;").replace(/const blendZone = ([\d.]+);/g,"const blendZone = $1 * __labTune.bend;");
 s=s.replaceAll("computeSpringFollowThrough(primaryDeltas, 0.34, 0.62)","computeSpringFollowThrough(primaryDeltas, 0.17+0.17*__labTune.wiggle, 0.78-0.16*__labTune.wiggle)").replaceAll("computeSpringFollowThrough(primaryDeltas, 0.46, 0.52)","computeSpringFollowThrough(primaryDeltas, 0.23+0.23*__labTune.wiggle, 0.70-0.18*__labTune.wiggle)");
 for(const k of ["st.dx * 0.9","st.dy * 1.15","sh.dx * 0.35","sh.dy * 0.45","st.dx * 0.5","st.dy * 0.65"])s=s.replaceAll(k,"("+k+")*__labTune.wiggle");
 // Explicit distinct FK bird/swimmer cycles, plus new front-facing motions. Native historical defaults remain intact.
 s=s.replace("    localDx[i] = dx;","    if(__labCustom(rig)){const p=__labPose(rig,fx,frameIdx,totalFrames,amp)[i],parent=parentOf[i],q=parent>=0?__labPose(rig,fx,frameIdx,totalFrames,amp)[parent]:null;dx=p.x-pins[i].x-(q?q.x-pins[parent].x:0);dy=p.y-pins[i].y-(q?q.y-pins[parent].y:0);ang=0;if(bodyType==='bird'&&id==='wing')ang=-dir*Math.sin(phase*(__labAction==='run'?2:1))*(__labAction==='breathe'?.08:__labAction==='run'?.65:.35)*amp;if(bodyType==='swimmer'&&id==='tail')ang=Math.sin(phase*(__labAction==='run'?2:1)-2)*(__labAction==='breathe'?.08:__labAction==='run'?.5:.25)*amp;}\n    if((id==='tail'||id==='head'||id==='wing')&&__labTune.wiggle!==1)ang+=Math.sin(phase*2-.6)*.12*(__labTune.wiggle-1)*amp;\n    localDx[i] = dx;");
 function traceFunction(name,write,coords,sample){let a=s.indexOf("function "+name+"(");if(a<0)return;let b=s.indexOf("\n}",a)+2;if(b<=a)throw Error("Unclosed "+name);let f=s.slice(a,b),brace=f.indexOf("{");if(!f.includes(write))throw Error("Trace write missing "+name);f=f.slice(0,brace+1)+"\n let __labHit=false;"+f.slice(brace+1);f=f.replace(write,write+"\n if(__labTrace){__labHit=true;"+sample+"}");f=f.slice(0,-1)+"\n if(__labHit)__labTriangle("+coords+");\n}";s=s.slice(0,a)+f+s.slice(b);}
 traceFunction("rasterizeTriEpx","zBuf[dstIdx] = depth;","ax,ay,bx,by,cx,cy","__labSample(dstIdx,ex/factor,ey/factor);");
 traceFunction("rasterizeTriCleanEdge","zBuf[idx] = depth;","x0,y0,x1,y1,x2,y2","__labSample(idx,(sp/4)%w,Math.floor(sp/4/w));");
 s=s.replaceAll("const bi = drawOrder[di];","const bi = drawOrder[di]; __labOwner=bi;");
 s=s.replaceAll("const drawLimbPass = (targetPinIdx, depth) => {","const drawLimbPass = (targetPinIdx, depth) => { __labOwner=targetPinIdx;");
 s=s.replaceAll("// Pass 2: Full Torso","__labOwner=-1; // Pass 2: Full Torso");
 s=s.replaceAll("finalOut = aligned;","finalOut = aligned; if(__labTrace)__labTrace.dy+=shift;");
 s+="\nif(typeof module!=='undefined'){module.exports.labBegin=__labBegin;module.exports.labTrace=()=>__labTrace;}";
 return s;
}

function createLiveRuntime(helperSource, sources, extensions={}){
 const H=new Function(helperSource.replace("return {pngTile,pngEncode,decode,render,fixture,patch,enc64};","return {pngTile,pngEncode,decode,render,fixture,patch,enc64,b64,metrics,paletteOf,snapPalette};"))();
 const revisions={heritage:{commit:"7ca9f99340e3b77a42aa52ba1566ea7d321f829b",blob:"dbb403dc4aecbede6d1918df0cbbb31ae81e4644"},shading:{commit:"8973bfa01473459d5d19ed82834e9eaff3b7f9ab",blob:"73695feb4909f8b855584f1d6a2c3760c5e2508e"},main:{commit:"d0e00ba3ca64f8c00ab513d0bd969828c46032e5",blob:"56fb8981a672484c37db977561c0ab4ebea2423f"}};
 const cleaner="5a786e0bb474d0be071a3a7f4d90d865c5201f2e";
 const techs={bone_fk:"Bone-FK",rigid_3pass:"Rigid-Bone 3P",geodesic_mls:"Geodesic MLS",harmonic_dqs:"Harmonic DQS",fabrik_ik:"FABRIK IK",layered_inpaint:"Layered Inpaint",complementary_dyn:"Complementary Dyn",arap_2d:"ARAP 2D",cleanedge_rot:"CleanEdge",parallax_25d:"2.5D Parallax",sota_hybrid:"SOTA Hybrid"};const core=["bone_fk","rigid_3pass","geodesic_mls"];
 const candidates=[];
 function add(id,revision,level,tech){candidates.push({id,revision,...revisions[revision],level,tech,engine:techs[tech],cleaner:level===5?cleaner:null})}
 for(const [id,rev] of [["7ca9f99","heritage"],["8973bfa","shading"],["main","main"]])for(const tech of (rev==="main"?Object.keys(techs):core.filter(t=>t!=="bone_fk")))add(id+"-"+tech,rev,0,tech);
 for(let i=1;i<=5;i++)for(const tech of core.filter(t=>i!==5||t!=="bone_fk"))add("IMP-"+i+"-"+tech,i===5?"heritage":"main",i,tech);
 candidates.push({id:"PRESEALED-2L-MLS",revision:"main",...revisions.main,level:3,tech:"presealed_mls",engine:"Pre-Sealed Two-Layer Geodesic MLS",cleaner:null,extension:"presealed"});
 const cache=new Map();
 function apiFor(c){const k=c.blob+"|"+c.level+(c.extension?"|"+c.extension:"");if(cache.has(k))return cache.get(k);let s=sources[c.blob];if(!s)throw Error("Missing source "+c.blob);
 s=s.replace("return { grid, epx, w, h, nativeW, nativeH, isHiResNative,","return { grid, epx, w, h, nativeW, nativeH, blockScale, isHiResNative,");
 if(c.extension&&extensions[c.extension])s=s.replace("const rawBlock = detectNativeBlockScale(rgba, w, h, bb);","const rawBlock = Math.max(detectNativeBlockScale(rgba, w, h, bb), detectNativeGridScaleRuns(rgba, w, h, bb));")+"\n"+extensions[c.extension];
 s+="\nif(typeof module!=='undefined'){module.exports.computeGeodesicSkinning=computeGeodesicSkinning;module.exports.computeAnimatedPins=computeAnimatedPins;if(typeof renderPresealedMlsFrame==='function')module.exports.renderPresealedMlsFrame=renderPresealedMlsFrame;if(typeof detectNativeGridScaleRuns==='function')module.exports.detectNativeGridScaleRuns=detectNativeGridScaleRuns;}";
 s=instrumentLabSource(s);const result=H.patch(s,c.level===5?4:c.level,24,c.level===5?sources[cleaner]:null);cache.set(k,result);return result;}
 function validateInput(input){const w=input.w,h=input.h,raw=new Uint8ClampedArray(input.rgba);if(!Number.isInteger(w)||!Number.isInteger(h)||w<3||h<3||w>256||h>256||raw.length!==w*h*4)throw Error("Invalid sprite dimensions (3–256 pixels)");let opaque=0;for(let i=3;i<raw.length;i+=4){if(raw[i]!==0&&raw[i]!==255)throw Error("Source alpha must be binary");if(raw[i])opaque++;}if(opaque<8)throw Error("Sprite is nearly empty");return raw;}
 const roles={head:"head",chest:"chest/root",pelvis:"pelvis",tail:"tail",fl:"front-left foot",fr:"front-right foot",bl:"rear-left foot",br:"rear-right foot",l_hand:"left hand",r_hand:"right hand",wing:"wing"};
 function role(p){return roles[p.id]||(p.id.startsWith("spine_")?"spine":p.id.startsWith("custom_")?"anchor":p.id)}
 function parents(pins,body){let ids=new Set(pins.map(p=>p.id)),root=ids.has("chest")?"chest":pins[0]?.id;return pins.map((p,i)=>{let par=null;if(body==="crawler"){par=i?pins[i-1].id:null;}else if(p.id!==root){par=["tail","bl","br"].includes(p.id)&&ids.has("pelvis")?"pelvis":root;}return {...p,role:body==="biped"&&p.id==="fl"?"left foot":body==="biped"&&p.id==="br"?"right foot":role(p),parent_id:par};});}
 function rigFor(input,c){const raw=validateInput(input),{api,changes}=apiFor(c),rig=api.buildAutoRig(raw,input.w,input.h,false,input.archetype||"auto");if(input.facing==="right")rig.facesLeft=false;else if(input.facing==="left")rig.facesLeft=true;return {api,rig,changes};}
 const canonical=candidates.find(c=>c.id==="IMP-2-bone_fk");
 function encodePng(raw,w,h){return H.enc64(H.pngEncode(raw,w,h))}
 function auto(input){const {rig}=rigFor(input,canonical);return {w:rig.w,h:rig.h,nativeW:rig.nativeW,nativeH:rig.nativeH,blockScale:rig.blockScale||1,bbox:rig.bbox,archetype:rig.bodyType,facing:rig.facesLeft?"left":"right",pins:parents(rig.pins,rig.bodyType),png:encodePng(rig.grid,rig.w,rig.h)};}
 function applyPins(rig,api,spec){if(!spec||!Array.isArray(spec.pins)||!spec.bbox)throw Error("Missing shared rig");if(spec.archetype!==rig.bodyType)throw Error("Incompatible archetype");const b=spec.bbox,d=rig.bbox,defaults=rig.pins,ids=new Set(defaults.map(p=>p.id)),incoming=new Set(spec.pins.map(p=>p.id));if(incoming.size!==spec.pins.length||spec.pins.length>24||!defaults.every(p=>incoming.has(p.id)))throw Error("Shared pin schema incompatible or required native pin missing");
 const normalized=spec.pins.map(p=>{if(!Number.isFinite(p.x)||!Number.isFinite(p.y)||p.x<0||p.y<0||p.x>=spec.w||p.y>=spec.h||(!ids.has(p.id)&&!/^custom_[0-9]+$/.test(p.id)))throw Error("Invalid shared pin "+p.id);let x=d.minX+(p.x-b.minX)*Math.max(1,d.bw-1)/Math.max(1,b.bw-1),y=d.minY+(p.y-b.minY)*Math.max(1,d.bh-1)/Math.max(1,b.bh-1);const native=defaults.find(q=>q.id===p.id);return {...(native||{id:p.id,label:p.id,color:"#e6b4ff"}),x:Math.max(0,Math.min(rig.w-1,x)),y:Math.max(0,Math.min(rig.h-1,y))};});
 if(spec.pins.some((p,i)=>p.parent_id!==parents(normalized,rig.bodyType)[i].parent_id))throw Error("Custom parent topology incompatible with engine");
 rig.pins=normalized;rig.geo=api.computeGeodesicSkinning(rig.grid,rig.w,rig.h,rig.pins);return rig;}
 function render(input,id,action,spec,options={}){const c=candidates.find(c=>c.id===id);if(!c)throw Error("Unknown renderer");if(!["walk","run","breathe","hop","wave","sleep","sit","idle_bounce","head_bob"].includes(action))throw Error("Unknown action");
 const clock=typeof performance!=="undefined"?()=>performance.now():()=>Date.now(),start=clock(),{api,rig,changes}=rigFor(input,c);if(spec)applyPins(rig,api,spec);let palette=H.paletteOf(rig.grid),frames=[],stats=[],poses=[],novel=new Set(),w=rig.w,h=rig.h,debug=[],clamp=(n,d,lo,hi)=>Number.isFinite(n)?Math.max(lo,Math.min(hi,n)):d,tune={stride:clamp(options.stride,1,.3,2),bend:clamp(options.bend,1,.4,2),wiggle:clamp(options.wiggle,1,0,2),fixAquatic:c.level>0},front=options.front||["idle_bounce","head_bob"].includes(action),nativeAction=action==="sit"?"sleep":action==="idle_bounce"?"breathe":action==="head_bob"?"wave":action;
 for(let i=0;i<8;i++){api.labBegin(rig,!!options.trace,tune,action,front);const frameFn=c.tech==="presealed_mls"?api.renderPresealedMlsFrame:api.renderRiggedFrame;if(typeof frameFn!=="function")throw Error("Missing renderer "+c.tech);let a=new Uint8ClampedArray(frameFn(rig,nativeAction,i,8,c.tech));if(a.length!==w*h*4)throw Error("Invalid output shape");if(c.level>=2)H.snapPalette(a,palette);let m=H.metrics(a,rig,palette);if(!m.area)throw Error("Blank frame "+i);for(let rgb of m.newColors)novel.add(rgb);stats.push({area:m.area,low:m.low,border:m.border,novel:m.newPixels,hole:m.holePixels,islands:m.islands,holes:m.holes,rear:m.rear});frames.push(a);poses.push(api.computeAnimatedPins(rig,nativeAction,i,8,tune.stride));if(options.trace)debug.push(traceImages(api.labTrace(),a,rig));}
 let layers=null;
 if(options.layers&&c.tech==="presealed_mls"&&rig._presealedMlsLayers){const ly=rig._presealedMlsLayers;layers={torso:encodePng(ly.torso,w,h),limbs:encodePng(ly.limbs,w,h),fgPins:ly.fgIds,blockScale:ly.blockScale||1};}
 let strip=new Uint8ClampedArray(w*h*8*4);for(let y=0;y<h;y++)for(let i=0;i<8;i++)strip.set(frames[i].subarray(y*w*4,(y+1)*w*4),(y*w*8+i*w)*4);
 const rear=stats.map(s=>s.rear),low=stats.map(s=>s.low),png=encodePng(strip,w*8,h);
 return {...c,changes,w,h,action,nativeAction,tune,front,debug:options.trace?debug:null,layers,blockScale:rig.blockScale||1,bbox:rig.bbox,facesLeft:rig.facesLeft,archetype:rig.bodyType,pins:parents(rig.pins,rig.bodyType),poses,source:encodePng(rig.grid,w,h),png,frames:stats,metrics:{border:stats.reduce((s,f)=>s+f.border.length,0),newRGB:novel.size,holes:stats.reduce((s,f)=>s+f.holes,0),islands:Math.max(...stats.map(s=>s.islands)),jitter:Math.max(...low)-Math.min(...low),rearMin:Math.min(...rear)-rear[0],rearMax:Math.max(...rear)-rear[0]},renderMs:clock()-start};
 }
 function fixture(type){const t=H.fixture(type);return {w:t.w,h:t.h,rgba:Array.from(t.raw)}}
 function tile(xml){const t=H.pngTile(xml);return {w:t.w,h:t.h,rgba:Array.from(t.raw)}}
 function decodePng(bytes){const d=H.decode(bytes instanceof Uint8Array?bytes:new Uint8Array(bytes));return {w:d.w,h:d.h,rgba:Array.from(d.out)};}
 function gif(card){const {api}=apiFor(canonical),d=H.decode(H.b64(card.png)),frames=[];for(let i=0;i<8;i++){let a=new Uint8ClampedArray(card.w*card.h*4);for(let y=0;y<card.h;y++)a.set(d.out.subarray((y*d.w+i*card.w)*4,(y*d.w+(i+1)*card.w)*4),y*card.w*4);frames.push(a)}return H.enc64(api.encodeGif89a(frames,card.w,card.h,12,true));}
 
 function traceImages(tr,a,rig){const w=rig.w,h=rig.h,own=new Uint8ClampedArray(w*h*4),mesh=new Uint8ClampedArray(tr.mesh.length);const colors=["#ff6384","#38bdf8","#facc15","#34d399","#c084fc","#fb923c","#f472b6","#a3e635","#22d3ee","#818cf8","#f87171","#e879f9"];let unknown=0;for(let y=0;y<h;y++)for(let x=0;x<w;x++){let i=y*w+x,j=(y-tr.dy)*w+x;if(!a[i*4+3])continue;let pin=y-tr.dy>=0&&y-tr.dy<h?tr.owners[j]:-1,c=pin>=0?parseInt(colors[pin%colors.length].slice(1),16):0x9299a5;if(pin<0)unknown++;own.set([c>>16,(c>>8)&255,c&255,220],i*4);}for(let y=0;y<tr.mh;y++){let sy=y-tr.dy*2;if(sy>=0&&sy<tr.mh)mesh.set(tr.mesh.subarray(sy*tr.mw*4,(sy+1)*tr.mw*4),y*tr.mw*4);}return {mesh:encodePng(mesh,tr.mw,tr.mh),ownership:encodePng(own,w,h),triangles:tr.triangles,unknown,colors:rig.pins.map((p,i)=>({id:p.id,color:colors[i%colors.length]}))};}
 function zip(files){const enc=s=>{let a=[];for(const ch of s){let n=ch.codePointAt(0);if(n<128)a.push(n);else if(n<2048)a.push(192|n>>6,128|n&63);else if(n<65536)a.push(224|n>>12,128|n>>6&63,128|n&63);else a.push(240|n>>18,128|n>>12&63,128|n>>6&63,128|n&63);}return Uint8Array.from(a);},crc=a=>{let c=0xffffffff;for(let b of a){c^=b;for(let i=0;i<8;i++)c=(c>>>1)^((c&1)?0xedb88320:0);}return(c^0xffffffff)>>>0;},parts=[],central=[];let offset=0,centralLen=0;const header=(n,values)=>{let a=new Uint8Array(n),v=new DataView(a.buffer);for(let [i,x,b] of values)b===2?v.setUint16(i,x,true):v.setUint32(i,x,true);return a;};for(let [name,data] of files){let fn=enc(name),bytes=typeof data==="string"?enc(data):data,c=crc(bytes),local=header(30,[[0,0x04034b50],[4,20,2],[14,c],[18,bytes.length],[22,bytes.length],[26,fn.length,2]]),dir=header(46,[[0,0x02014b50],[4,20,2],[6,20,2],[16,c],[20,bytes.length],[24,bytes.length],[28,fn.length,2],[42,offset]]);parts.push(local,fn,bytes);central.push(dir,fn);offset+=local.length+fn.length+bytes.length;centralLen+=dir.length+fn.length;}let end=header(22,[[0,0x06054b50],[8,files.length,2],[10,files.length,2],[12,centralLen],[16,offset]]),out=new Uint8Array(offset+centralLen+22),p=0;for(let a of [...parts,...central,end]){out.set(a,p);p+=a.length;}return H.enc64(out);}
 function pack(cards,spec){if(!Array.isArray(cards)||!cards.length||cards.length>12)throw Error("Invalid action pack");const w=cards[0].w,h=cards[0].h;if(cards.some(c=>c.w!==w||c.h!==h))throw Error("Action dimensions differ");let sheet=new Uint8ClampedArray(w*h*8*cards.length*4),files=[];for(let [i,c] of cards.entries()){if(!["walk","run","breathe","hop","wave","sleep","sit","idle_bounce","head_bob"].includes(c.action))throw Error("Invalid action");let d=H.decode(H.b64(c.png));sheet.set(d.out,i*w*h*8*4);files.push(["actions/"+c.action+".png",H.b64(c.png)]);}let png=encodePng(sheet,w*8,h*cards.length),animations=cards.map((c,i)=>'<Animation id="'+(i+1)+'" name="'+c.action+'"><Sequence repeat="0">'+Array.from({length:8},(_,j)=>'<Frame>'+(i*8+j)+'</Frame>').join("")+'</Sequence></Animation>');let idle=cards.findIndex(c=>["breathe","idle_bounce"].includes(c.action));if(idle<0)idle=0;animations.push('<Animation id="'+(cards.length+1)+'" name="idle"><Sequence repeat="0">'+Array.from({length:8},(_,j)=>'<Frame>'+(idle*8+j)+'</Frame>').join("")+'</Sequence></Animation>');if(!cards.some(c=>c.action==="walk"))animations.push('<Animation id="'+(cards.length+2)+'" name="walk"><Sequence repeat="0">'+Array.from({length:8},(_,j)=>'<Frame>'+j+'</Frame>').join("")+'</Sequence></Animation>');let xml='<?xml version="1.0" encoding="utf-8"?><Animations><Header><Title>Live Rig Lab Pet</Title><Author>DIYPets</Author><Version>1.0</Version></Header><Image><TilesX>8</TilesX><TilesY>'+cards.length+'</TilesY><Png>'+png+'</Png></Image>'+animations.join("")+'</Animations>';files.push(["deskpet.xml",xml],["sprite-spec-v1.json",JSON.stringify(spec,null,2)],["sheet.png",H.b64(png)],["README.txt","Extract deskpet.xml and import it using DIYPets. Eight frames per action; idle alias included. Front-only packs use the first action as a walk compatibility alias. Desktop import is not certified by this export."]);return zip(files);}

 return {candidates,auto,render,fixture,tile,gif,pack,decodePng};
}