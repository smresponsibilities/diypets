/* DIYPets 3D inflator: deterministic, dependency-free core; pixel units, Y up, Z toward viewer. */
const Inflate3D = (function makeCore(){
  "use strict";
  const names=["Torso + head","Near front leg","Far front leg","Near back leg","Far back leg","Tail"];
  const colors=["#48a9ff","#f3a83c","#d56cde","#59d58c","#ec6c6c","#e6da59"];
  const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
  function bounds(mask,w,h){
    let l=w,t=h,r=-1,b=-1;
    for(let y=0;y<h;y++)for(let x=0;x<w;x++)if(mask[y*w+x]){l=Math.min(l,x);r=Math.max(r,x);t=Math.min(t,y);b=Math.max(b,y);}
    return r<0?null:{l,t,r,b,width:r-l+1,height:b-t+1};
  }
  function alphaMask(rgba){const m=new Uint8Array(rgba.length/4);for(let i=0;i<m.length;i++)m[i]=rgba[i*4+3]>=128?1:0;return m;}
  function segment(mask,w,h,facing=1){
    const b=bounds(mask,w,h), labels=new Uint8Array(mask.length); labels.fill(255);
    if(!b)return labels;
    const cut=b.t+Math.round(b.height*.63), foot=b.t+Math.round(b.height*.85);
    const runs=[];let start=-1;
    for(let x=b.l;x<=b.r+1;x++){
      let hit=false; if(x<=b.r)for(let y=foot;y<=b.b;y++)if(mask[y*w+x]){hit=true;break;}
      if(hit&&start<0)start=x;
      if(!hit&&start>=0){runs.push({x:(start+x-1)/2,width:x-start});start=-1;}
    }
    const useful=runs.filter(r=>r.width>=Math.max(1,b.width*.025)).sort((a,b)=>b.width-a.width).slice(0,4).sort((a,b)=>a.x-b.x);
    if(useful.length<2){useful.length=0;useful.push({x:b.l+b.width*.30},{x:b.l+b.width*.72});}
    const order=facing>0?[3,4,2,1]:[1,2,4,3];
    const ids=useful.length===4?order:useful.length===3?(facing>0?[3,4,1]:[1,2,3]):(facing>0?[3,1]:[1,3]);
    for(let y=b.t;y<=b.b;y++)for(let x=b.l;x<=b.r;x++){
      const i=y*w+x;if(!mask[i])continue;
      let id=0;
      if(y>=cut){let k=0;for(let j=1;j<useful.length;j++)if(Math.abs(x-useful[j].x)<Math.abs(x-useful[k].x))k=j;id=ids[k];}
      else if(y>=b.t+b.height*.25 && y<cut && (facing>0?x<b.l+b.width*.10:x>b.r-b.width*.10))id=5;
      labels[i]=id;
    }
    return labels;
  }
  function paint(labels,mask,w,h,x,y,r,id){
    for(let j=Math.max(0,Math.floor(y-r));j<=Math.min(h-1,Math.ceil(y+r));j++)for(let i=Math.max(0,Math.floor(x-r));i<=Math.min(w-1,Math.ceil(x+r));i++)
      if(mask[j*w+i]&&(i-x)**2+(j-y)**2<=r*r)labels[j*w+i]=id;
  }
  function nearestFill(rgba,mask,w,h){
    const q=new Int32Array(mask.length),owner=new Int32Array(mask.length);owner.fill(-1);
    let head=0,tail=0;
    for(let i=0;i<mask.length;i++)if(mask[i]){q[tail++]=i;owner[i]=i;}
    if(!tail)throw Error("Cannot fill an empty part");
    while(head<tail){const i=q[head++],x=i%w,y=(i/w)|0;
      for(const j of [x?i-1:-1,x+1<w?i+1:-1,y?i-w:-1,y+1<h?i+w:-1])if(j>=0&&owner[j]<0){owner[j]=owner[i];q[tail++]=j;}
    }
    const out=new Uint8ClampedArray(rgba.length);
    for(let i=0;i<mask.length;i++){const j=owner[i]*4;out.set(rgba.subarray(j,j+3),i*4);out[i*4+3]=255;}
    return out;
  }
  function poisson(mask,w,h,iterations=40){
    // Zero-padded ghost cells avoid modulo and boundary branches in the hot loop.
    const stride=w+2,grid=new Float32Array(stride*(h+2)),active=new Int32Array(mask.length);
    let count=0;
    for(let y=0;y<h;y++)for(let x=0;x<w;x++)if(mask[y*w+x])active[count++]=(y+1)*stride+x+1;
    for(let k=0;k<iterations;k++)for(let j=0;j<count;j++){
      const i=active[j];
      const n=grid[i-1]+grid[i+1]+grid[i-stride]+grid[i+stride];
      grid[i]=grid[i]*(-.65)+(n+1)*.4125;
    }
    const z=new Float32Array(mask.length);
    for(let y=0;y<h;y++)z.set(grid.subarray((y+1)*stride+1,(y+1)*stride+1+w),y*w);
    return z;
  }
  // Marching triangles on pixel centers. The shared center resolves diagonal saddles
  // without a non-manifold corner. Boundary intersections are welded front-to-back.
  function mesh(mask,w,h,depth=1){
    const field=poisson(mask,w,h),position=[],uv=[],indices=[],map=new Map();
    const sample=(x,y)=>{const i=y*w+x,inside=x>=0&&y>=0&&x<w&&y<h&&mask[i];return {x:x+.5,y:y+.5,s:inside?1:0,z:inside?Math.sqrt(Math.max(0,field[i]))*depth:0};};
    function vertex(p,sign){
      const side=p.s===.5?0:sign,key=p.x+","+p.y+","+side;
      if(map.has(key))return map.get(key);
      const i=position.length/3;map.set(key,i);
      position.push(p.x-w/2,h/2-p.y,side*p.z);uv.push(clamp(p.x/w,0,1),clamp(p.y/h,0,1));return i;
    }
    function clipTri(a,b,c){
      const pts=[a,b,c],poly=[];
      for(let i=0;i<3;i++){const p=pts[i],q=pts[(i+1)%3],pin=p.s>.5,qin=q.s>.5;
        if(pin)poly.push(p);
        if(pin!==qin){const f=(.5-p.s)/(q.s-p.s);poly.push({x:Math.round((p.x+(q.x-p.x)*f)*1e8)/1e8,y:Math.round((p.y+(q.y-p.y)*f)*1e8)/1e8,s:.5,z:0});}
      }
      for(let k=1;k+1<poly.length;k++){
        const a=poly[0],b=poly[k],c=poly[k+1];
        indices.push(vertex(a,1),vertex(c,1),vertex(b,1),vertex(a,-1),vertex(b,-1),vertex(c,-1));
      }
    }
    for(let y=-1;y<h;y++)for(let x=-1;x<w;x++){
      const a=sample(x,y),b=sample(x+1,y),c=sample(x+1,y+1),d=sample(x,y+1),corners=[a,b,c,d],n=corners.reduce((s,p)=>s+p.s,0);
      if(!n)continue;
      // Adjacent 2/4 foreground corners can use either topology; diagonal
      // 2/4 corners are deliberately disconnected at the square center.
      const center={x:x+1,y:y+1,s:n>2?1:0,z:n>2?corners.reduce((s,p)=>s+p.z,0)/n:0};
      for(let k=0;k<4;k++)clipTri(corners[k],corners[(k+1)%4],center);
    }
    const normals=new Float32Array(position.length);
    for(let k=0;k<indices.length;k+=3){
      const a=indices[k]*3,b=indices[k+1]*3,c=indices[k+2]*3;
      const ux=position[b]-position[a],uy=position[b+1]-position[a+1],uz=position[b+2]-position[a+2],vx=position[c]-position[a],vy=position[c+1]-position[a+1],vz=position[c+2]-position[a+2];
      const n=[uy*vz-uz*vy,uz*vx-ux*vz,ux*vy-uy*vx];
      for(const j of [a,b,c])for(let t=0;t<3;t++)normals[j+t]+=n[t];
    }
    for(let i=0;i<normals.length;i+=3){const l=Math.hypot(normals[i],normals[i+1],normals[i+2])||1;for(let j=0;j<3;j++)normals[i+j]/=l;}
    return {position:new Float32Array(position),normal:normals,uv:new Float32Array(uv),indices:new Uint32Array(indices)};
  }
  function build(rgba,labels,w,h,{depth=1,offset=.09,infer=true,pivots={}}={}){
    const visible=names.map((_,id)=>Uint8Array.from(labels,x=>+(x===id)));
    const torso=bounds(visible[0],w,h);
    if(!torso)throw Error("Paint a torso/head region first");
    const shape=visible[0].slice(),span=Math.max(w,h);
    // Complete the body under upper limb attachments; do not fill leg gaps at feet.
    const overlap=Math.max(2,Math.round(torso.height*.18));
    for(let y=torso.t;y<=Math.min(h-1,torso.b+overlap);y++){
      let l=w,r=-1;
      for(let x=torso.l;x<=torso.r;x++)if(visible[0][y*w+x]){l=Math.min(l,x);r=Math.max(r,x);}
      if(y>torso.b){for(let x=torso.l;x<=torso.r;x++)if(labels[y*w+x]>=1&&labels[y*w+x]<=4){l=Math.min(l,x);r=Math.max(r,x);}}
      if(l<=r)for(let x=l;x<=r;x++)if(labels[y*w+x]!==255)shape[y*w+x]=1;
    }
    const out=[];
    for(let id=0;id<names.length;id++){
      let seed=visible[id],inferred=false;
      if(infer&&(id===2||id===4)&&!bounds(seed,w,h)){seed=visible[id-1];inferred=true;}
      const b=bounds(seed,w,h);if(!b)continue;
      const m=id===0?shape:seed;
      const geom=mesh(m,w,h,depth);
      const p=pivots[id]||[id===5?(b.l+b.r)/2:(b.l+b.r)/2,id===5?(b.t+b.b)/2:b.t+Math.min(2,b.height/3)];
      const z=id===1||id===3?span*offset:id===2||id===4?-span*offset:0;
      out.push({id,name:names[id],inferred,pivot:[p[0]+.5-w/2,h/2-p[1]-.5,z],offset:z,geometry:geom,texture:nearestFill(rgba,seed,w,h)});
    }
    return out;
  }
  function pose(part,mode,phase,span){
    const leg=part.id>=1&&part.id<=4,sign=[0,1,-1,-1,1,1][part.id];
    const bob=mode==="hop"?Math.round(Math.max(0,Math.sin(phase/2))*span*.13):mode==="walk"?Math.round((1-Math.cos(phase*2))*span*.009):Math.round((1-Math.cos(phase))*span*.007);
    const angle=leg?(mode==="walk"?sign*.40*Math.sin(phase):mode==="hop"?sign*.19*Math.sin(phase/2):0):part.id===5?.12*Math.sin(phase):0;
    return {angle,bob};
  }
  function transform(part,mode,phase,span){
    const {angle,bob}=pose(part,mode,phase,span),[x,y,z]=part.pivot,c=Math.cos(angle),s=Math.sin(angle);
    return new Float32Array([c,s,0,0,-s,c,0,0,0,0,1,0,x-c*x+s*y,y-s*x-c*y+bob,z,1]);
  }
  function outline(rgba,w,h){
    const out=new Uint8ClampedArray(rgba);
    for(let y=0;y<h;y++)for(let x=0;x<w;x++){
      const i=y*w+x;if(rgba[i*4+3]>=128){out[i*4+3]=255;continue;}
      out.fill(0,i*4,i*4+4);
      if((x&&rgba[(i-1)*4+3]>=128)||(x+1<w&&rgba[(i+1)*4+3]>=128)||(y&&rgba[(i-w)*4+3]>=128)||(y+1<h&&rgba[(i+w)*4+3]>=128)){out.set([27,24,31,255],i*4);}
    }
    return out;
  }
  function glb(parts,pngs,w,h,mode="walk"){
    const g={asset:{version:"2.0",generator:"DIYPets pure-math inflator"},scene:0,scenes:[{nodes:[]}],nodes:[],meshes:[],materials:[],textures:[],images:[],samplers:[{magFilter:9728,minFilter:9728,wrapS:33071,wrapT:33071}],accessors:[],bufferViews:[],buffers:[{byteLength:0}],animations:[]};
    const chunks=[];let len=0;
    function view(arr,target){const bytes=new Uint8Array(arr.buffer,arr.byteOffset,arr.byteLength),padding=(4-len%4)%4;if(padding){chunks.push(new Uint8Array(padding));len+=padding;}
      const v={buffer:0,byteOffset:len,byteLength:bytes.length};if(target)v.target=target;g.bufferViews.push(v);chunks.push(bytes);len+=bytes.length;return g.bufferViews.length-1;}
    function accessor(arr,type,componentType,target,minmax=false){const stride={SCALAR:1,VEC2:2,VEC3:3,VEC4:4}[type],a={bufferView:view(arr,target),componentType,count:arr.length/stride,type};
      if(minmax){a.min=Array(stride).fill(Infinity);a.max=Array(stride).fill(-Infinity);for(let i=0;i<arr.length;i++){const j=i%stride;a.min[j]=Math.min(a.min[j],arr[i]);a.max[j]=Math.max(a.max[j],arr[i]);}}
      g.accessors.push(a);return g.accessors.length-1;}
    const span=Math.max(w,h),scale=1/span;
    g.nodes.push({name:"Mascot",children:[]});g.scenes[0].nodes.push(0);
    const channels=[],samplers=[],times=Float32Array.from({length:9},(_,i)=>i/8),time=accessor(times,"SCALAR",5126,undefined,true);
    function animate(node,path,values,type){const output=accessor(Float32Array.from(values),type,5126);channels.push({sampler:samplers.length,target:{node,path}});samplers.push({input:time,output,interpolation:"LINEAR"});}
    const bobs=[];for(let i=0;i<=8;i++)bobs.push(0,pose(parts[0],mode,i*Math.PI/4,span).bob*scale,0);animate(0,"translation",bobs,"VEC3");
    parts.forEach((p,i)=>{
      const {position,normal,uv,indices}=p.geometry,local=new Float32Array(position.length);
      for(let j=0;j<position.length;j+=3){local[j]=(position[j]-p.pivot[0])*scale;local[j+1]=(position[j+1]-p.pivot[1])*scale;local[j+2]=position[j+2]*scale;}
      g.images.push({bufferView:view(pngs[i]),mimeType:"image/png"});g.textures.push({sampler:0,source:i});
      g.materials.push({name:p.name,pbrMetallicRoughness:{baseColorTexture:{index:i},metallicFactor:0,roughnessFactor:1}});
      g.meshes.push({name:p.name,primitives:[{attributes:{POSITION:accessor(local,"VEC3",5126,34962,true),NORMAL:accessor(normal,"VEC3",5126,34962),TEXCOORD_0:accessor(uv,"VEC2",5126,34962)},indices:accessor(indices,"SCALAR",5125,34963),material:i}]});
      const node=g.nodes.length;g.nodes[0].children.push(node);g.nodes.push({name:p.name,mesh:i,translation:p.pivot.map(x=>x*scale)});
      const q=[];for(let j=0;j<=8;j++){const a=pose(p,mode,j*Math.PI/4,span).angle/2;q.push(0,0,Math.sin(a),Math.cos(a));}animate(node,"rotation",q,"VEC4");
    });
    g.animations.push({name:mode,samplers,channels});g.buffers[0].byteLength=len;
    const raw=new TextEncoder().encode(JSON.stringify(g)),jl=(raw.length+3)&~3,bl=(len+3)&~3,buf=new ArrayBuffer(12+8+jl+8+bl),d=new DataView(buf),bytes=new Uint8Array(buf);
    d.setUint32(0,0x46546c67,true);d.setUint32(4,2,true);d.setUint32(8,buf.byteLength,true);d.setUint32(12,jl,true);d.setUint32(16,0x4e4f534a,true);bytes.fill(32,20,20+jl);bytes.set(raw,20);d.setUint32(20+jl,bl,true);d.setUint32(24+jl,0x004e4942,true);
    let at=28+jl;for(const c of chunks){bytes.set(c,at);at+=c.length;}return buf;
  }
  return {names,colors,bounds,alphaMask,segment,paint,nearestFill,poisson,mesh,build,pose,transform,outline,glb};
})();
if (typeof module !== 'undefined') module.exports = Inflate3D;
