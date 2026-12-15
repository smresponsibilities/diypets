// Fail-closed release preflight. No API writes occur here.
import { readFileSync, writeFileSync, appendFileSync } from "node:fs";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import {readWithRetry} from "./release_checks.mjs";

export function checkVersion(tag,manifest,lock,changes){
  if(!/^v(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)$/.test(tag))throw Error("Enter a stable vX.Y.Z tag");
  const pkg=manifest.match(/^\[package\]\r?\n([\s\S]*?)(?=^\[|\s*$)/m);
  // Match the package section without relying on ordering of other TOML sections.
  const section=manifest.split(/^\[package\]\s*$/m)[1]?.split(/^\[/m)[0]??"";
  const version=section.match(/^version\s*=\s*"([^"]+)"\s*$/m)?.[1];
  if(!version||tag!=="v"+version)throw Error("Tag must match Cargo.toml");
  const versions=lock.split(/^\[\[package\]\]\s*$/m).slice(1).filter(p=>/^name\s*=\s*"diypets"\s*$/m.test(p)).map(p=>p.match(/^version\s*=\s*"([^"]+)"\s*$/m)?.[1]);
  if(versions.length!==1||versions[0]!==version)throw Error("Cargo.lock package version mismatch");
  const heading="## ["+version+"]";
  const lines=changes.split(/\r?\n/);const start=lines.findIndex(x=>x===heading||x.startsWith(heading+" "));
  if(start<0)throw Error("Changelog entry missing");
  const end=lines.findIndex((x,i)=>i>start&&x.startsWith("## "));
  const notes=lines.slice(start+1,end<0?undefined:end).join("\n").trim();
  if(!notes)throw Error("Changelog entry empty");
  return notes+"\n";
}

function latestRun(runs,sha){
  return runs.filter(r=>r.head_sha===sha&&r.head_branch==="main"&&r.event==="push").sort((a,b)=>b.run_number-a.run_number||b.run_attempt-a.run_attempt||b.id-a.id)[0];
}

export async function waitForCI({readRuns,assertCurrent,sleep,clock,sha,waitMs}){
  const deadline=clock()+waitMs;
  for(;;){
    await assertCurrent();
    const run=latestRun(await readRuns(),sha);
    if(run?.status==="completed"){
      if(run.conclusion!=="success"||!Number.isInteger(run.id)||!Number.isInteger(run.run_attempt))throw Error("Exact-main CI ended without success: "+(run.conclusion??"unknown"));
      return run;
    }
    if(run&&!["queued","in_progress","requested","waiting","pending"].includes(run.status))throw Error("Unexpected CI status: "+run.status);
    const left=deadline-clock();
    if(left<=0)throw Error("Timed out waiting for exact-main CI; no release was created");
    await sleep(Math.min(left,60000));
  }
}

export function checkRun(runs,sha){
  const run=latestRun(runs,sha);if(!run||run.status!=="completed"||run.conclusion!=="success"||!Number.isInteger(run.id)||!Number.isInteger(run.run_attempt))throw Error("Latest exact-main CI run has not succeeded");
  return run;
}

export function checkJobs(jobs,run){
  const required=["Native harness preflight (no GUI)","Format & Clippy","Security Audit","Docker headless MCP smoke","Windows package audit regression (no GUI)",...["windows-latest","ubuntu-latest","macos-latest"].flatMap(os=>["Build & Test ("+os+")","Installer checks ("+os+")"])];
  for(const name of required){const m=jobs.filter(j=>j.name===name);if(m.length!==1||m[0].status!=="completed"||m[0].conclusion!=="success"||m[0].run_id!==run.id||m[0].run_attempt!==run.run_attempt)throw Error("Missing or unsuccessful exact-attempt job: "+name);}
}

export function recoveryIdentity(raw){
  if(!raw)return null;
  const m=/^([1-9]\d{0,14}):([0-9a-f]{40})$/.exec(raw);
  if(!m)throw Error("Recovery requires exact draft ID:old tag commit SHA");
  return {id:Number(m[1]),sha:m[2]};
}

export function checkRecovery(recovery,tagRef,releases,tag,sha){
  if(!recovery)return;
  const matches=releases.filter(r=>r.tag_name===tag);
  if(matches.length!==1||matches[0].id!==recovery.id||matches[0].draft!==true||matches[0].prerelease!==false)
    throw Error("Recovery requires the explicitly identified unpublished stable draft");
  if(!tagRef||tagRef.object?.type!=="commit"||![recovery.sha,sha].includes(tagRef.object.sha))
    throw Error("Recovery tag differs from the approved old commit or current main");
}

export function checkTarget(ref,sha,current,tagRef,releases,tag,existing=false,recovery=null){
  if(ref!=="refs/heads/main"||!/^[0-9a-f]{40}$/.test(sha)||current?.object?.type!=="commit"||current.object.sha!==sha)throw Error("Release requires the current main commit");
  const matches=releases.filter(r=>r.tag_name===tag);
  if(recovery){
    if(existing)throw Error("Recovery and existing-publication modes are mutually exclusive");
    checkRecovery(recovery,tagRef,releases,tag,sha);
    return false;
  }
  if(existing){
    if(matches.length!==1||matches[0].prerelease!==false||!tagRef)throw Error("Expected one existing stable release and exact tag");
  }else if(matches.length)throw Error("Release already exists (including drafts); inspect it instead of overwriting");
  if(tagRef&&(tagRef.object?.type!=="commit"||tagRef.object.sha!==sha))throw Error("Existing tag does not point to this exact commit");
  return !tagRef;
}

async function main(){
  const { GITHUB_REPOSITORY: repo, GITHUB_SHA: sha, GITHUB_REF: ref, GITHUB_EVENT_NAME: event, GITHUB_API_URL: api, GH_TOKEN: token, DRAFT_TAG: tag, GITHUB_OUTPUT: output, RUNNER_TEMP: tmp }=process.env;
  if(event!=="workflow_dispatch"||repo!=="smresponsibilities/diypets"||process.env.GITHUB_ACTOR!=="smresponsibilities"||!api||!token||!output||!tmp)throw Error("Not an authorized owner repository dispatch");
  const notes=checkVersion(tag,readFileSync("Cargo.toml","utf8"),readFileSync("Cargo.lock","utf8"),readFileSync("CHANGELOG.md","utf8"));
  async function get(path,allowMissing=false){
    const r=await readWithRetry(()=>fetch(api+"/repos/"+repo+path,{headers:{Authorization:"Bearer "+token,Accept:"application/vnd.github+json","X-GitHub-Api-Version":"2022-11-28"},signal:AbortSignal.timeout(20000)}),{sleep:ms=>new Promise(resolve=>setTimeout(resolve,ms))});
    if(allowMissing&&r.status===404)return null;
    if(!r.ok)throw Error("GitHub API "+r.status+" for "+path);
    return r.json();
  }
  async function pages(path,key){
    const result=[];for(let page=1;page<=100;page++){
      const sep=path.includes("?")?"&":"?";const r=await get(path+sep+"per_page=100&page="+page);const entries=key?r[key]:r;
      if(!Array.isArray(entries))throw Error("Unexpected paginated API response");
      result.push(...entries);if(entries.length<100)return result;
    }throw Error("Pagination limit reached");
  }
  const existing=process.env.ALLOW_EXISTING_RELEASE==="true";
  const recovery=recoveryIdentity(process.env.RECOVER_DRAFT||"");
  if(process.env.SUBMIT_WINGET==="true"&&process.env.PUBLISH_ALL!=="true")throw Error("WinGet submission requires publish_all");
  const waitMs=process.env.WAIT_FOR_CI==="true"?90*60*1000:0;
  if(existing&&waitMs)throw Error("Publication cannot wait on a new CI run");
  const assertCurrent=async()=>{const current=await get("/git/ref/heads/main");if(ref!=="refs/heads/main"||current?.object?.type!=="commit"||current.object.sha!==sha)throw Error("Main advanced or selected branch is not main; restart on current main");return current;};
  const readRuns=()=>pages("/actions/workflows/ci.yml/runs?branch=main&event=push&head_sha="+sha,"workflow_runs");
  await assertCurrent();
  const initialTag=await get("/git/ref/tags/"+encodeURIComponent(tag),true);
  checkTarget(ref,sha,await assertCurrent(),initialTag,await pages("/releases"),tag,existing,recovery);
  const run=waitMs?await waitForCI({readRuns,assertCurrent,sleep:ms=>new Promise(resolve=>setTimeout(resolve,ms)),clock:Date.now,sha,waitMs}):checkRun(await readRuns(),sha);
  const needsTag=checkTarget(ref,sha,await assertCurrent(),await get("/git/ref/tags/"+encodeURIComponent(tag),true),await pages("/releases"),tag,existing,recovery);
  const jobs=await pages("/actions/runs/"+run.id+"/attempts/"+run.run_attempt+"/jobs","jobs");
  checkJobs(jobs,run);
  const currentRun=checkRun(await readRuns(),sha);
  if(currentRun.id!==run.id||currentRun.run_attempt!==run.run_attempt)throw Error("CI attempt changed during verification");
  await assertCurrent();
  writeFileSync(join(tmp,"diypets-release-notes.md"),notes);
  appendFileSync(output,"needs_tag="+needsTag+"\nrecovery_id="+(recovery?.id??"")+"\nrecovery_sha="+(recovery?.sha??"")+"\n");
  console.log("Exact main CI verified: "+run.id+" attempt "+run.run_attempt+"; "+tag+"; commit "+sha);
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href)main().catch(e=>{console.error(e.message);process.exitCode=1});
