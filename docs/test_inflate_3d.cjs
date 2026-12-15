// Run: node docs/test_inflate_3d.cjs
const C = require('./inflate_3d.js');
function auditGLB(buffer){
  const assert=(ok,msg)=>{if(!ok)throw Error("GLB audit: "+msg);},d=new DataView(buffer),bytes=new Uint8Array(buffer);
  assert(buffer.byteLength>=28&&d.getUint32(0,true)===0x46546c67&&d.getUint32(4,true)===2&&d.getUint32(8,true)===buffer.byteLength,"header");
  const jl=d.getUint32(12,true),bo=28+jl;assert(jl%4===0&&bo<=buffer.byteLength&&d.getUint32(16,true)===0x4e4f534a,"JSON chunk");
  const bl=d.getUint32(20+jl,true);assert(bl%4===0&&bo+bl===buffer.byteLength&&d.getUint32(24+jl,true)===0x004e4942,"BIN chunk");
  const g=JSON.parse(String.fromCharCode(...bytes.subarray(20,20+jl)));
  assert(g.asset.version==="2.0"&&g.buffers.length===1&&g.buffers[0].byteLength<=bl&&bl-g.buffers[0].byteLength<4,"asset/buffer length");
  for(const v of g.bufferViews)assert(v.buffer===0&&(v.byteOffset||0)%4===0&&(v.byteOffset||0)+v.byteLength<=g.buffers[0].byteLength,"buffer view");
  const widths={SCALAR:1,VEC2:2,VEC3:3,VEC4:4,MAT4:16},sizes={5121:1,5123:2,5125:4,5126:4};
  function read(id){
    const a=g.accessors[id],v=g.bufferViews[a.bufferView],n=widths[a.type],size=sizes[a.componentType],stride=v.byteStride||n*size,off=(a.byteOffset||0);
    assert(n&&size&&a.count>0&&off%size===0&&off+(a.count-1)*stride+n*size<=v.byteLength,"accessor range");
    const rows=[];
    for(let i=0;i<a.count;i++){const row=[];for(let j=0;j<n;j++){const p=bo+(v.byteOffset||0)+off+i*stride+j*size;const value=a.componentType===5126?d.getFloat32(p,true):size===4?d.getUint32(p,true):size===2?d.getUint16(p,true):d.getUint8(p);assert(Number.isFinite(value),"finite accessor");row.push(value);}rows.push(row);}
    if(a.min||a.max){assert(a.min?.length===n&&a.max?.length===n,"min/max arity");for(let j=0;j<n;j++){let lo=Infinity,hi=-Infinity;for(const row of rows){lo=Math.min(lo,row[j]);hi=Math.max(hi,row[j]);}assert(lo===a.min[j]&&hi===a.max[j],"actual min/max");}}
    return rows;
  }
  const data=g.accessors.map((_,i)=>read(i));
  assert(g.skins?.length===1,"one skeleton");
  const skin=g.skins[0],ibm=g.accessors[skin.inverseBindMatrices],matrices=data[skin.inverseBindMatrices];
  assert(ibm.type==="MAT4"&&ibm.componentType===5126&&ibm.count===skin.joints.length,"inverse bind matrix count/type");
  assert(new Set(skin.joints).size===skin.joints.length&&skin.joints[0]===skin.skeleton,"unique joint order/root");
  for(let i=0;i<skin.joints.length;i++){
    const node=g.nodes[skin.joints[i]],m=matrices[i],p=node.translation||[0,0,0];
    assert(node&&(!i||g.nodes[skin.skeleton].children.includes(skin.joints[i])),"valid joint hierarchy");
    for(let j=0;j<16;j++){const expected=j===12?-p[0]:j===13?-p[1]:j===14?-p[2]:j%5===0?1:0;assert(Math.abs(m[j]-expected)<1e-6,"inverse bind matches joint translation");}
  }
  for(const node of g.nodes.filter(n=>n.mesh!==undefined))assert(node.skin===0&&g.scenes[0].nodes.includes(g.nodes.indexOf(node)),"skinned mesh scene sibling");
  for(const mesh of g.meshes)for(const p of mesh.primitives){
    const pos=g.accessors[p.attributes.POSITION],norm=data[p.attributes.NORMAL];assert(pos.min&&pos.max&&norm.length===pos.count,"position/normal attributes");
    for(const n of norm)assert(Math.abs(Math.hypot(...n)-1)<1e-4,"unit normals");
    const ja=g.accessors[p.attributes.JOINTS_0],wa=g.accessors[p.attributes.WEIGHTS_0],js=data[p.attributes.JOINTS_0],ws=data[p.attributes.WEIGHTS_0];
    assert(ja.type==="VEC4"&&ja.componentType===5121&&!ja.normalized&&wa.type==="VEC4"&&wa.componentType===5126&&ja.count===pos.count&&wa.count===pos.count,"joint/weight attributes");
    for(let i=0;i<ws.length;i++){
      assert(js[i].every(j=>Number.isInteger(j)&&j>=0&&j<skin.joints.length),"joint index range");
      assert(ws[i].every(w=>w>=0&&w<=1)&&Math.abs(ws[i].reduce((a,b)=>a+b,0)-1)<1e-4,"normalized nonnegative weights");
    }
    assert(p.mode===4,"indexed triangles");
    for(const [i] of data[p.indices])assert(i>=0&&i<pos.count,"index bounds");
  }
  for(const a of g.animations)for(const c of a.channels){
    const s=a.samplers[c.sampler],times=data[s.input],values=data[s.output];
    assert(skin.joints.includes(c.target.node)&&["rotation","translation","scale"].includes(c.target.path)&&values.length===times.length&&s.interpolation==="LINEAR","linear joint TRS channel");
    assert(g.accessors[s.input].min&&g.accessors[s.input].max&&times[0][0]>=0,"timestamp bounds");
    for(let i=1;i<times.length;i++)assert(times[i][0]>times[i-1][0],"strict timestamps");
    if(c.target.path==="rotation")for(const q of values)assert(Math.abs(Math.hypot(...q)-1)<1e-4,"unit quaternion");
  }
  const png=[137,80,78,71,13,10,26,10];
  for(const im of g.images){const v=g.bufferViews[im.bufferView],p=bo+(v.byteOffset||0);assert(im.mimeType==="image/png"&&v.byteLength>=8&&png.every((x,i)=>bytes[p+i]===x),"PNG magic");}
  return {accessors:g.accessors.length,joints:skin.joints.length,g,data};
}
const tests = function tests(C){
  const assert=(v,msg)=>{if(!v)throw Error(msg);};let count=0;
  function check(m){
    const {position:p,normal:n,uv,indices:i}=m,edges=new Map(),links=new Map();let vol=0;
    assert(p.length>0&&p.length===n.length&&uv.length===p.length/3*2,"attribute shape");
    assert([...p,...n,...uv].every(Number.isFinite),"finite attributes");
    for(let j=0;j<n.length;j+=3)assert(Math.abs(Math.hypot(n[j],n[j+1],n[j+2])-1)<1e-5,"unit normals");
    for(let k=0;k<i.length;k+=3){
      const a=i[k],b=i[k+1],c=i[k+2];assert(a!==b&&a!==c&&b!==c&&Math.max(a,b,c)<p.length/3,"valid triangle");
      for(const [x,y] of [[a,b],[b,c],[c,a]]){const key=Math.min(x,y)+":"+Math.max(x,y),e=edges.get(key)||[0,0];e[0]++;e[1]+=x<y?1:-1;edges.set(key,e);}
      for(const [x,y,z] of [[a,b,c],[b,c,a],[c,a,b]]){if(!links.has(x))links.set(x,new Map());const l=links.get(x);if(!l.has(y))l.set(y,[]);if(!l.has(z))l.set(z,[]);l.get(y).push(z);l.get(z).push(y);}
      const [ax,ay,az]=p.slice(a*3,a*3+3),[bx,by,bz]=p.slice(b*3,b*3+3),[cx,cy,cz]=p.slice(c*3,c*3+3);
      assert(Math.hypot((by-ay)*(cz-az)-(bz-az)*(cy-ay),(bz-az)*(cx-ax)-(bx-ax)*(cz-az),(bx-ax)*(cy-ay)-(by-ay)*(cx-ax))>1e-9,"nondegenerate triangle");
      vol+=(ax*(by*cz-bz*cy)+ay*(bz*cx-bx*cz)+az*(bx*cy-by*cx))/6;
    }
    assert([...edges.values()].every(e=>e[0]===2&&e[1]===0),"closed oriented edges");
    for(const l of links.values()){assert([...l.values()].every(a=>a.length===2),"vertex link degree");const seen=new Set(),todo=[l.keys().next().value];while(todo.length){const x=todo.pop();if(seen.has(x))continue;seen.add(x);todo.push(...l.get(x));}assert(seen.size===l.size,"vertex link connected");}
    assert(vol>0,"positive volume");count++;
  }
  for(let bit=1;bit<512;bit++)check(C.mesh(Uint8Array.from({length:9},(_,i)=>(bit>>i)&1),3,3));
  const w=48,h=36,rgba=new Uint8ClampedArray(w*h*4);
  function rect(x0,y0,x1,y1,r,g,b){for(let y=y0;y<y1;y++)for(let x=x0;x<x1;x++)rgba.set([r,g,b,255],(y*w+x)*4);}
  rect(8,8,38,22,240,220,200);rect(30,3,44,16,255,255,255);rect(10,20,15,33,120,100,90);rect(19,20,24,33,140,110,100);rect(29,20,34,33,140,120,110);rect(37,20,42,33,160,140,130);rect(4,11,9,15,180,150,130);
  const mask=C.alphaMask(rgba),labels=C.segment(mask,w,h,1),parts=C.build(rgba,labels,w,h);
  assert(parts.some(p=>p.id===0)&&parts.filter(p=>p.id>=1&&p.id<=4).length===4,"four legs");
  for(const p of parts){check(p.geometry);for(const mode of ["walk","idle","hop"]){
    const a=C.transform(p,mode,1.2,w),[x,y,z]=p.pivot,b=C.pose(p,mode,1.2,w);
    assert(Math.abs(a[0]*x+a[4]*y+a[12]-x)<1e-5&&Math.abs(a[1]*x+a[5]*y+a[13]-y-b.bob)<1e-5&&Math.abs(a[14]-z-b.zSplay)<1e-5,"pivot invariant");
    assert(Number.isInteger(b.bob),"integer bob");if(p.id===0)assert(b.angle===0,"upright torso");
    assert(Math.abs(a[0]*a[0]+a[1]*a[1]-1)<1e-6,"rigid transform");
  }}
  const fill=C.nearestFill(new Uint8ClampedArray([255,0,0,255,0,0,0,0,0,0,255,255]),Uint8Array.of(1,0,1),3,1);
  assert(fill[7]===255&&fill[0]===255&&fill[10]===255,"nearest fill");
  const painted=labels.slice();C.paint(painted,mask,w,h,12,30,2,0);assert(painted[30*w+12]===0&&painted[0]===255,"brush alpha");
  const sample=new Uint8ClampedArray(100);sample.set([255,255,255,255],48);const o=C.outline(sample,5,5);assert([...o].filter((v,i)=>i%4===3&&v===255).length===5,"one pixel outline");
  const png=Uint8Array.of(137,80,78,71,13,10,26,10,0,0,0,13,73,72,68,82,0,0,0,1,0,0,0,1,8,6,0,0,0,31,21,196,137,0,0,0,13,73,68,65,84,8,215,99,248,207,192,240,31,0,5,0,1,255,137,153,61,29,0,0,0,0,73,69,78,68,174,66,96,130);
  const glb=C.glb(parts,parts.map(()=>png),w,h),d=new DataView(glb),bytes=new Uint8Array(glb),jl=d.getUint32(12,true),g=JSON.parse(String.fromCharCode(...bytes.subarray(20,20+jl))),bl=d.getUint32(20+jl,true);
  assert(d.getUint32(0,true)===0x46546c67&&d.getUint32(4,true)===2&&d.getUint32(8,true)===glb.byteLength,"GLB header");
  assert(d.getUint32(16,true)===0x4e4f534a&&d.getUint32(24+jl,true)===0x004e4942&&28+jl+bl===glb.byteLength,"GLB chunks");
  assert(g.meshes.length===parts.length&&g.images.length===parts.length&&g.animations[0].channels.length===1+2*(parts.length-1)&&g.skins[0].joints.length===parts.length,"GLB parts and animation");
  for(const v of g.bufferViews)assert(v.byteOffset%4===0&&v.byteOffset+v.byteLength<=g.buffers[0].byteLength,"buffer view bounds/alignment");
  for(const a of g.accessors){const stride={SCALAR:1,VEC2:2,VEC3:3,VEC4:4,MAT4:16}[a.type];assert(a.count*stride*(a.componentType===5121?1:4)<=g.bufferViews[a.bufferView].byteLength,"accessor bounds");}
  for(const img of g.images){const v=g.bufferViews[img.bufferView];assert(bytes[28+jl+v.byteOffset]===137&&v.byteLength===png.length,"embedded PNG");}
  // A single new enclosed pixel can be repaired; rest holes and larger
  // openings must survive. Never hide a detached mesh with a raster edit.
  const solid=new Uint8ClampedArray(7*7*4);for(let i=0;i<49;i++)solid.set([80,90,100,255],i*4);
  const pin=solid.slice();pin.fill(0,24*4,24*4+4);
  assert(C.repairPinholes(pin,7,7,solid)[24*4+3]===255,"new pinhole repaired");
  assert(C.repairPinholes(pin,7,7,pin)[24*4+3]===0,"rest pinhole preserved");
  const open=pin.slice();open.fill(0,25*4,25*4+4);
  assert(C.repairPinholes(open,7,7,solid)[24*4+3]===0&&C.repairPinholes(open,7,7,solid)[25*4+3]===0,"larger opening preserved");
  const audit=auditGLB(glb);
  const sk=C.skeleton(parts);assert(sk.parents[0]===-1&&sk.parents.slice(1).every(p=>p===0),"skeleton root and parents");
  let blended=0;
  for(const p of parts){
    const g=p.geometry;
    for(let i=0;i<g.weights.length;i+=4){
      const a=g.weights[i],b=g.weights[i+1];assert(a>=0&&b>=0&&Math.abs(a+b-1)<1e-6,"skin partition of unity");
      if(p.id===0)assert(a===1&&b===0,"rigid head and torso");
      if(a>0&&b>0)blended++;
      const bind=C.skinPoint(p,i/4,"idle",0,w);
      assert(Math.hypot(bind[0]-g.position[i/4*3],bind[1]-g.position[i/4*3+1],bind[2]-g.position[i/4*3+2]-p.offset-b*C.pose(p,"idle",0,w).zSplay)<1e-5,"skin neutral-angle invariant");
    }
  }
  assert(blended>0,"nontrivial socket blending");
  let rigidityBefore=0,rigidityAfter=0;
  for(const p of parts){const d=p.geometry.skinDiagnostics;if(!d||!d.freeVertices)continue;assert(d.final.combined<d.initial.combined,"ARAP/biharmonic objective decreases");rigidityBefore+=d.initial.rigidity;rigidityAfter+=d.final.rigidity;}
  assert(rigidityAfter<rigidityBefore,"pose-space rigidity improves");
  // Independent sampled oracle for the conservative continuous swept bound.
  // All fully rigid distal triangles that project onto the torso must clear
  // the torso depth envelope; joint/socket triangles intentionally overlap.
  let clearanceChecks=0;
  for(const p of parts.filter(p=>p.clearanceContext)){
    const {envelope,w:gw,h:gh}=p.clearanceContext,g=p.geometry,side=Math.sign(p.offset);
    for(let frame=0;frame<33;frame++){
      const phase=frame*Math.PI/16,{angle,zSplay}=C.pose(p,"walk",phase,w),cs=Math.cos(angle),sn=Math.sin(angle),[px,py]=p.pivot;
      for(let k=0;k<g.indices.length;k+=3){
        const ids=[g.indices[k],g.indices[k+1],g.indices[k+2]];
        if(ids.some(i=>g.weights[i*4+1]<1||g.position[i*3+1]>p.freeY))continue;
        const points=ids.map(i=>{const x=g.position[i*3]-px,y=g.position[i*3+1]-py;return [px+cs*x-sn*y,py+sn*x+cs*y,side*(g.position[i*3+2]+p.offset+zSplay)];});
        const l=Math.max(0,Math.floor(Math.min(...points.map(v=>v[0]))+gw/2)),r=Math.min(gw-1,Math.floor(Math.max(...points.map(v=>v[0]))+gw/2));
        const top=Math.max(0,Math.floor(gh/2-Math.max(...points.map(v=>v[1])))),bottom=Math.min(gh-1,Math.floor(gh/2-Math.min(...points.map(v=>v[1]))));
        const minZ=Math.min(...points.map(v=>v[2]));
        for(let y=top;y<=bottom;y++)for(let x=l;x<=r;x++){const z=envelope[y*gw+x];if(z){assert(minZ>=z+.249,"distal swept torso clearance");clearanceChecks++;}}
      }
    }
  }
  assert(clearanceChecks>0,"collision oracle exercised");
  const jw=16,jh=16,body=Uint8Array.from({length:jw*jh},(_,i)=>+(i%jw>=2&&i%jw<14&&(i/jw|0)>=1&&(i/jw|0)<11)),leg=Uint8Array.from({length:jw*jh},(_,i)=>+(i%jw>=5&&i%jw<12&&(i/jw|0)>=5&&(i/jw|0)<15));
  const torsoField=C.cachedField(body,jw,jh,1),joined=C.jointField(leg,body,jw,jh,.72,torsoField);
  assert(joined[8*jw+8]===torsoField[8*jw+8],"shared socket potential matches torso");
  assert(joined[0]===0,"joint-domain exterior stays zero");

  // Reconstruct glTF's actual joint matrices at all eight walk keys and
  // compare their skinned positions with the shared CPU/WebGL math.
  const jskin=audit.g.skins[0],tracks=new Map();
  for(const ch of audit.g.animations[0].channels){const sm=audit.g.animations[0].samplers[ch.sampler];tracks.set(ch.target.node+":"+ch.target.path,audit.data[sm.output]);}
  const ib=audit.data[jskin.inverseBindMatrices];let maxSkinError=0;
  for(let frame=0;frame<9;frame++){
    const root=tracks.get(jskin.joints[0]+":translation")[frame];
    for(let k=0;k<parts.length;k++){
      const p=parts[k],primitive=audit.g.meshes[k].primitives[0],positions=audit.data[primitive.attributes.POSITION],js=audit.data[primitive.attributes.JOINTS_0],ws=audit.data[primitive.attributes.WEIGHTS_0];
      for(let i=0;i<positions.length;i++){
        const actual=[0,0,0];
        for(let j=0;j<4;j++){
          const weight=ws[i][j];if(!weight)continue;const joint=js[i][j],node=jskin.joints[joint],m=ib[joint],v=positions[i];
          const x=v[0]+m[12],y=v[1]+m[13],z=v[2]+m[14],q=joint?tracks.get(node+":rotation")[frame]:[0,0,0,1],t=joint?tracks.get(node+":translation")[frame]:[0,0,0];
          const c=1-2*q[2]*q[2],s=2*q[2]*q[3];
          actual[0]+=weight*(c*x-s*y+t[0]+root[0]);actual[1]+=weight*(s*x+c*y+t[1]+root[1]);actual[2]+=weight*(z+t[2]+root[2]);
        }
        const expect=C.skinPoint(p,i,"walk",frame*Math.PI/4,w).map(v=>v/w);
        maxSkinError=Math.max(maxSkinError,Math.hypot(...actual.map((v,j)=>v-expect[j])));
      }
    }
  }
  assert(maxSkinError<1e-6,"GLB/CPU skin parity: "+maxSkinError);
  C.clearFieldCache();
  const cacheMask=Uint8Array.from({length:25},()=>1),cached=C.cachedField(cacheMask,5,5,.72),before=C.cacheStats();
  const saved=cached[12];cached[12]=999;
  assert(C.cachedField(cacheMask,5,5,.72)[12]===saved&&C.cacheStats().solves===before.solves&&C.cacheStats().hits===1,"cache hit and immutable result");
  assert(Math.abs(C.cachedField(cacheMask,5,5,1)[12]*.72-saved)<1e-5,"independent c scales potential");
  const changed=cacheMask.slice();changed[0]=0;C.cachedField(changed,5,5,.72);assert(C.cacheStats().solves===3,"mask or c invalidates cache");
  C.clearFieldCache();C.build(rgba,labels,w,h);const rebuildBefore=C.cacheStats();C.build(rgba,labels,w,h);assert(C.cacheStats().solves===rebuildBefore.solves&&C.cacheStats().hits>rebuildBefore.hits,"unchanged mesh rebuild reuses PDE");
  for(let i=0;i<8;i++)for(const p of parts)C.skinMatrices(p,"walk",i*Math.PI/4,w);assert(C.cacheStats().solves===rebuildBefore.solves,"animation never re-solves PDE");
  const limb=parts.find(p=>p.id===1);assert(limb.inflation===.72&&parts[0].inflation===1,"default inflation factors");
  const earLabels=labels.slice();for(let y=3;y<6;y++)for(let x=33;x<39;x++)if(earLabels[y*w+x]===0)earLabels[y*w+x]=6;
  const earParts=C.build(rgba,earLabels,w,h),ear=earParts.find(p=>p.id===6);assert(ear&&ear.inflation===.45&&ear.geometry.weights.some((v,i)=>i%4===1&&v>0&&v<1),"painted ear socket and c");
  assert(C.gridMask(mask,w,h).mask===mask,"typed GridMask contract");
  const partial=new Uint8ClampedArray([1,2,3,1,1,2,3,0]);assert(C.alphaMask(partial,1)[0]===1&&C.alphaMask(partial,1)[1]===0,"brush accepts all nonzero alpha");

  // A 128x128 limb-like mask with 8px features. Compare the peak-normalized
  // L-infinity height error (sqrt of the Poisson potential), not squared height.
  const side=128,bench=Uint8Array.from({length:side*side},(_,i)=>{
    const x=i%side,y=i/side|0;
    return +((x>=15&&x<113&&y>=38&&y<46)||(x%24>=9&&x%24<17&&x>15&&x<113&&y>=46&&y<100));
  });
  const reference=C.relax(bench,side,side,80,1.65),fast=C.poisson(bench,side,side);
  function heightError(a,b){let peak=0,error=0;for(let i=0;i<b.length;i++){peak=Math.max(peak,Math.sqrt(Math.max(0,b[i])));error=Math.max(error,Math.abs(Math.sqrt(Math.max(0,a[i]))-Math.sqrt(Math.max(0,b[i]))));}return error/peak;}
  const relativeError=heightError(fast,reference);
  assert(relativeError<.02,"limb-mask height error exceeds 2%: "+relativeError);
  for(let i=0;i<fast.length;i++)assert(bench[i]||fast[i]===0,"Dirichlet exterior");
  // Do not mistake 80 cold-start sweeps for a converged solution on broad masks.
  const disk=Uint8Array.from({length:side*side},(_,i)=>+((i%side-64)**2+((i/side|0)-64)**2<55**2));
  const diskFast=C.poisson(disk,side,side),diskRef=C.relax(disk,side,side,80,1.65);
  const diskRelativeError=heightError(diskFast,diskRef);
  const diskConvergedError=heightError(diskFast,C.relax(disk,side,side,1000,1.65));
  assert(diskConvergedError<.02,"broad disk vs converged reference exceeds 2%: "+diskConvergedError);
  let pointwiseError=0;for(let i=0;i<fast.length;i++)if(reference[i]>0)pointwiseError=Math.max(pointwiseError,Math.abs(Math.sqrt(fast[i]/reference[i])-1));
  assert(pointwiseError<.02,"limb-mask pointwise error exceeds 2%");
  const now=()=>Number(process.hrtime.bigint())/1e6,times=[];
  for(let i=0;i<8;i++)C.poisson(disk,side,side);
  const limbTimes=[];
  for(let i=0;i<21;i++){let t=now();C.poisson(disk,side,side);times.push(now()-t);t=now();C.poisson(bench,side,side);limbTimes.push(now()-t);}
  limbTimes.sort((a,b)=>a-b);
  assert(limbTimes[10]<15,"128x128 limb median exceeds 15ms: "+limbTimes[10]);
  times.sort((a,b)=>a-b);
  assert(times[10]<15,"128x128 disk median exceeds 15ms: "+times[10]);
  // Exact EDT, including diagonal and out-of-grid distances.
  const dm=Uint8Array.from({length:25},()=>1);dm[0]=0;const dt=C.edt(dm,5,5);
  assert(Math.abs(dt[6]-Math.SQRT2)<1e-6&&Math.abs(dt[12]-Math.sqrt(8))<1e-6&&dt[0]===0,"exact Euclidean distance");
  const two=labels.slice();for(let i=0;i<two.length;i++)if(two[i]===2)two[i]=1;else if(two[i]===4)two[i]=3;
  const inferred=C.build(rgba,two,w,h),near=inferred.find(p=>p.id===1),far=inferred.find(p=>p.id===2);
  assert(far.inferred&&far.pivot[0]-near.pivot[0]===3&&far.offset===-near.offset,"far limb depth and x shift");
  for(let i=0;i<near.texture.length;i+=4)assert(far.texture[i]===Math.round(near.texture[i]*.82),"far ambient shade");
  return {manifoldMeshes:count,syntheticParts:parts.length,glbBytes:glb.byteLength,accessorsAudited:audit.accessors,skinJoints:audit.joints,blendedVertices:blended,clearanceChecks,rigidityBefore,rigidityAfter,maxSkinError,poissonMedianMs:times[10],poissonWorstMs:times[20],limbMaskRelativeHeightError:relativeError,limbMaskMaxPointwiseError:pointwiseError,limbMaskMedianMs:limbTimes[10],diskVsConvergedRelativeHeightError:diskConvergedError,diskVsCold80RelativeHeightError:diskRelativeError};
};
if(require.main===module)console.log('PASS', tests(C));
module.exports={auditGLB,tests};
