function createLiveRuntime(helperSource, sources){
 const H=new Function(helperSource.replace("return {pngTile,pngEncode,decode,render,fixture,patch,enc64};","return {pngTile,pngEncode,decode,render,fixture,patch,enc64,b64,metrics,paletteOf,snapPalette};"))();
 const revisions={heritage:{commit:"7ca9f99340e3b77a42aa52ba1566ea7d321f829b",blob:"dbb403dc4aecbede6d1918df0cbbb31ae81e4644"},shading:{commit:"8973bfa01473459d5d19ed82834e9eaff3b7f9ab",blob:"73695feb4909f8b855584f1d6a2c3760c5e2508e"},main:{commit:"d0e00ba3ca64f8c00ab513d0bd969828c46032e5",blob:"56fb8981a672484c37db977561c0ab4ebea2423f"}};
 const cleaner="5a786e0bb474d0be071a3a7f4d90d865c5201f2e";
 const techs={bone_fk:"Bone-FK",rigid_3pass:"Rigid-Bone 3P",geodesic_mls:"Geodesic MLS"};
 const candidates=[];
 function add(id,revision,level,tech){candidates.push({id,revision,...revisions[revision],level,tech,engine:techs[tech],cleaner:level===5?cleaner:null})}
 for(const [id,rev] of [["7ca9f99","heritage"],["8973bfa","shading"],["main","main"]])for(const tech of Object.keys(techs).filter(t=>rev==="main"||t!=="bone_fk"))add(id+"-"+tech,rev,0,tech);
 for(let i=1;i<=5;i++)for(const tech of Object.keys(techs).filter(t=>i!==5||t!=="bone_fk"))add("IMP-"+i+"-"+tech,i===5?"heritage":"main",i,tech);
 const cache=new Map();
 function apiFor(c){const k=c.blob+"|"+c.level;if(cache.has(k))return cache.get(k);let s=sources[c.blob];if(!s)throw Error("Missing source "+c.blob);
 s+="\nif(typeof module!=='undefined'){module.exports.computeGeodesicSkinning=computeGeodesicSkinning;module.exports.computeAnimatedPins=computeAnimatedPins;}";
 const result=H.patch(s,c.level===5?4:c.level,24,c.level===5?sources[cleaner]:null);cache.set(k,result);return result;}
 function validateInput(input){const w=input.w,h=input.h,raw=new Uint8ClampedArray(input.rgba);if(!Number.isInteger(w)||!Number.isInteger(h)||w<3||h<3||w>256||h>256||raw.length!==w*h*4)throw Error("Invalid sprite dimensions (3–256 pixels)");let opaque=0;for(let i=3;i<raw.length;i+=4){if(raw[i]!==0&&raw[i]!==255)throw Error("Source alpha must be binary");if(raw[i])opaque++;}if(opaque<8)throw Error("Sprite is nearly empty");return raw;}
 const roles={head:"head",chest:"chest/root",pelvis:"pelvis",tail:"tail",fl:"front-left foot",fr:"front-right foot",bl:"rear-left foot",br:"rear-right foot",l_hand:"left hand",r_hand:"right hand",wing:"wing"};
 function role(p){return roles[p.id]||(p.id.startsWith("spine_")?"spine":p.id.startsWith("custom_")?"anchor":p.id)}
 function parents(pins,body){let ids=new Set(pins.map(p=>p.id)),root=ids.has("chest")?"chest":pins[0]?.id;return pins.map((p,i)=>{let par=null;if(body==="crawler"){par=i?pins[i-1].id:null;}else if(p.id!==root){par=["tail","bl","br"].includes(p.id)&&ids.has("pelvis")?"pelvis":root;}return {...p,role:body==="biped"&&p.id==="fl"?"left foot":body==="biped"&&p.id==="br"?"right foot":role(p),parent_id:par};});}
 function rigFor(input,c){const raw=validateInput(input),{api,changes}=apiFor(c),rig=api.buildAutoRig(raw,input.w,input.h,false,input.archetype||"auto");if(input.facing==="right")rig.facesLeft=false;else if(input.facing==="left")rig.facesLeft=true;return {api,rig,changes};}
 const canonical=candidates.find(c=>c.id==="IMP-2-bone_fk");
 function encodePng(raw,w,h){return H.enc64(H.pngEncode(raw,w,h))}
 function auto(input){const {rig}=rigFor(input,canonical);return {w:rig.w,h:rig.h,nativeW:rig.nativeW,nativeH:rig.nativeH,bbox:rig.bbox,archetype:rig.bodyType,facing:rig.facesLeft?"left":"right",pins:parents(rig.pins,rig.bodyType),png:encodePng(rig.grid,rig.w,rig.h)};}
 function applyPins(rig,api,spec){if(!spec||!Array.isArray(spec.pins)||!spec.bbox)throw Error("Missing shared rig");if(spec.archetype!==rig.bodyType)throw Error("Incompatible archetype");const b=spec.bbox,d=rig.bbox,defaults=rig.pins,ids=new Set(defaults.map(p=>p.id)),incoming=new Set(spec.pins.map(p=>p.id));if(incoming.size!==spec.pins.length||spec.pins.length>24||!defaults.every(p=>incoming.has(p.id)))throw Error("Shared pin schema incompatible or required native pin missing");
 const normalized=spec.pins.map(p=>{if(!Number.isFinite(p.x)||!Number.isFinite(p.y)||p.x<0||p.y<0||p.x>=spec.w||p.y>=spec.h||(!ids.has(p.id)&&!/^custom_[0-9]+$/.test(p.id)))throw Error("Invalid shared pin "+p.id);let x=d.minX+(p.x-b.minX)*Math.max(1,d.bw-1)/Math.max(1,b.bw-1),y=d.minY+(p.y-b.minY)*Math.max(1,d.bh-1)/Math.max(1,b.bh-1);const native=defaults.find(q=>q.id===p.id);return {...(native||{id:p.id,label:p.id,color:"#e6b4ff"}),x:Math.max(0,Math.min(rig.w-1,x)),y:Math.max(0,Math.min(rig.h-1,y))};});
 if(spec.pins.some((p,i)=>p.parent_id!==parents(normalized,rig.bodyType)[i].parent_id))throw Error("Custom parent topology incompatible with engine");
 rig.pins=normalized;rig.geo=api.computeGeodesicSkinning(rig.grid,rig.w,rig.h,rig.pins);return rig;}
 function render(input,id,action,spec){const c=candidates.find(c=>c.id===id);if(!c)throw Error("Unknown renderer");if(!["walk","run","breathe","hop","wave"].includes(action))throw Error("Unknown action");
 const clock=typeof performance!=="undefined"?()=>performance.now():()=>Date.now(),start=clock(),{api,rig,changes}=rigFor(input,c);if(spec)applyPins(rig,api,spec);let palette=H.paletteOf(rig.grid),frames=[],stats=[],poses=[],novel=new Set(),w=rig.w,h=rig.h;
 for(let i=0;i<8;i++){let a=new Uint8ClampedArray(api.renderRiggedFrame(rig,action,i,8,c.tech));if(a.length!==w*h*4)throw Error("Invalid output shape");if(c.level>=2)H.snapPalette(a,palette);let m=H.metrics(a,rig,palette);if(!m.area)throw Error("Blank frame "+i);for(let rgb of m.newColors)novel.add(rgb);stats.push({area:m.area,low:m.low,border:m.border,novel:m.newPixels,hole:m.holePixels,islands:m.islands,holes:m.holes,rear:m.rear});frames.push(a);poses.push(api.computeAnimatedPins(rig,action,i,8,1));}
 let strip=new Uint8ClampedArray(w*h*8*4);for(let y=0;y<h;y++)for(let i=0;i<8;i++)strip.set(frames[i].subarray(y*w*4,(y+1)*w*4),(y*w*8+i*w)*4);
 const rear=stats.map(s=>s.rear),low=stats.map(s=>s.low),png=encodePng(strip,w*8,h);
 return {...c,changes,w,h,bbox:rig.bbox,facesLeft:rig.facesLeft,archetype:rig.bodyType,pins:parents(rig.pins,rig.bodyType),poses,source:encodePng(rig.grid,w,h),png,frames:stats,metrics:{border:stats.reduce((s,f)=>s+f.border.length,0),newRGB:novel.size,holes:stats.reduce((s,f)=>s+f.holes,0),islands:Math.max(...stats.map(s=>s.islands)),jitter:Math.max(...low)-Math.min(...low),rearMin:Math.min(...rear)-rear[0],rearMax:Math.max(...rear)-rear[0]},renderMs:clock()-start};
 }
 function fixture(type){const t=H.fixture(type);return {w:t.w,h:t.h,rgba:Array.from(t.raw)}}
 function tile(xml){const t=H.pngTile(xml);return {w:t.w,h:t.h,rgba:Array.from(t.raw)}}
 function gif(card){const {api}=apiFor(canonical),d=H.decode(H.b64(card.png)),frames=[];for(let i=0;i<8;i++){let a=new Uint8ClampedArray(card.w*card.h*4);for(let y=0;y<card.h;y++)a.set(d.out.subarray((y*d.w+i*card.w)*4,(y*d.w+(i+1)*card.w)*4),y*card.w*4);frames.push(a)}return H.enc64(api.encodeGif89a(frames,card.w,card.h,12,true));}
 return {candidates,auto,render,fixture,tile,gif};
}