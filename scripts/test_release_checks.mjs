import assert from "node:assert/strict";
import {mkdtempSync,mkdirSync,writeFileSync,readFileSync,unlinkSync,rmSync,symlinkSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {createHash} from "node:crypto";
import {archives,names,debArchive,releaseNames,checkAssetNames,parseChecksum,checkDigest,verifyReleaseMetadata,readWithRetry,verifyCrateAbsence,requireUnpublishedCrate,verifyLocalAssets,compareAssetSets,assembleVerifiedArtifacts} from "./release_checks.mjs";
const hash="a".repeat(64),metadata={"tagName":"v0.4.4","isDraft":true,"isPrerelease":false,"assets":[{"name":"diypets-aarch64-apple-darwin.tar.gz","size":5},{"name":"diypets-aarch64-apple-darwin.tar.gz.sha256","size":5},{"name":"diypets-x86_64-pc-windows-msvc.zip","size":5},{"name":"diypets-x86_64-pc-windows-msvc.zip.sha256","size":5},{"name":"diypets-x86_64-unknown-linux-gnu.tar.gz","size":5},{"name":"diypets-x86_64-unknown-linux-gnu.tar.gz.sha256","size":5},{"name":"diypets.skill","size":5}]};
const fixtures=[
["exact names",false,()=>checkAssetNames(names,names)],
["missing",true,()=>checkAssetNames(names.slice(1),names)],
["extra",true,()=>checkAssetNames([...names,"extra"],names)],
["duplicate",true,()=>checkAssetNames([...names.slice(1),names[1]],names)],
["traversal name",true,()=>checkAssetNames([...names.slice(1),"../"+names[0]],names)],
["sha LF",false,()=>{if(parseChecksum(hash+"  "+archives[0]+"\n",archives[0])!==hash)throw Error("wrong hash")}],
["sha CRLF",false,()=>parseChecksum(hash.toUpperCase()+" *"+archives[0]+"\r\n",archives[0])],
["wrong archive",true,()=>parseChecksum(hash+"  "+archives[1]+"\n",archives[0])],
["path traversal",true,()=>parseChecksum(hash+"  ../"+archives[0],archives[0])],
["extra checksum entry",true,()=>parseChecksum(hash+"  "+archives[0]+"\n"+hash+"  other\n",archives[0])],
["invalid hex",true,()=>parseChecksum("z".repeat(64)+"  "+archives[0],archives[0])],
["matching digest",false,()=>checkDigest(hash,hash,archives[0])],
["corrupt archive",true,()=>checkDigest(hash,"b".repeat(64),archives[0])],
["crate absent",false,()=>verifyCrateAbsence(404)],
["registry 200",true,()=>verifyCrateAbsence(200)],
["registry 401",true,()=>verifyCrateAbsence(401)],
["registry 403",true,()=>verifyCrateAbsence(403)],
["registry 429",true,()=>verifyCrateAbsence(429)],
["registry 500",true,()=>verifyCrateAbsence(500)],
["registry 503",true,()=>verifyCrateAbsence(503)],
["draft correct",false,()=>verifyReleaseMetadata(metadata,"v0.4.4",true)],
["published collision",true,()=>verifyReleaseMetadata({...metadata,isDraft:false},"v0.4.4",true)],
["published recovery",false,()=>verifyReleaseMetadata({...metadata,isDraft:false},"v0.4.4",false)],
["wrong tag",true,()=>verifyReleaseMetadata({...metadata,tagName:"v0.4.3"},"v0.4.4",true)],
["prerelease",true,()=>verifyReleaseMetadata({...metadata,isPrerelease:true},"v0.4.4",true)],
["empty upload",true,()=>verifyReleaseMetadata({...metadata,assets:metadata.assets.map((a,i)=>i===0?{...a,size:0}:a)},"v0.4.4",true)]
];
for(const [name,fail,fn] of fixtures){if(fail)assert.throws(fn,undefined,name);else assert.doesNotThrow(fn,name)}
const retries=[["retry transient",[503,502,200],200,3],["no retry auth",[403,200],403,1],["retry 429",[429,404],404,2],["exhaustion",[503,503,503,503,200],503,4],["network retry",["error",200],200,2],["network exhausted",["error","error","error","error"],"error",4]];
for(const [name,statuses,expected,calls] of retries){let n=0,result;try{result=(await readWithRetry(async()=>{const v=statuses[n++];if(v==="error")throw Error("network");return {status:v}},{sleep:async()=>{}})).status}catch{result="error"}assert.equal(result,expected,name);assert.equal(n,calls,name)}
const root=mkdtempSync(join(tmpdir(),"diypets-release-test-"));
try{
 const a=join(root,"local"),b=join(root,"remote");mkdirSync(a);mkdirSync(join(a,"dist"));mkdirSync(b);
 const put=(name,body)=>{writeFileSync(join(a,name==="diypets.skill"?"dist/"+name:name),body);writeFileSync(join(b,name),body)};
 for(const name of archives){const body=Buffer.from("fixture "+name);put(name,body);put(name+".sha256",createHash("sha256").update(body).digest("hex")+"  "+name+"\n")}
 put("diypets.skill","fixture skill");
 const original=verifyLocalAssets(a);
 compareAssetSets(original,verifyLocalAssets(b,true));
 writeFileSync(join(b,"diypets.skill"),"changed skill");
 assert.throws(()=>compareAssetSets(original,verifyLocalAssets(b,true)));
 writeFileSync(join(b,"diypets.skill"),"fixture skill");
 writeFileSync(join(a,"extra"),"unexpected");
 assert.throws(()=>verifyLocalAssets(a));unlinkSync(join(a,"extra"));
 const archive=join(a,archives[0]);const body=readFileSync(archive);
 writeFileSync(archive,"corrupt");assert.throws(()=>verifyLocalAssets(a));
 writeFileSync(archive,body);
 unlinkSync(archive);assert.throws(()=>verifyLocalAssets(a));
 symlinkSync(join(b,archives[0]),archive);assert.throws(()=>verifyLocalAssets(a));
 unlinkSync(archive);writeFileSync(archive,body);
 compareAssetSets(original,verifyLocalAssets(a));
 const tag="v0.4.5",deb=debArchive(tag),debBody=Buffer.from("fixture deb");
 assert.equal(deb,"diypets_0.4.5-1_amd64.deb");
 assert.throws(()=>debArchive("v0.4.5-rc"));
 assert.throws(()=>verifyLocalAssets(a,false,tag));
 put(deb,debBody);put(deb+".sha256",createHash("sha256").update(debBody).digest("hex")+"  "+deb+"\n");
 compareAssetSets(verifyLocalAssets(a,false,tag),verifyLocalAssets(b,true,tag),tag);
 const newMetadata={...metadata,tagName:tag,assets:releaseNames(tag).map(name=>({name,size:5}))};
 verifyReleaseMetadata(newMetadata,tag,true,true);
 assert.throws(()=>verifyReleaseMetadata({...newMetadata,assets:newMetadata.assets.slice(0,-1)},tag,true,true));
 assert.throws(()=>verifyReleaseMetadata({...newMetadata,assets:newMetadata.assets.map(x=>x.name===deb?{...x,name:debArchive("v0.4.4")}:x)},tag,true,true));
 const staged=join(root,"staged");mkdirSync(staged);
 const groupNames=["verified-package-x86_64-pc-windows-msvc","verified-package-aarch64-apple-darwin","verified-package-x86_64-unknown-linux-gnu"];
 for(const [i,group] of groupNames.entries()){
  const dir=join(staged,group);mkdirSync(dir);
  for(const name of [archives[i],archives[i]+".sha256",...(i===2?[deb,deb+".sha256"]:[])])writeFileSync(join(dir,name),readFileSync(join(a,name)));
  if(i===2){mkdirSync(join(dir,"dist"));writeFileSync(join(dir,"dist","diypets.skill"),readFileSync(join(a,"dist","diypets.skill")))}
 }
 compareAssetSets(verifyLocalAssets(a,false,tag),assembleVerifiedArtifacts(staged,join(root,"assembled"),tag),tag);
 const duplicate=join(staged,groupNames[0],"dist");mkdirSync(duplicate);writeFileSync(join(duplicate,"diypets.skill"),"stale skill");
 assert.throws(()=>assembleVerifiedArtifacts(staged,join(root,"duplicate"),tag));rmSync(duplicate,{recursive:true});
 const missing=join(staged,groupNames[2],"dist","diypets.skill");unlinkSync(missing);
 assert.throws(()=>assembleVerifiedArtifacts(staged,join(root,"missing"),tag));writeFileSync(missing,"fixture skill");
 assert.throws(()=>assembleVerifiedArtifacts(staged,join(root,"assembled"),tag));
 writeFileSync(join(staged,groupNames[1],archives[0]),"cross-platform duplicate");
 assert.throws(()=>assembleVerifiedArtifacts(staged,join(root,"wrong-owner"),tag));
 console.log("Platform artifact assembly: exact set, duplicate skill, missing skill, existing output and wrong producer passed");
 writeFileSync(join(b,deb),"tampered");
 assert.throws(()=>verifyLocalAssets(b,true,tag));
}finally{rmSync(root,{recursive:true,force:true})}
console.log(fixtures.length+retries.length+" release decision fixtures and 7 on-disk scenarios passed");

const registryCases=[["v0.4.4",404,false],["v10.20.30",404,false],["v0.4.4",200,true],["v0.4.4",403,true],["v0.04.4",404,true],["0.4.4",404,true],["v0.4.4-rc1",404,true],["v0.4.4;echo",404,true]];
for(const [tag,status,fail] of registryCases){let calls=0;const execute=()=>requireUnpublishedCrate(tag,{read:async(url)=>{calls++;assert.equal(url,"https://crates.io/api/v1/crates/diypets/"+tag.slice(1));return {status}},sleep:async()=>{}});if(fail)await assert.rejects(execute);else await assert.doesNotReject(execute);assert.equal(calls,["v0.4.4","v10.20.30"].includes(tag)?1:0)}
console.log(registryCases.length+" registry URL and tag fixtures passed");
