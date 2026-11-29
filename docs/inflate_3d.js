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
  // Exact squared Euclidean distance transform (separable lower envelope).
  function edt(mask,w,h){
    const W=w+2,H=h+2,tmp=new Float64Array(W*H),out=new Float32Array(w*h),n=Math.max(W,H);
    const f=new Float64Array(n),d=new Float64Array(n),v=new Int32Array(n),z=new Float64Array(n+1),INF=1e12;
    function pass(len){
      let k=0;v[0]=0;z[0]=-Infinity;z[1]=Infinity;
      for(let q=1;q<len;q++){
        let p=v[k],s=((f[q]+q*q)-(f[p]+p*p))/(2*(q-p));
        while(s<=z[k]){p=v[--k];s=((f[q]+q*q)-(f[p]+p*p))/(2*(q-p));}
        v[++k]=q;z[k]=s;z[k+1]=Infinity;
      }
      k=0;for(let q=0;q<len;q++){while(z[k+1]<q)k++;const p=v[k];d[q]=(q-p)*(q-p)+f[p];}
    }
    for(let y=0;y<H;y++){for(let x=0;x<W;x++)f[x]=x&&y&&x<W-1&&y<H-1&&mask[(y-1)*w+x-1]?INF:0;pass(W);tmp.set(d.subarray(0,W),y*W);}
    for(let x=1;x<W-1;x++){for(let y=0;y<H;y++)f[y]=tmp[y*W+x];pass(H);for(let y=1;y<H-1;y++)out[(y-1)*w+x-1]=Math.sqrt(d[y]);}
    return out;
  }
  function segment(mask,w,h,facing=1){
    const b=bounds(mask,w,h),labels=new Uint8Array(mask.length);labels.fill(255);if(!b)return labels;
    const dist=edt(mask,w,h),foot=b.t+Math.floor(b.height*.82);
    // Select the lowest scanline with the largest number of substantial
    // distinct feet. A union of rows merges adjacent cow hooves at the ankle.
    let useful=[],bestScore=-Infinity;
    for(let y=foot;y<=b.b;y++){
      const runs=[];let start=-1;
      for(let x=b.l;x<=b.r+1;x++){
        const hit=x<=b.r&&mask[y*w+x];
        if(hit&&start<0)start=x;
        if(!hit&&start>=0){const width=x-start;if(width>=Math.max(2,b.width*.025))runs.push({x:(start+x-1)/2,width});start=-1;}
      }
      const row=runs.sort((a,b)=>b.width-a.width).slice(0,4).sort((a,b)=>a.x-b.x);
      const score=row.length*1000+(y-foot)+row.reduce((n,r)=>n+r.width,0)*.01;
      if(score>bestScore){bestScore=score;useful=row;}
    }
    if(useful.length<2){useful.length=0;useful.push({x:b.l+b.width*.30,width:b.width*.15},{x:b.l+b.width*.72,width:b.width*.15});}
    const ids=useful.length===4?(facing>0?[3,4,2,1]:[1,2,4,3]):useful.length===3?(facing>0?[3,4,1]:[1,2,3]):(facing>0?[3,1]:[1,3]);
    // Search the lower 45% for the narrowest cross-section of each foot ridge.
    // An interior local minimum between the feet separates fused limbs; constrain
    // the cut to the upper half of the leg search so feet cannot become the joint.
    const lo=b.t+Math.floor(b.height*.55),hi=b.t+Math.floor(b.height*.79);
    for(let k=0;k<useful.length;k++){
      const u=useful[k],left=k?Math.floor((useful[k-1].x+u.x)/2):b.l,right=k+1<useful.length?Math.ceil((u.x+useful[k+1].x)/2):b.r;
      u.cut=lo;let best=Infinity;
      for(let y=lo;y<=hi;y++){
        let ridge=0;for(let x=Math.max(left,Math.floor(u.x-u.width*.65));x<=Math.min(right,Math.ceil(u.x+u.width*.65));x++)ridge=Math.max(ridge,dist[y*w+x]);
        if(ridge<1)continue;
        const score=ridge+Math.abs(y-(lo+hi)*.5)*.16;
        if(score<best){best=score;u.cut=y;}
      }
    }
    const splits=[];
    for(let k=0;k<useful.length-1;k++){
      const a=useful[k].x,c=useful[k+1].x,mid=(a+c)/2;
      splits[k]=new Int32Array(h);
      for(let y=lo;y<=b.b;y++){
        let best=Infinity,bx=Math.round(mid);
        for(let x=Math.max(b.l,Math.ceil(a+(c-a)*.25));x<=Math.min(b.r,Math.floor(c-(c-a)*.25));x++){
          const score=dist[y*w+x]+Math.abs(x-mid)*.18;
          if(score<best){best=score;bx=x;}
        }
        splits[k][y]=bx;
      }
    }
    for(let y=b.t;y<=b.b;y++)for(let x=b.l;x<=b.r;x++){
      const i=y*w+x;if(!mask[i])continue;let id=0;
      if(y>=lo){let k=0;while(k<splits.length&&x>splits[k][y])k++;const u=useful[k];if(y>=u.cut)id=ids[k];}
      // Only a thin rear protrusion, never a broad head/torso slice.
      if(id===0&&y>=b.t+b.height*.28&&y<lo&&(facing>0?x<b.l+b.width*.075:x>b.r-b.width*.075)&&dist[i]<=Math.max(2,b.height*.055))id=5;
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
  // Dirichlet exterior; red/black parity lists make the inner loop branch-free.
  function relax(mask,w,h,iterations,omega,initial=null,spacing=1){
    const stride=w+2,g=new Float32Array(stride*(h+2)),red=new Int32Array(mask.length),black=new Int32Array(mask.length);
    let nr=0,nb=0;
    for(let y=0;y<h;y++)for(let x=0;x<w;x++){
      const j=y*w+x;if(!mask[j])continue;
      const i=(y+1)*stride+x+1;
      if((x+y)&1)black[nb++]=i;else red[nr++]=i;
      if(initial)g[i]=Math.max(0,initial[j]);
    }
    const keep=1-omega,weight=omega*.25,forcing=spacing*spacing;
    for(let k=0;k<iterations;k++){
      for(let j=0;j<nr;j++){const i=red[j];g[i]=keep*g[i]+weight*(g[i-1]+g[i+1]+g[i-stride]+g[i+stride]+forcing);}
      for(let j=0;j<nb;j++){const i=black[j];g[i]=keep*g[i]+weight*(g[i-1]+g[i+1]+g[i-stride]+g[i+stride]+forcing);}
    }
    const z=new Float32Array(mask.length);
    for(let y=0;y<h;y++)z.set(g.subarray((y+1)*stride+1,(y+1)*stride+1+w),y*w);
    return z;
  }
  function restrict(mask,w,h){
    const cw=Math.ceil(w/2),ch=Math.ceil(h/2),m=new Uint8Array(cw*ch);
    for(let y=0;y<ch;y++)for(let x=0;x<cw;x++){
      let hits=0,total=0;
      for(let dy=0;dy<2;dy++)for(let dx=0;dx<2;dx++)if(2*x+dx<w&&2*y+dy<h){total++;hits+=mask[(2*y+dy)*w+2*x+dx];}
      m[y*cw+x]=+(hits*2>=total);
    }
    return {mask:m,w:cw,h:ch};
  }
  function prolong(z,cw,ch,mask,w,h){
    const fine=new Float32Array(w*h);
    const get=(x,y)=>x>=0&&y>=0&&x<cw&&y<ch?z[y*cw+x]:0;
    for(let y=0;y<h;y++)for(let x=0;x<w;x++){
      const i=y*w+x;if(!mask[i])continue;
      const u=x*.5-.25,v=y*.5-.25,a=Math.floor(u),b=Math.floor(v),fx=u-a,fy=v-b;
      fine[i]=(get(a,b)*(1-fx)+get(a+1,b)*fx)*(1-fy)+(get(a,b+1)*(1-fx)+get(a+1,b+1)*fx)*fy;
    }
    return fine;
  }
  function poisson(mask,w,h,iterations=12){
    if(w<4||h<4)return relax(mask,w,h,20,1.65);
    const c=restrict(mask,w,h);
    let z;
    if(Math.max(w,h)>96){
      const cc=restrict(c.mask,c.w,c.h);
      const seed=relax(cc.mask,cc.w,cc.h,20,1.75,null,4);
      z=relax(c.mask,c.w,c.h,20,1.75,prolong(seed,cc.w,cc.h,c.mask,c.w,c.h),2);
    }else z=relax(c.mask,c.w,c.h,20,1.75,null,2);
    return relax(mask,w,h,iterations,1.65,prolong(z,c.w,c.h,mask,w,h));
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
    const overlap=Math.max(3,Math.round(torso.height*.21));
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
      const m=id===0?shape:seed.slice();
      // Extend each leg into the body at its attachment. This is deliberate
      // joint overlap, not a screen-space patch or a deforming skin.
      if(id>=1&&id<=4){
        const overlap=Math.max(4,Math.round(b.height*.42));
        for(let y=Math.max(0,b.t-overlap);y<b.t;y++)for(let x=b.l;x<=b.r;x++){
          let connected=false;
          for(let j=b.t;j<=Math.min(b.b,b.t+2);j++)if(seed[j*w+x])connected=true;
          if(connected&&shape[y*w+x])m[y*w+x]=1;
        }
      }
      const geom=mesh(m,w,h,depth),texture=nearestFill(rgba,seed,w,h);
      const p=pivots[id]||pivots[inferred?id-1:-1]||[(b.l+b.r)/2,id===5?(b.t+b.b)/2:b.t-Math.min(2,Math.floor(b.height*.15))];
      const z=id===1||id===3?span*offset:id===2||id===4?-span*offset:0,shift=inferred?3:0;
      if(inferred){
        for(let j=0;j<geom.position.length;j+=3)geom.position[j]+=shift;
        for(let j=0;j<geom.uv.length;j+=2)geom.uv[j]=clamp((b.l+b.r+1)/w-geom.uv[j],0,1);
        for(let j=0;j<texture.length;j+=4)for(let k=0;k<3;k++)texture[j+k]=Math.round(texture[j+k]*.82);
      }
      out.push({id,name:names[id],inferred,pivot:[p[0]+.5-w/2+shift,h/2-p[1]-.5,z],offset:z,geometry:geom,texture});
    }
    return out;
  }
  function pose(part,mode,phase,span){
    const leg=part.id>=1&&part.id<=4,sign=[0,1,-1,-1,1,1][part.id];
    const bob=mode==="hop"?Math.round(Math.max(0,Math.sin(phase/2))*span*.13):Math.round(Math.sin(phase)*1.5);
    const angle=leg?(mode==="walk"?sign*.40*Math.sin(phase):mode==="hop"?sign*.19*Math.sin(phase/2):0):part.id===5&&mode==="hop"?.08*Math.sin(phase):0;
    const zSplay=leg?Math.sign(part.offset)*Math.abs(Math.sin(angle))*1.5:0;
    return {angle,bob,zSplay};
  }
  function transform(part,mode,phase,span){
    const {angle,bob,zSplay}=pose(part,mode,phase,span),[x,y,z]=part.pivot,c=Math.cos(angle),s=Math.sin(angle);
    return new Float32Array([c,s,0,0,-s,c,0,0,0,0,1,0,x-c*x+s*y,y-s*x-c*y+bob,z+zSplay,1]);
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
  // Raster quantization can leave a single enclosed transparent texel at a
  // moving rigid joint. Repair only NEW 1px pinholes, never a larger hole,
  // detached component, existing rest-frame opening, or outer silhouette.
  function repairPinholes(rgba,w,h,rest){
    const snap=new Uint8ClampedArray(rgba),out=new Uint8ClampedArray(rgba);
    const isolated=(data,i)=>data[i*4+3]===0&&data[(i-1)*4+3]>0&&data[(i+1)*4+3]>0&&data[(i-w)*4+3]>0&&data[(i+w)*4+3]>0;
    for(let y=1;y<h-1;y++)for(let x=1;x<w-1;x++){
      const i=y*w+x;
      if(isolated(snap,i)&&!(rest&&isolated(rest,i)))out.set([27,24,31,255],i*4);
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
    function animate(node,path,values,type){const output=accessor(Float32Array.from(values),type,5126);channels.push({sampler:samplers.length,target:{node,path}});samplers.push({input:time,output,interpolation:node===0?"STEP":"LINEAR"});}
    const bobs=[];for(let i=0;i<=8;i++)bobs.push(0,pose(parts[0],mode,i*Math.PI/4,span).bob*scale,0);animate(0,"translation",bobs,"VEC3");
    parts.forEach((p,i)=>{
      const {position,normal,uv,indices}=p.geometry,local=new Float32Array(position.length);
      for(let j=0;j<position.length;j+=3){local[j]=(position[j]-p.pivot[0])*scale;local[j+1]=(position[j+1]-p.pivot[1])*scale;local[j+2]=position[j+2]*scale;}
      g.images.push({bufferView:view(pngs[i]),mimeType:"image/png"});g.textures.push({sampler:0,source:i});
      g.materials.push({name:p.name,pbrMetallicRoughness:{baseColorTexture:{index:i},metallicFactor:0,roughnessFactor:1}});
      g.meshes.push({name:p.name,primitives:[{attributes:{POSITION:accessor(local,"VEC3",5126,34962,true),NORMAL:accessor(normal,"VEC3",5126,34962),TEXCOORD_0:accessor(uv,"VEC2",5126,34962)},indices:accessor(indices,"SCALAR",5125,34963),material:i}]});
      const node=g.nodes.length;g.nodes[0].children.push(node);g.nodes.push({name:p.name,mesh:i,translation:p.pivot.map(x=>x*scale)});
      const q=[],translations=[];for(let j=0;j<=8;j++){const state=pose(p,mode,j*Math.PI/4,span),a=state.angle/2;q.push(0,0,Math.sin(a),Math.cos(a));translations.push(p.pivot[0]*scale,p.pivot[1]*scale,(p.pivot[2]+state.zSplay)*scale);}animate(node,"rotation",q,"VEC4");if(p.id>=1&&p.id<=4)animate(node,"translation",translations,"VEC3");
    });
    g.animations.push({name:mode,samplers,channels});g.buffers[0].byteLength=len;
    const raw=new TextEncoder().encode(JSON.stringify(g)),jl=(raw.length+3)&~3,bl=(len+3)&~3,buf=new ArrayBuffer(12+8+jl+8+bl),d=new DataView(buf),bytes=new Uint8Array(buf);
    d.setUint32(0,0x46546c67,true);d.setUint32(4,2,true);d.setUint32(8,buf.byteLength,true);d.setUint32(12,jl,true);d.setUint32(16,0x4e4f534a,true);bytes.fill(32,20,20+jl);bytes.set(raw,20);d.setUint32(20+jl,bl,true);d.setUint32(24+jl,0x004e4942,true);
    let at=28+jl;for(const c of chunks){bytes.set(c,at);at+=c.length;}return buf;
  }
  return {names,colors,bounds,alphaMask,edt,segment,paint,nearestFill,relax,poisson,mesh,build,pose,transform,outline,repairPinholes,glb};
})();
if (typeof module !== 'undefined') module.exports = Inflate3D;
