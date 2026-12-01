'use strict';
importScripts('runtime.js');
const ids=['dbb403dc4aecbede6d1918df0cbbb31ae81e4644','73695feb4909f8b855584f1d6a2c3760c5e2508e','56fb8981a672484c37db977561c0ab4ebea2423f','5a786e0bb474d0be071a3a7f4d90d865c5201f2e'];
async function read(path){const r=await fetch(path);if(!r.ok)throw Error(path+' HTTP '+r.status);return r.text();}
let runtime;
async function init(){if(!runtime)runtime=Promise.all([read('../tools/render-helper.txt'),...ids.map(id=>read('engines/'+id+'.js'))]).then(([h,...src])=>createLiveRuntime(h,Object.fromEntries(ids.map((id,i)=>[id,src[i]])))).catch(e=>{runtime=null;throw e});return runtime;}
let queue=Promise.resolve();
self.onmessage=event=>{const {id,op,args=[]}=event.data;queue=queue.then(async()=>{try{const r=await init();let result;if(op==='catalog')result=r.candidates;else if(op==='asset'){const [name]=args;if(!['polar_bear','highland_cow','dog','goat','stegosaurus'].includes(name))throw Error('Unknown mascot');result=r.tile(await read('assets/'+name+'.xml'));}else if(['auto','render','fixture','gif'].includes(op))result=r[op](...args);else throw Error('Unknown operation');self.postMessage({id,result});}catch(e){self.postMessage({id,error:String(e.message||e)});}});};
