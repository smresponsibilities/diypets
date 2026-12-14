#!/usr/bin/env python3
"""Run independent native mascot journeys, retaining every failure; aggregate strictly."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from native_ui_contract import validate_image

PETS=("highland_cow","dog","polar_bear","goat","stegosaurus")

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def validate_pet(report,pet,commit,binary_sha,out,exit_code,os_name):
    assert exit_code==0 and report["status"]=="passed","runner journey failed"
    assert report["commit"]==commit,"stale report revision"
    assert report["built_sha256"]==report["installed_sha256"]==binary_sha,"wrong tested binary"
    assert len(report["cases"])==1 and report["cases"][0]["pet"]==pet,"wrong mascot evidence"
    case=report["cases"][0]
    assert case["status"]=="passed" and len(case["trace"])>=8,"insufficient motion evidence"
    assert case["motion"]["distinct_positions"]>=2 and case["motion"]["distinct_crops"]>=3,"stationary/frozen mascot"
    for name in (pet+"-transparent-dark.png",pet+"-resized.png"):
        validate_image(out,name)
    for name in ("full-interaction-run.mp4","desktop-recording-preview.gif","visual-timeline.json"):
        p=out/name
        assert p.is_file() and p.stat().st_size>0,"missing "+name
    timeline=json.loads((out/"visual-timeline.json").read_text())
    assert len(timeline["frames"])>=8 and not timeline["error"],"recording incomplete"
    if pet==PETS[-1]:
        transition=report.get("system_transitions",{})
        if os_name=="darwin":
            for key in ("focus_retention","mission_control","synthetic_mission_control","synthetic_spaces_switch","synthetic_show_desktop","post_transition_artwork"):
                assert transition.get(key)=="passed","missing Mac transition: "+key
            repeats=int(os.environ.get("DIYPETS_TEST_SPACE_REPEATS","1"))
            cycles=transition.get("space_cycles",[])
            assert len(cycles)==repeats,"missing Space cycle evidence"
            for i,cycle in enumerate(cycles,1):
                assert cycle["trial"]==i and cycle["status"]=="passed","bad Space trial"
                suffix="" if i==1 else f"-{i:02}"
                for state,label in (("away","macos-synthetic-space-away"),("home","macos-synthetic-space-recovered")):
                    assert cycle[state]==label+suffix+".png","wrong Space screenshot"
                    validate_image(out,cycle[state])
        elif os_name.startswith("linux"):
            assert transition.get("status")=="passed" and transition.get("hidden_without_compositor") and transition.get("visible_after_restart"),"missing compositor cycle"
    return case

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--installed",type=Path,required=True)
    ap.add_argument("--built",type=Path,required=True)
    ap.add_argument("--out",type=Path,required=True)
    ap.add_argument("--commit",required=True)
    a=ap.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    expected=digest(a.built)
    assert expected==digest(a.installed),"candidate archive identity mismatch"
    result={"commit":a.commit,"built_sha256":expected,"status":"failed","cases":[],"failures":[],"unverified":[]}
    for pet in PETS:
        folder=a.out/"mascots"/pet
        # CI uses a new workspace. Refuse to reuse an older folder or its reports.
        folder.mkdir(parents=True,exist_ok=False)
        command=[sys.executable,str(Path(__file__).with_name("native_desktop_acceptance.py")),
                 "--pet",pet,"--installed",str(a.installed),"--built",str(a.built),
                 "--out",str(folder),"--commit",a.commit]
        completed=subprocess.run(command)
        try:
            report=json.loads((folder/"test-report.json").read_text())
            case=validate_pet(report,pet,a.commit,expected,folder,completed.returncode,sys.platform)
            result["cases"].append(case)
            result["unverified"]=report.get("unverified",[])
            if pet==PETS[-1]:
                result["system_transitions"]=report.get("system_transitions",{})
        except Exception as e:
            detail={"pet":pet,"exit":completed.returncode,"error":str(e)}
            try:
                detail["reported_error"]=json.loads((folder/"test-report.json").read_text()).get("error","")
            except (OSError,ValueError):pass
            result["failures"].append(detail)
        (a.out/"test-report.json").write_text(json.dumps(result,indent=2))
    if result["failures"]:
        result["error"]="; ".join(x["pet"]+": "+x["error"]+" "+x.get("reported_error","") for x in result["failures"])
    else:
        result["status"]="passed"
    (a.out/"test-report.json").write_text(json.dumps(result,indent=2))
    print(json.dumps({"status":result["status"],"passed":len(result["cases"]),"failures":result["failures"]}))
    return int(result["status"]!="passed")

if __name__=="__main__":
    sys.exit(main())
