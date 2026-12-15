// Read-only release verification. Exact names and SHA-256; no publication here.
import {readdirSync, readFileSync, lstatSync, mkdirSync, writeFileSync} from "node:fs";
import {join} from "node:path";
import {createHash} from "node:crypto";
import {pathToFileURL} from "node:url";

export const archives=["diypets-x86_64-pc-windows-msvc.zip","diypets-aarch64-apple-darwin.tar.gz","diypets-x86_64-unknown-linux-gnu.tar.gz"];
export const names=["diypets-aarch64-apple-darwin.tar.gz","diypets-aarch64-apple-darwin.tar.gz.sha256","diypets-x86_64-pc-windows-msvc.zip","diypets-x86_64-pc-windows-msvc.zip.sha256","diypets-x86_64-unknown-linux-gnu.tar.gz","diypets-x86_64-unknown-linux-gnu.tar.gz.sha256","diypets.skill"];
export function debArchive(tag){
 if(!/^v(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)$/.test(tag))throw Error("Expected exact stable tag for DEB");
 return "diypets_"+tag.slice(1)+"-1_amd64.deb";
}
export function releaseNames(tag=null){
 if(tag===null)return names;
 const deb=debArchive(tag);return [...names,deb,deb+".sha256"];
}
export function checkAssetNames(actual,expected){
 if(actual.length!==expected.length||new Set(actual).size!==actual.length||[...actual].sort().some((n,i)=>n!==[...expected].sort()[i]))throw Error("Unexpected, missing or duplicate release assets");
}
export function parseChecksum(text,name){
 const m=/^([0-9a-fA-F]{64}) [ *]([^\r\n]+)\r?\n?$/.exec(text);
 if(!m||m[2]!==name)throw Error("Checksum must name its exact expected archive: "+name);
 return m[1].toLowerCase();
}
export function checkDigest(expected,actual,name){
 if(!/^[0-9a-f]{64}$/.test(expected)||expected!==actual)throw Error("Digest mismatch: "+name);
}
export function verifyReleaseMetadata(release,tag,draftRequired,withDeb=false){
 if(release.tagName!==tag||release.isPrerelease!==false||typeof release.isDraft!=="boolean"||(draftRequired&&!release.isDraft)||!Array.isArray(release.assets))throw Error("Unexpected release metadata");
 checkAssetNames(release.assets.map(a=>a.name),releaseNames(withDeb?tag:null));
 if(release.assets.some(a=>!Number.isSafeInteger(a.size)||a.size<=0))throw Error("Empty or invalid release asset");
}
export async function readWithRetry(read,{sleep,attempts=4}){
 for(let attempt=0;attempt<attempts;attempt++){
  let response;
  try{response=await read()}catch(e){if(attempt===attempts-1)throw e;await sleep(1000*2**attempt);continue}
  if(![429,500,502,503,504].includes(response.status)||attempt===attempts-1)return response;
  await sleep(1000*2**attempt);
 }
 throw Error("Read retry exhausted");
}
export function verifyCrateAbsence(status){if(status!==404)throw Error("Crate version already exists or registry could not be verified (HTTP "+status+")")}

function regularFile(path){
 const s=lstatSync(path);
 if(!s.isFile()||s.size<=0)throw Error("Missing, empty or nonregular asset: "+path);
 return readFileSync(path);
}
export function verifyLocalAssets(root,flat=false,tag=null){
 const required=releaseNames(tag);
 const expected=flat?required:required.filter(n=>n!=="diypets.skill").concat("dist");
 checkAssetNames(readdirSync(root),expected);
 if(!flat){
  if(!lstatSync(join(root,"dist")).isDirectory())throw Error("Missing asset directory");
  checkAssetNames(readdirSync(join(root,"dist")),["diypets.skill"]);
 }
 const digests={};
 for(const name of required){
  const path=join(root,!flat&&name==="diypets.skill"?"dist/"+name:name);
  digests[name]=createHash("sha256").update(regularFile(path)).digest("hex");
 }
 for(const name of tag===null?archives:[...archives,debArchive(tag)]){
  const expected=parseChecksum(regularFile(join(root,name+".sha256")).toString("utf8"),name);
  checkDigest(expected,digests[name],name);
 }
 return digests;
}
export function assembleVerifiedArtifacts(root,out,tag){
 const deb=debArchive(tag);
 const groups={
  "verified-package-x86_64-pc-windows-msvc":[archives[0],archives[0]+".sha256"],
  "verified-package-aarch64-apple-darwin":[archives[1],archives[1]+".sha256"],
  "verified-package-x86_64-unknown-linux-gnu":[archives[2],archives[2]+".sha256",deb,deb+".sha256","dist"]
 };
 checkAssetNames(readdirSync(root),Object.keys(groups));
 const files=[];
 for(const [group,expected] of Object.entries(groups)){
  const dir=join(root,group);
  if(!lstatSync(dir).isDirectory())throw Error("Nonregular artifact directory: "+group);
  checkAssetNames(readdirSync(dir),expected);
  for(const name of expected){
   if(name==="dist"){
    if(!lstatSync(join(dir,"dist")).isDirectory())throw Error("Nonregular skill directory");
    checkAssetNames(readdirSync(join(dir,"dist")),["diypets.skill"]);
    files.push(["dist/diypets.skill",regularFile(join(dir,"dist","diypets.skill"))]);
   }else files.push([name,regularFile(join(dir,name))]);
  }
 }
 checkAssetNames(files.map(([name])=>name==="dist/diypets.skill"?"diypets.skill":name),releaseNames(tag));
 mkdirSync(out);mkdirSync(join(out,"dist"));
 for(const [name,body] of files)writeFileSync(join(out,name),body,{flag:"wx"});
 return verifyLocalAssets(out,false,tag);
}
export function compareAssetSets(local,remote,tag=null){
 const required=releaseNames(tag);
 checkAssetNames(Object.keys(local),required);checkAssetNames(Object.keys(remote),required);
 for(const name of required)checkDigest(local[name],remote[name],name);
}
export async function requireUnpublishedCrate(tag,{read=(url,options)=>fetch(url,{...options,signal:AbortSignal.timeout(20000)}),sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms))}={}){
 if(!/^v(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)$/.test(tag))throw Error("Invalid stable tag");
 const url="https://crates.io/api/v1/crates/diypets/"+tag.slice(1);
 const r=await readWithRetry(()=>read(url,{headers:{"User-Agent":"DIYPets release CI (https://github.com/smresponsibilities/diypets)"}}),{sleep});
 verifyCrateAbsence(r.status);
}
async function main(){
 const [mode,a,b,c]=process.argv.slice(2);
 if(mode==="assemble")assembleVerifiedArtifacts(a,b,c);
 else if(mode==="local"){debArchive(b);verifyLocalAssets(a,false,b)}
 else if(mode==="compare"){debArchive(c);compareAssetSets(verifyLocalAssets(a,false,c),verifyLocalAssets(b,true,c),c)}
 else if(mode==="metadata")verifyReleaseMetadata(JSON.parse(readFileSync(a,"utf8")),b,c==="draft",true);
 else if(mode==="crate-absent")await requireUnpublishedCrate(a);
 else throw Error("Unknown release verification mode");
 console.log("Release check passed: "+mode);
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href)main().catch(e=>{console.error(e.message);process.exitCode=1});
