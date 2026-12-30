'use strict';
importScripts('runtime.js');
const ids=['dbb403dc4aecbede6d1918df0cbbb31ae81e4644','73695feb4909f8b855584f1d6a2c3760c5e2508e','56fb8981a672484c37db977561c0ab4ebea2423f','5a786e0bb474d0be071a3a7f4d90d865c5201f2e'];
async function read(path){const r=await fetch(path);if(!r.ok)throw Error(path+' HTTP '+r.status);return r.text();}
const ext={presealed:'engines/presealed-mls.js'};
let runtime;
async function init(){if(!runtime)runtime=Promise.all([read('../tools/render-helper.txt'),...ids.map(id=>read('engines/'+id+'.js')),read(ext.presealed)]).then(([h,...all])=>{const src=all.slice(0,ids.length),ex={presealed:all[ids.length]};return createLiveRuntime(h,Object.fromEntries(ids.map((id,i)=>[id,src[i]])),ex)}).catch(e=>{runtime=null;throw e});return runtime;}

const ORT_URL='https://cdn.jsdelivr.net/npm/onnxruntime-web@1.20.1/dist/ort.min.js';
const ORT_PATH='https://cdn.jsdelivr.net/npm/onnxruntime-web@1.20.1/dist/';
const MODEL_URL='https://huggingface.co/tomjackson2023/rembg/resolve/cd3a3d6767a7859efea31ef0f2f373582cf06d82/u2netp.onnx';
const MODEL_SHA='309c8469258dda742793dce0ebea8e6dd393174f89934733ecc8b14c76f4ddd8';
let sessionPromise;
async function getCutoutSession(){
 if(!sessionPromise)sessionPromise=(async()=>{
  if(!self.crypto?.subtle)throw Error('AI cutout requires HTTPS or localhost');
  const res=await fetch(MODEL_URL,{credentials:'omit'});if(!res.ok)throw Error('Model download HTTP '+res.status);
  const model=await res.arrayBuffer();if(model.byteLength!==4574861)throw Error('Unexpected u2netp model length');
  const digest=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',model)),x=>x.toString(16).padStart(2,'0')).join('');
  if(digest!==MODEL_SHA)throw Error('u2netp model SHA-256 mismatch');
  if(!self.ort)importScripts(ORT_URL);
  ort.env.wasm.numThreads=1;ort.env.wasm.proxy=false;ort.env.wasm.wasmPaths=ORT_PATH;
  return ort.InferenceSession.create(model,{executionProviders:['wasm']});
 })().catch(e=>{sessionPromise=null;throw e});
 return sessionPromise;
}
async function aiCutout({rgba,w,h}){
 if(!Number.isInteger(w)||!Number.isInteger(h)||w<3||h<3||w>512||h>512||rgba.length!==w*h*4)throw Error('Invalid AI source');
 const session=await getCutoutSession(),size=320,n=size*size,data=new Float32Array(n*3),means=[.485,.456,.406],std=[.229,.224,.225];let max=1;
 for(let i=0;i<rgba.length;i+=4)if(rgba[i+3])max=Math.max(max,rgba[i],rgba[i+1],rgba[i+2]);
 for(let y=0;y<size;y++)for(let x=0;x<size;x++){let sx=Math.min(w-1,Math.floor((x+.5)*w/size)),sy=Math.min(h-1,Math.floor((y+.5)*h/size)),i=(sy*w+sx)*4,j=y*size+x;for(let c=0;c<3;c++){let v=rgba[i+3]?rgba[i+c]/max:1;data[c*n+j]=(v-means[c])/std[c];}}
 const out=await session.run({[session.inputNames[0]]:new ort.Tensor('float32',data,[1,3,size,size])});
 const t=out[session.outputNames[0]],m=t.data;if(m.length<n)throw Error('Unexpected u2netp output');
 let lo=Infinity,hi=-Infinity;for(let i=0;i<n;i++){lo=Math.min(lo,m[i]);hi=Math.max(hi,m[i]);}if(!(hi>lo))throw Error('Empty AI confidence map');
 const mask=new Uint8Array(w*h);for(let y=0;y<h;y++)for(let x=0;x<w;x++){let i=Math.min(size-1,Math.floor((y+.5)*size/h))*size+Math.min(size-1,Math.floor((x+.5)*size/w));mask[y*w+x]=(m[i]-lo)/(hi-lo)>=.5?255:0;}
 return {mask:Array.from(mask),modelSha:MODEL_SHA};
}

let queue=Promise.resolve();
self.onmessage=event=>{const {id,op,args=[]}=event.data;queue=queue.then(async()=>{try{let result;if(op==='aiCutout'){result=await aiCutout(...args);self.postMessage({id,result});return;}const r=await init();if(op==='catalog')result=r.candidates;else if(op==='asset'){const [name]=args;if(!['polar_bear','highland_cow','dog','goat','stegosaurus'].includes(name))throw Error('Unknown mascot');result=r.tile(await read('assets/'+name+'.xml'));}else if(op==='fixturePath'){const [path]=args;if(typeof path!=='string'||!path.trim()||/^javascript:/i.test(path))throw Error('Invalid fixture path');const rel=/^(https?:)?\/\/|^\.\.?\/|^\//.test(path)?path:'../../'+path.replace(/^\/+/,'');const res=await fetch(rel);if(!res.ok)throw Error('Fixture HTTP '+res.status);result=r.decodePng(new Uint8Array(await res.arrayBuffer()));}else if(['auto','render','fixture','gif','pack'].includes(op))result=r[op](...args);else throw Error('Unknown operation');self.postMessage({id,result});}catch(e){self.postMessage({id,error:String(e.message||e)});}});};
