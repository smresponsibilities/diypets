function auditArchive(files,decode){
 const result={files:0,cards:0,frames:0,blank:0,nonbinary:0,transparentRGB:0,issues:[],staticCards:[],duplicateFrames:0,duplicateCards:[],groups:{},candidates:{},provenance:{},crossAction:{}};
 for(const {path,cards} of files){
  result.files++;const expected=path.startsWith("history-early/")?4:path.startsWith("history-middle/")?6:path.startsWith("history-late/")?8:path.startsWith("smoke/")?4:path.includes("/all/")?11:path.includes("/imp-5/")?2:3;
  if(cards.length!==expected||new Set(cards.map(c=>c.id)).size!==cards.length)result.issues.push([path,"card count/ids",cards.length,expected]);
  const seen=new Map();
  for(const c of cards){
   result.cards++; const name=c.id, p=result.provenance[name]??=[];const prov=c.sha+"|"+c.blob+"|"+c.engine;if(!p.includes(prov))p.push(prov);
   const group=path.startsWith("history")?"historical":path.startsWith("smoke")?"smoke":c.id.split("-").slice(0,2).join("-");
   const stats=result.groups[group]??={cards:0,frames:0,border:0,newRGB:0,holes:0,islands:0,jitter:0,walkRunBorder:0,runJitter:0,runCards:0,static:0};
   const a=result.candidates[name]??={cards:0,frames:0,border:0,newRGB:0,holes:0,islands:0,jitter:0,walkRunBorder:0,runJitter:0,runCards:0,static:0};
   for(const q of [a,stats]){q.cards++;for(const k of ["border","newRGB","holes","islands","jitter"])q[k]+=c.metrics[k];if(/(?:walk|run)\.json$/.test(path))q.walkRunBorder+=c.metrics.border;if(/run\.json$/.test(path)){q.runCards++;q.runJitter+=c.metrics.jitter;}}
   try{
    const d=decode(c.png);if(d.w!==c.w*8||d.h!==c.h||c.frames.length!==8)throw Error("dimensions");
    let hashes=[],real=[];
    for(let k=0;k<8;k++){let area=0,low=-1,border=0,h=2166136261,arr=new Uint32Array(c.w*c.h);for(let y=0;y<c.h;y++)for(let x=0;x<c.w;x++){const off=(y*d.w+k*c.w+x)*4,alpha=d.out[off+3],v=(d.out[off]<<24)|(d.out[off+1]<<16)|(d.out[off+2]<<8)|alpha;arr[y*c.w+x]=v;h=Math.imul(h^v,16777619);if(alpha){area++;low=y;if(x===0||y===0||x===c.w-1||y===c.h-1)border++;if(alpha!==255)result.nonbinary++;}else if(v)result.transparentRGB++;}
    if(!area)result.blank++;let f=c.frames[k];if(area!==f.area||low!==f.low||border!==f.border.length)result.issues.push([path,name,k,"area/low/border",area,low,border]);for(const key of ["border","novel","hole"])if(!f[key].every(i=>Number.isInteger(i)&&i>=0&&i<c.w*c.h))result.issues.push([path,name,k,"out of bounds",key]);
    const dupe=real.some((p,i)=>hashes[i]===h&&p.every((v,i)=>v===arr[i]));if(dupe)result.duplicateFrames++;real.push(arr);hashes.push(h);result.frames++;stats.frames++;a.frames++;
    }
    if(real.slice(1).every(p=>p.every((v,i)=>v===real[0][i]))){result.staticCards.push([path,name]);stats.static++;a.static++;}
    const fp=c.w+"x"+c.h+":"+hashes.join(",");if(seen.has(fp)){const prior=seen.get(fp);if(prior.real.every((p,i)=>p.every((v,j)=>v===real[i][j])))result.duplicateCards.push([path,prior.id,name]);}else seen.set(fp,{id:name,real});
    const action=path.match(/(walk|run|breathe)\.json$/)?.[1];if(action){const key=path.replace(/(walk|run|breathe)\.json$/,"")+"|"+name;(result.crossAction[key]??={})[action]=fp;}
   }catch(e){result.issues.push([path,name,String(e)]);}
  }
 }return result;
}