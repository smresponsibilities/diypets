import assert from "node:assert/strict";
import { checkVersion, checkRun, checkJobs, checkTarget } from "./prepare_release.mjs";
const sampleSha="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",tag="v0.4.4",sampleRun={"id":22,"run_number":3,"run_attempt":1,"head_sha":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","head_branch":"main","event":"push","status":"completed","conclusion":"success"},jobs=[{"name":"Native harness preflight (no GUI)","status":"completed","conclusion":"success","run_id":22,"run_attempt":1},{"name":"Format & Clippy","status":"completed","conclusion":"success","run_id":22,"run_attempt":1},{"name":"Security Audit","status":"completed","conclusion":"success","run_id":22,"run_attempt":1},{"name":"Docker headless MCP smoke","status":"completed","conclusion":"success","run_id":22,"run_attempt":1},{"name":"Build & Test (windows-latest)","status":"completed","conclusion":"success","run_id":22,"run_attempt":1},{"name":"Installer checks (windows-latest)","status":"completed","conclusion":"success","run_id":22,"run_attempt":1},{"name":"Build & Test (ubuntu-latest)","status":"completed","conclusion":"success","run_id":22,"run_attempt":1},{"name":"Installer checks (ubuntu-latest)","status":"completed","conclusion":"success","run_id":22,"run_attempt":1},{"name":"Build & Test (macos-latest)","status":"completed","conclusion":"success","run_id":22,"run_attempt":1},{"name":"Installer checks (macos-latest)","status":"completed","conclusion":"success","run_id":22,"run_attempt":1}],sampleManifest="[package]\nname = \"diypets\"\nversion = \"0.4.4\"\n[dependencies]\n",sampleLock="[[package]]\nname = \"diypets\"\nversion = \"0.4.4\"\n[[package]]\nname = \"abc\"\nversion = \"1.0.0\"\n",sampleChanges="# Changelog\n\n## [0.4.4] - 2026-12-10\n\nFix\n\n## [0.4.3]\nOld\n",target={"object":{"type":"commit","sha":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"}};
const fixtures=[
["matching version",false,()=>checkVersion(tag,sampleManifest,sampleLock,sampleChanges)==="Fix\n"],
["malicious tag",true,()=>checkVersion("v0.4.4;touch x",sampleManifest,sampleLock,sampleChanges)],
["version mismatch",true,()=>checkVersion("v0.4.3",sampleManifest,sampleLock,sampleChanges)],
["lock mismatch",true,()=>checkVersion(tag,sampleManifest,sampleLock.replace("0.4.4","0.4.3"),sampleChanges)],
["missing changelog",true,()=>checkVersion(tag,sampleManifest,sampleLock,"# Changelog")],
["exact CI success",false,()=>checkRun([sampleRun],sampleSha).id===22],
["old revision",true,()=>checkRun([{...sampleRun,head_sha:"b".repeat(40)}],sampleSha)],
["newer failed CI",true,()=>checkRun([sampleRun,{...sampleRun,id:23,run_number:4,conclusion:"failure"}],sampleSha)],
["queued CI",true,()=>checkRun([{...sampleRun,status:"queued",conclusion:null}],sampleSha)],
["PR CI not accepted",true,()=>checkRun([{...sampleRun,event:"pull_request"}],sampleSha)],
["all ten jobs",false,()=>{checkJobs(jobs,sampleRun);return true}],
["missing macOS",true,()=>checkJobs(jobs.filter(j=>j.name!=="Build & Test (macos-latest)"),sampleRun)],
["cancelled macOS",true,()=>checkJobs(jobs.map(j=>j.name==="Build & Test (macos-latest)"?{...j,conclusion:"cancelled"}:j),sampleRun)],
["wrong run attempt",true,()=>checkJobs(jobs.map(j=>({...j,run_attempt:2})),sampleRun)],
["duplicate job",true,()=>checkJobs([...jobs,jobs[0]],sampleRun)],
["new tag",false,()=>checkTarget("refs/heads/main",sampleSha,target,null,[],tag)===true],
["existing same commit tag",false,()=>checkTarget("refs/heads/main",sampleSha,target,target,[],tag)===false],
["wrong branch",true,()=>checkTarget("refs/heads/test",sampleSha,target,null,[],tag)],
["main advanced",true,()=>checkTarget("refs/heads/main",sampleSha,{object:{type:"commit",sha:"b".repeat(40)}},null,[],tag)],
["tag points elsewhere",true,()=>checkTarget("refs/heads/main",sampleSha,target,{object:{type:"commit",sha:"b".repeat(40)}},[],tag)],
["published collision",true,()=>checkTarget("refs/heads/main",sampleSha,target,null,[{tag_name:tag,draft:false}],tag)],
["draft collision",true,()=>checkTarget("refs/heads/main",sampleSha,target,null,[{tag_name:tag,draft:true}],tag)]
];
for(const [name,fail,fn] of fixtures){if(fail)assert.throws(fn,undefined,name);else assert.equal(fn(),true,name);}
console.log(fixtures.length+" release preflight fixtures passed");
