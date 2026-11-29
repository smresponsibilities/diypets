/* DIYPets 3D inflator: deterministic, dependency-free core; pixel units, Y up, Z toward viewer. */
const Inflate3D = (function makeCore(){
  "use strict";
  const names=["Torso + head","Near front leg","Far front leg","Near back leg","Far back leg","Tail","Near ear","Far ear"];
  const inflationDefaults=Object.freeze([1,.72,.72,.72,.72,.55,.45,.45]);
  const colors=["#48a9ff","#f3a83c","#d56cde","#59d58c","#ec6c6c","#e6da59","#85d9e8","#ac91ff"];
  const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
  /** @typedef {{mask:Uint8Array,w:number,h:number}} GridMask */
  /** @typedef {{position:Float32Array,normal:Float32Array,uv:Float32Array,indices:Uint32Array,joints?:Uint8Array,weights?:Float32Array}} Mesh3D */
  /** @typedef {{pivots:Float32Array,parents:Int16Array}} Skeleton3D */
  function gridMask(mask,w,h){if(!(mask instanceof Uint8Array)||!Number.isInteger(w)||!Number.isInteger(h)||w<1||h<1||mask.length!==w*h)throw Error("Invalid GridMask");return {mask,w,h};}
  function bounds(mask,w,h){
    let l=w,t=h,r=-1,b=-1;
    for(let y=0;y<h;y++)for(let x=0;x<w;x++)if(mask[y*w+x]){l=Math.min(l,x);r=Math.max(r,x);t=Math.min(t,y);b=Math.max(b,y);}
    return r<0?null:{l,t,r,b,width:r-l+1,height:b-t+1};
  }
  function alphaMask(rgba,threshold=128){const m=new Uint8Array(rgba.length/4);for(let i=0;i<m.length;i++)m[i]=rgba[i*4+3]>=threshold?1:0;return m;}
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
  // GridMask: {mask: Uint8Array, w, h}; potential fields are Float32Array.
  // Collision-checked FNV-1a keys; bounded LRU. No frame/camera dependency.
  const fieldCache=new Map();let fieldSolves=0,fieldHits=0;
  function maskHash(mask,w,h){
    let hash=2166136261;
    for(let i=0;i<mask.length;i++)hash=Math.imul(hash^mask[i],16777619);
    return w+"x"+h+":"+(hash>>>0).toString(16);
  }
  function cachedField(mask,w,h,c=1){
    if(!Number.isFinite(c)||c<=0)throw Error("Inflation c must be positive");
    const key=maskHash(mask,w,h)+":"+c,entry=fieldCache.get(key);
    if(entry&&entry.mask.length===mask.length&&entry.mask.every((v,i)=>v===mask[i])){
      fieldHits++;fieldCache.delete(key);fieldCache.set(key,entry);return entry.field.slice();
    }
    const field=poisson(mask,w,h);fieldSolves++;
    // Linearity of Delta u=-c: solve at c=1 then scale potential.
    for(let i=0;i<field.length;i++)field[i]*=c;
    fieldCache.set(key,{mask:mask.slice(),field});
    if(fieldCache.size>32)fieldCache.delete(fieldCache.keys().next().value);
    return field.slice();
  }
  function cacheStats(){return {solves:fieldSolves,hits:fieldHits,entries:fieldCache.size};}
  function clearFieldCache(){fieldCache.clear();fieldSolves=fieldHits=0;}
  // Shared joint-domain potential. The union has no internal zero-Dirichlet
  // wall. Blend its height into each overlapping closed shell at the socket,
  // tapering strictly to zero at the shell's exterior contour.
  function jointField(mask,body,w,h,c,bodyField){
    const local=cachedField(mask,w,h,c),overlap=Uint8Array.from(mask,(v,i)=>+(v&&body[i]));
    if(!overlap.some(Boolean))return local;
    const union=Uint8Array.from(mask,(v,i)=>+(v||body[i]));
    const shared=cachedField(union,w,h,1),distance=edt(mask,w,h);
    // Distance to overlap in Euclidean pixels (zero inside overlap).
    const outside=Uint8Array.from(overlap,v=>1-v),toSocket=edt(outside,w,h);
    for(let i=0;i<local.length;i++)if(mask[i]){
      const t=clamp(distance[i]/3,0,1)*clamp(1-toSocket[i]/4,0,1);
      const blend=t*t*(3-2*t);
      // On the shared socket, the same torso potential sets the target;
      // just beyond it the continuous union potential supplies the extension.
      const target=body[i]?bodyField[i]:shared[i];
      local[i]=(1-blend)*local[i]+blend*target;
    }
    return local;
  }
  // Marching triangles on pixel centers. The shared center resolves diagonal saddles
  // without a non-manifold corner. Boundary intersections are welded front-to-back.
  function mesh(mask,w,h,depth=1,field=cachedField(mask,w,h,1)){
    const position=[],uv=[],indices=[],map=new Map();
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
  function build(rgba,labels,w,h,{depth=1,offset=.09,infer=true,pivots={},inflation=inflationDefaults}={}){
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
    const out=[],bodyField=cachedField(shape,w,h,inflation[0]??1);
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
      // Tail and manually painted ears also receive a closed overlapping
      // cap. Grow only into the torso, never into transparent exterior.
      let rootMask=null,attachment=null;
      if(id>=5){
        const steps=new Int8Array(w*h);steps.fill(-1);
        const q=new Int32Array(w*h);let head=0,tail=0,sx=0,sy=0,count=0;
        for(let i=0;i<seed.length;i++)if(seed[i]){steps[i]=0;q[tail++]=i;}
        while(head<tail){
          const i=q[head++],x=i%w,y=i/w|0;if(steps[i]>=4)continue;
          for(const j of [x?i-1:-1,x+1<w?i+1:-1,y?i-w:-1,y+1<h?i+w:-1]){
            if(j<0||steps[j]>=0||!shape[j])continue;
            steps[j]=steps[i]+1;m[j]=1;q[tail++]=j;
            if(steps[j]===1){sx+=j%w;sy+=j/w|0;count++;}
          }
        }
        if(count){
          attachment=[sx/count,sy/count];rootMask=Uint8Array.from(steps,v=>+(v>=3));
        }
      }
      const c=inflation[id]??inflationDefaults[id];
      const field=id===0?bodyField:jointField(m,shape,w,h,c,bodyField);
      const geom=mesh(m,w,h,depth,field),texture=nearestFill(rgba,seed,w,h);
      const p=pivots[id]||pivots[inferred?id-1:-1]||attachment||[(b.l+b.r)/2,id===5?(b.t+b.b)/2:id>=6?b.b:b.t-Math.min(2,Math.floor(b.height*.15))];
      const z=id===1||id===3?span*offset:id===2||id===4?-span*offset:0,shift=inferred?3:0;
      if(inferred){
        for(let j=0;j<geom.position.length;j+=3)geom.position[j]+=shift;
        for(let j=0;j<geom.uv.length;j+=2)geom.uv[j]=clamp((b.l+b.r+1)/w-geom.uv[j],0,1);
        for(let j=0;j<texture.length;j+=4)for(let k=0;k<3;k++)texture[j+k]=Math.round(texture[j+k]*.82);
      }
      const part={id,name:names[id],inferred,pivot:[p[0]+.5-w/2+shift,h/2-p[1]-.5,z],offset:z,geometry:geom,texture,inflation:c,socketY:h/2-b.t+.5,freeY:h/2-b.t+.5-Math.max(3,b.height*.35),rootMask,gridW:w,gridH:h};
      part.joint=out.length;
      skinWeights(part);
      out.push(part);
    }
    const envelope=depthEnvelope(out[0].geometry,w,h);
    for(const p of out)if(p.id>=1&&p.id<=4){p.clearanceContext={envelope,w,h};refreshClearance(p);}
    return out;
  }
  // Mesh3D stores typed geometry and four-component skin attributes.
  // Bounded graph-biharmonic socket weights: minimize ||Lw||^2 on the
  // four-ring free band with fixed root=0 / limb=1 Dirichlet anchors.
  // L is the symmetric combinatorial graph Laplacian; projected gradient
  // preserves [0,1], and the complementary root weight sums exactly to one.
  function skinWeights(part){
    const g=part.geometry,n=g.position.length/3,joints=new Uint8Array(n*4),weights=new Float32Array(n*4);
    if(part.id===0){for(let i=0;i<n;i++)weights[i*4]=1;g.joints=joints;g.weights=weights;return g;}
    // Only the attachment cap blends; the visible distal limb is rigid.
    const adj=Array.from({length:n},()=>[]);
    for(let i=0;i<g.indices.length;i+=3){
      const a=g.indices[i],b=g.indices[i+1],c=g.indices[i+2];
      adj[a].push(b,c);adj[b].push(a,c);adj[c].push(a,b);
    }
    let maxDegree=1;
    for(let i=0;i<n;i++){adj[i].sort((a,b)=>a-b);adj[i]=adj[i].filter((v,j,a)=>!j||v!==a[j-1]);maxDegree=Math.max(maxDegree,adj[i].length);}
    const ring=new Int8Array(n);ring.fill(-1);const q=new Int32Array(n);let head=0,tail=0;
    if(part.id>=1&&part.id<=4){
      for(let i=0;i<n;i++)if(g.position[i*3+1]>=part.socketY+2){ring[i]=0;q[tail++]=i;}
    }else if(part.rootMask){
      const w=part.gridW,h=part.gridH;
      for(let i=0;i<n;i++){const x=clamp(Math.floor(g.position[i*3]+w/2),0,w-1),y=clamp(Math.floor(h/2-g.position[i*3+1]),0,h-1);if(part.rootMask[y*w+x]){ring[i]=0;q[tail++]=i;}}
    }
    while(head<tail){const i=q[head++];if(ring[i]>=4)continue;for(const j of adj[i])if(ring[j]<0){ring[j]=ring[i]+1;q[tail++]=j;}}
    const u=new Float64Array(n),lap=new Float64Array(n),free=[];
    for(let i=0;i<n;i++){u[i]=ring[i]<0?1:ring[i]/4;if(ring[i]>0&&ring[i]<4)free.push(i);}
    // Rotation-constrained local/global ARAP regularizer in pose space.
    // Each local step fits the optimal Z-axis rotation of incident 3D edges.
    // The global step updates ONLY the scalar weights, so the result remains
    // standard glTF linear skinning (not an incompatible per-frame mesh edit).
    // Minimize a combination of graph biharmonic and edge rigidity energies.
    const activeSet=new Set(free);for(const i of free)for(const j of adj[i])activeSet.add(j);
    const active=Array.from(activeSet).sort((a,b)=>a-b),pos=g.position;
    const poses=[-.4,.4].map(angle=>{
      const cs=Math.cos(angle),sn=Math.sin(angle),D=new Float64Array(n*3),rotation=new Float64Array(n*2);
      for(let i=0;i<n;i++){
        const x=pos[i*3]-part.pivot[0],y=pos[i*3+1]-part.pivot[1];
        D[i*3]=(cs-1)*x-sn*y;D[i*3+1]=sn*x+(cs-1)*y;
        D[i*3+2]=Math.sign(part.offset)*Math.abs(sn)*1.5;
      }
      return {D,rotation};
    });
    function local(){
      for(const {D,rotation} of poses)for(const i of active){
        let dot=0,cross=0;
        for(const j of adj[i]){
          const x=pos[i*3]-pos[j*3],y=pos[i*3+1]-pos[j*3+1];
          const X=x+u[i]*D[i*3]-u[j]*D[j*3],Y=y+u[i]*D[i*3+1]-u[j]*D[j*3+1];
          dot+=x*X+y*Y;cross+=x*Y-y*X;
        }
        const len=Math.hypot(dot,cross);rotation[i*2]=len>1e-12?dot/len:1;rotation[i*2+1]=len>1e-12?cross/len:0;
      }
    }
    function rigidityGradient(i){
      let grad=0;
      for(const {D,rotation} of poses)for(const j of adj[i]){
        const x=pos[i*3]-pos[j*3],y=pos[i*3+1]-pos[j*3+1];
        const c=(rotation[i*2]+rotation[j*2])*.5,s=(rotation[i*2+1]+rotation[j*2+1])*.5;
        const X=x+u[i]*D[i*3]-u[j]*D[j*3]-(c*x-s*y),Y=y+u[i]*D[i*3+1]-u[j]*D[j*3+1]-(s*x+c*y);
        const Z=u[i]*D[i*3+2]-u[j]*D[j*3+2];
        grad+=D[i*3]*X+D[i*3+1]*Y+D[i*3+2]*Z;
      }
      return grad;
    }
    const lambda=.035;
    let maxD=0;for(const {D} of poses)for(const i of active)maxD=Math.max(maxD,D[i*3]**2+D[i*3+1]**2+D[i*3+2]**2);
    const step=.8/(4*maxDegree*maxDegree+8*lambda*maxDegree*maxD),gradients=new Float64Array(free.length);
    function energy(){
      let bending=0,rigidity=0;
      for(const i of active){let v=adj[i].length*u[i];for(const j of adj[i])v-=u[j];bending+=v*v;}
      for(const {D,rotation} of poses)for(const i of free)for(const j of adj[i]){
        const x=pos[i*3]-pos[j*3],y=pos[i*3+1]-pos[j*3+1],c=(rotation[i*2]+rotation[j*2])*.5,s=(rotation[i*2+1]+rotation[j*2+1])*.5;
        const X=x+u[i]*D[i*3]-u[j]*D[j*3]-(c*x-s*y),Y=y+u[i]*D[i*3+1]-u[j]*D[j*3+1]-(s*x+c*y),Z=u[i]*D[i*3+2]-u[j]*D[j*3+2];
        rigidity+=X*X+Y*Y+Z*Z;
      }
      return {bending,rigidity,combined:bending+lambda*rigidity};
    }
    local();const initial=energy();
    for(let k=0;k<96&&free.length;k++){
      if(k%8===0)local();
      for(const i of active){let v=adj[i].length*u[i];for(const j of adj[i])v-=u[j];lap[i]=v;}
      for(let k=0;k<free.length;k++){const i=free[k];let grad=adj[i].length*lap[i];for(const j of adj[i])grad-=lap[j];gradients[k]=grad+lambda*rigidityGradient(i);}
      for(let k=0;k<free.length;k++){const i=free[k];u[i]=clamp(u[i]-step*gradients[k],0,1);}
    }
    local();g.skinDiagnostics={freeVertices:free.length,initial,final:energy()};
    for(let i=0;i<n;i++){weights[i*4+1]=u[i];joints[i*4+1]=weights[i*4+1]>0?part.joint:0;weights[i*4]=1-weights[i*4+1];}
    g.joints=joints;g.weights=weights;return g;
  }
  // Conservative projected triangle depth envelope for the torso. Every
  // touched grid cell receives the largest absolute depth of its triangles.
  function depthEnvelope(g,w,h){
    const out=new Float32Array(w*h),p=g.position,idx=g.indices;
    for(let k=0;k<idx.length;k+=3){
      const a=idx[k]*3,b=idx[k+1]*3,c=idx[k+2]*3;
      const l=Math.max(0,Math.floor(Math.min(p[a],p[b],p[c])+w/2)),r=Math.min(w-1,Math.floor(Math.max(p[a],p[b],p[c])+w/2));
      const t=Math.max(0,Math.floor(h/2-Math.max(p[a+1],p[b+1],p[c+1]))),bt=Math.min(h-1,Math.floor(h/2-Math.min(p[a+1],p[b+1],p[c+1])));
      const z=Math.max(Math.abs(p[a+2]),Math.abs(p[b+2]),Math.abs(p[c+2]),.001);
      for(let y=t;y<=bt;y++)for(let x=l;x<=r;x++)out[y*w+x]=Math.max(out[y*w+x],z);
    }
    return out;
  }
  // Bound the swept XY projection of every fully rigid distal triangle over
  // the ENTIRE allowed [-.4,+.4] rotation arc. A radius*half-angle expansion
  // is conservative by the chord-length bound, including intermediate poses.
  // Intentional attachment/socket overlap is excluded. The returned outward
  // translation clears the torso envelope by 0.25 px throughout the arc.
  function refreshClearance(part){
    if(!part.clearanceContext)return 0;
    const {envelope,w,h}=part.clearanceContext,g=part.geometry,p=g.position,idx=g.indices,weights=g.weights;
    const [px,py]=part.pivot,side=Math.sign(part.offset),step=.05,half=step/2;
    const rotations=Array.from({length:16},(_,i)=>{const a=-.4+(i+.5)*step;return [Math.cos(a),Math.sin(a)];});
    let required=0,triangles=0;
    for(let k=0;k<idx.length;k+=3){
      const ia=idx[k],ib=idx[k+1],ic=idx[k+2],a=ia*3,b=ib*3,c=ic*3;
      if(weights[ia*4+1]<1||weights[ib*4+1]<1||weights[ic*4+1]<1||Math.max(p[a+1],p[b+1],p[c+1])>part.freeY)continue;
      triangles++;
      const ax=p[a]-px,ay=p[a+1]-py,bx=p[b]-px,by=p[b+1]-py,cx=p[c]-px,cy=p[c+1]-py;
      const pad=half*Math.max(Math.hypot(ax,ay),Math.hypot(bx,by),Math.hypot(cx,cy))+1e-5;
      const minDepth=Math.abs(part.offset)+Math.min(side*p[a+2],side*p[b+2],side*p[c+2]);
      for(const [cs,sn] of rotations){
        const x0=ax*cs-ay*sn,x1=bx*cs-by*sn,x2=cx*cs-cy*sn,y0=ax*sn+ay*cs,y1=bx*sn+by*cs,y2=cx*sn+cy*cs;
        const l=Math.max(0,Math.floor(px+w/2+Math.min(x0,x1,x2)-pad)),r=Math.min(w-1,Math.floor(px+w/2+Math.max(x0,x1,x2)+pad));
        const t=Math.max(0,Math.floor(h/2-py-Math.max(y0,y1,y2)-pad)),bt=Math.min(h-1,Math.floor(h/2-py-Math.min(y0,y1,y2)+pad));
        for(let y=t;y<=bt;y++)for(let x=l;x<=r;x++){const z=envelope[y*w+x];if(z>0)required=Math.max(required,z+.25-minDepth);}
      }
    }
    part.clearance=Math.max(0,required);part.clearanceTriangles=triangles;
    return part.clearance;
  }
  // Skeleton3D: joint index zero is the body/root, other joints are direct
  // children. Bind pivots are in mascot pixel-space, Y up.
  function skeleton(parts){
    const pivots=new Float32Array(parts.length*3),parents=new Int16Array(parts.length);
    parents.fill(0);parents[0]=-1;
    for(let i=1;i<parts.length;i++)pivots.set(parts[i].pivot,i*3);
    return {pivots,parents};
  }
  function skinMatrices(part,mode,phase,span,bake=false){
    const p=pose(part,mode,phase,span),bob=bake&&mode!=="hop"?0:p.bob;
    const root=new Float32Array([1,0,0,0,0,1,0,0,0,0,1,0,0,bob,part.offset,1]);
    const limb=transform(part,mode,phase,span);
    if(bake&&mode!=="hop")limb[13]-=p.bob;
    return {root,limb};
  }
  // CPU equivalent of the browser shader and standard glTF linear skinning,
  // used for regression/port parity; no DOM or GPU dependency.
  function skinPoint(part,i,mode,phase,span){
    const g=part.geometry,{root,limb}=skinMatrices(part,mode,phase,span),x=g.position[i*3],y=g.position[i*3+1],z=g.position[i*3+2],a=g.weights[i*4],b=g.weights[i*4+1];
    return [a*(x+root[12])+b*(limb[0]*x+limb[4]*y+limb[12]),a*(y+root[13])+b*(limb[1]*x+limb[5]*y+limb[13]),z+a*root[14]+b*limb[14]];
  }
  function pose(part,mode,phase,span){
    const leg=part.id>=1&&part.id<=4,sign=[0,1,-1,-1,1,1][part.id];
    const bob=mode==="hop"?Math.round(Math.max(0,Math.sin(phase/2))*span*.13):Math.round(Math.sin(phase)*1.5);
    const angle=leg?(mode==="walk"?sign*.40*Math.sin(phase):mode==="hop"?sign*.19*Math.sin(phase/2):0):part.id===5&&mode==="hop"?.08*Math.sin(phase):0;
    const zSplay=leg?Math.sign(part.offset)*((part.clearance||0)+Math.abs(Math.sin(angle))*1.5):0;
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
    const g={asset:{version:"2.0",generator:"DIYPets pure-math inflator"},scene:0,scenes:[{nodes:[]}],nodes:[],meshes:[],materials:[],textures:[],images:[],samplers:[{magFilter:9728,minFilter:9728,wrapS:33071,wrapT:33071}],accessors:[],bufferViews:[],buffers:[{byteLength:0}],skins:[],animations:[]};
    const chunks=[];let len=0;
    function view(arr,target){const bytes=new Uint8Array(arr.buffer,arr.byteOffset,arr.byteLength),padding=(4-len%4)%4;if(padding){chunks.push(new Uint8Array(padding));len+=padding;}
      const v={buffer:0,byteOffset:len,byteLength:bytes.length};if(target)v.target=target;g.bufferViews.push(v);chunks.push(bytes);len+=bytes.length;return g.bufferViews.length-1;}
    function accessor(arr,type,componentType,target,minmax=false){const stride={SCALAR:1,VEC2:2,VEC3:3,VEC4:4,MAT4:16}[type],a={bufferView:view(arr,target),componentType,count:arr.length/stride,type};
      if(minmax){a.min=Array(stride).fill(Infinity);a.max=Array(stride).fill(-Infinity);for(let i=0;i<arr.length;i++){const j=i%stride;a.min[j]=Math.min(a.min[j],arr[i]);a.max[j]=Math.max(a.max[j],arr[i]);}}
      g.accessors.push(a);return g.accessors.length-1;}
    const span=Math.max(w,h),scale=1/span,sk=skeleton(parts);
    // Mesh nodes are scene siblings of the skeleton, all in common bind
    // coordinates. The root's bob must not be inherited twice by a mesh.
    g.nodes.push({name:"Mascot root / torso bone",children:[]});
    g.scenes[0].nodes.push(0);
    const jointNodes=[0],ibm=new Float32Array(parts.length*16);
    for(let i=0;i<parts.length;i++){
      const x=sk.pivots[i*3]*scale,y=sk.pivots[i*3+1]*scale,z=sk.pivots[i*3+2]*scale;
      ibm.set([1,0,0,0,0,1,0,0,0,0,1,0,-x,-y,-z,1],i*16);
      if(i){const node=g.nodes.length;jointNodes.push(node);g.nodes[0].children.push(node);g.nodes.push({name:parts[i].name+" bone",translation:[x,y,z]});}
    }
    if(parts.length===1)delete g.nodes[0].children;
    g.skins.push({name:"Mascot skeleton",skeleton:0,joints:jointNodes,inverseBindMatrices:accessor(ibm,"MAT4",5126)});
    const channels=[],samplers=[],times=Float32Array.from({length:9},(_,i)=>i/8),time=accessor(times,"SCALAR",5126,undefined,true);
    function animate(node,path,values,type){
      const output=accessor(Float32Array.from(values),type,5126);
      channels.push({sampler:samplers.length,target:{node,path}});samplers.push({input:time,output,interpolation:"LINEAR"});
    }
    const bobs=[];for(let i=0;i<=8;i++)bobs.push(0,pose(parts[0],mode,i*Math.PI/4,span).bob*scale,0);animate(0,"translation",bobs,"VEC3");
    parts.forEach((p,i)=>{
      const {position,normal,uv,indices,joints,weights}=p.geometry,bind=new Float32Array(position.length);
      for(let j=0;j<position.length;j+=3){bind[j]=position[j]*scale;bind[j+1]=position[j+1]*scale;bind[j+2]=(position[j+2]+p.offset)*scale;}
      g.images.push({bufferView:view(pngs[i]),mimeType:"image/png"});g.textures.push({sampler:0,source:i});
      g.materials.push({name:p.name,pbrMetallicRoughness:{baseColorTexture:{index:i},metallicFactor:0,roughnessFactor:1}});
      g.meshes.push({name:p.name,primitives:[{attributes:{
        POSITION:accessor(bind,"VEC3",5126,34962,true),NORMAL:accessor(normal,"VEC3",5126,34962),
        TEXCOORD_0:accessor(uv,"VEC2",5126,34962),JOINTS_0:accessor(joints,"VEC4",5121,34962),
        WEIGHTS_0:accessor(weights,"VEC4",5126,34962)},indices:accessor(indices,"SCALAR",5125,34963),material:i,mode:4}]});
      g.scenes[0].nodes.push(g.nodes.length);g.nodes.push({name:p.name+" mesh",mesh:i,skin:0});
      if(i===0)return;
      const q=[],translations=[];
      for(let j=0;j<=8;j++){
        const state=pose(p,mode,j*Math.PI/4,span),a=state.angle/2;
        q.push(0,0,Math.sin(a),Math.cos(a));
        translations.push(p.pivot[0]*scale,p.pivot[1]*scale,(p.pivot[2]+state.zSplay)*scale);
      }
      animate(jointNodes[i],"rotation",q,"VEC4");animate(jointNodes[i],"translation",translations,"VEC3");
    });
    g.animations.push({name:mode,samplers,channels});g.buffers[0].byteLength=len;
    const raw=new TextEncoder().encode(JSON.stringify(g)),jl=(raw.length+3)&~3,bl=(len+3)&~3,buf=new ArrayBuffer(12+8+jl+8+bl),d=new DataView(buf),bytes=new Uint8Array(buf);
    d.setUint32(0,0x46546c67,true);d.setUint32(4,2,true);d.setUint32(8,buf.byteLength,true);d.setUint32(12,jl,true);d.setUint32(16,0x4e4f534a,true);bytes.fill(32,20,20+jl);bytes.set(raw,20);d.setUint32(20+jl,bl,true);d.setUint32(24+jl,0x004e4942,true);
    let at=28+jl;for(const c of chunks){bytes.set(c,at);at+=c.length;}return buf;
  }
  return {names,colors,gridMask,bounds,alphaMask,edt,segment,paint,nearestFill,relax,poisson,cachedField,cacheStats,clearFieldCache,jointField,mesh,build,inflationDefaults,skinWeights,depthEnvelope,refreshClearance,skeleton,skinMatrices,skinPoint,pose,transform,outline,repairPinholes,glb};
})();
if (typeof module !== 'undefined') module.exports = Inflate3D;
