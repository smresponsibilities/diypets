// Run: node docs/test_inflate_3d.cjs
const C = require('./inflate_3d.js');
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
    assert(Math.abs(a[0]*x+a[4]*y+a[12]-x)<1e-5&&Math.abs(a[1]*x+a[5]*y+a[13]-y-b.bob)<1e-5&&Math.abs(a[14]-z)<1e-5,"pivot invariant");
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
  assert(g.meshes.length===parts.length&&g.images.length===parts.length&&g.animations[0].channels.length===parts.length+1,"GLB parts and animation");
  for(const v of g.bufferViews)assert(v.byteOffset%4===0&&v.byteOffset+v.byteLength<=g.buffers[0].byteLength,"buffer view bounds/alignment");
  for(const a of g.accessors){const stride={SCALAR:1,VEC2:2,VEC3:3,VEC4:4}[a.type];assert(a.count*stride*4<=g.bufferViews[a.bufferView].byteLength,"accessor bounds");}
  for(const img of g.images){const v=g.bufferViews[img.bufferView];assert(bytes[28+jl+v.byteOffset]===137&&v.byteLength===png.length,"embedded PNG");}
  const bench=Uint8Array.from({length:96*96},(_,i)=>+((i%96-48)**2+((i/96|0)-48)**2<44**2));
  const times=[];for(let i=0;i<8;i++){const t=Date.now();C.poisson(bench,96,96);times.push(Date.now()-t);}
  times.sort((a,b)=>a-b);
  return {manifoldMeshes:count,syntheticParts:parts.length,glbBytes:glb.byteLength,poissonMedianMs:times[4],poissonWorstMs:times[7]};
};
console.log('PASS', tests(C));
