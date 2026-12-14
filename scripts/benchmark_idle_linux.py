#!/usr/bin/env python3
"""Linux X11 idle process benchmark, paired baseline/candidate runs.
Reports observations only: shared CI runners are not controlled hardware.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import statistics
import shutil
import socket
import subprocess
import tempfile
import time
from native_x11_window import X11Windows

def counters(pid):
    # comm may contain spaces or parentheses; remaining fields start at state.
    fields=Path(f"/proc/{pid}/stat").read_text().rsplit(")",1)[1].split()
    ticks=int(fields[11])+int(fields[12])
    status=Path(f"/proc/{pid}/status").read_text().splitlines()
    rss=next(int(line.split()[1])*1024 for line in status if line.startswith("VmRSS:"))
    return ticks/os.sysconf("SC_CLK_TCK"),rss

def mapped(pid, windows):
    try:
        windows.bounds(pid,"diypets - highland_cow")
        return True
    except AssertionError:
        return False

def require_agent_port_free():
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as sock:
        sock.settimeout(.5)
        assert sock.connect_ex(("127.0.0.1",3721))!=0,"existing runner or listener would invalidate process identity"

def run_one(exe, checkout, label, out):
    with tempfile.TemporaryDirectory(prefix="diypets-idle-") as temp:
        home=Path(temp)
        data=home/"data"
        updates=data/"diypets"/"updates"
        updates.mkdir(parents=True)
        stamp=int(time.time())
        # Keep network discovery out of this steady-state comparison; measure
        # the enabled checker with a fresh cache, not an active HTTP request.
        (updates/"cache.json").write_text(json.dumps({"checked":stamp,"attempted":stamp,
            "next_check":stamp+86400,"latest":"0.4.4","failures":0}))
        (updates/"preferences.json").write_text('{"enabled":true}')
        # Isolate application logs as well as update state. Preserve the
        # explicitly supplied XAUTHORITY from the composited CI session.
        env=dict(os.environ,HOME=str(home),XDG_DATA_HOME=str(data),XDG_CONFIG_HOME=str(home/"config"),
            XDG_CACHE_HOME=str(home/"cache"))
        settings=checkout/"settings.toml"
        backup=settings.read_bytes() if settings.exists() else None
        settings.write_text('pet_pack = "highland_cow"\nextra_pets = []\npet_size = 128\nwalk_speed = 14\nclick_through = false\nalways_on_top = true\nclimb_windows = false\nauto_hide_fullscreen = false\ntyping_reflex = false\ncpu_sprint = false\nstart_on_login = false\n')
        proc=None
        windows=X11Windows()
        try:
            require_agent_port_free()
            with (out/(label+".log")).open("wb") as log:
                start=time.monotonic()
                proc=subprocess.Popen([str(exe)],cwd=checkout,env=env,stdout=log,stderr=subprocess.STDOUT)
                while time.monotonic()-start<25:
                    assert proc.poll() is None,f"{label}: runner exited before mapping, status={proc.returncode}"
                    if mapped(proc.pid,windows):break
                    time.sleep(.1)
                else:raise AssertionError("native window did not map")
                map_seconds=time.monotonic()-start
                time.sleep(7)
                assert proc.poll() is None and mapped(proc.pid,windows),"runner not ready after warmup"
                initial_cpu,_=counters(proc.pid)
                start=time.monotonic()
                samples=[]
                for index in range(16):
                    deadline=start+index
                    time.sleep(max(0,deadline-time.monotonic()))
                    assert proc.poll() is None,"runner exited while sampling"
                    cpu,rss=counters(proc.pid)
                    samples.append({"elapsed_s":time.monotonic()-start,"cpu_s":cpu-initial_cpu,"rss_bytes":rss})
                assert mapped(proc.pid,windows),"runner disappeared during sampling"
                elapsed=samples[-1]["elapsed_s"]-samples[0]["elapsed_s"]
                assert elapsed>=14.9 and len(samples)==16
                usage=100*(samples[-1]["cpu_s"]-samples[0]["cpu_s"])/elapsed
                return {"label":label,"pid":proc.pid,"mapped_seconds":map_seconds,
                    "cpu_percent_one_core":usage,"rss_median_bytes":statistics.median(x["rss_bytes"] for x in samples),
                    "rss_peak_sampled_bytes":max(x["rss_bytes"] for x in samples),"samples":samples}
        finally:
            if proc is not None and proc.poll() is None:
                proc.terminate()
                try:proc.wait(timeout=5)
                except subprocess.TimeoutExpired:proc.kill();proc.wait(timeout=5)
            windows.close()
            logs=home/".local"/"share"/"diypets"/"logs"
            if logs.is_dir():
                shutil.copytree(logs,out/(label+"-app-logs"),dirs_exist_ok=True)
            if backup is None:settings.unlink(missing_ok=True)
            else:settings.write_bytes(backup)

def main():
    p=argparse.ArgumentParser()
    for arg in ("baseline","candidate","baseline-exe","candidate-exe","out"):
        p.add_argument("--"+arg,type=Path,required=True)
    args=p.parse_args()
    out=args.out.resolve()
    out.mkdir(parents=True,exist_ok=True)
    inputs={key:(getattr(args,key).resolve(),getattr(args,key+"_exe").resolve()) for key in ("baseline","candidate")}
    identities={}
    for key,(checkout,exe) in inputs.items():
        with exe.open("rb") as f:digest=hashlib.file_digest(f,"sha256").hexdigest()
        identities[key]={"revision":subprocess.check_output(["git","-C",str(checkout),"rev-parse","HEAD"],text=True).strip(),"sha256":digest}
    assert identities["baseline"]["revision"]!=identities["candidate"]["revision"]
    assert identities["baseline"]["sha256"]!=identities["candidate"]["sha256"]
    report={"identities":identities,"scenario":"one visible highland cow, fresh update cache, 7s warmup, 15s sampled idle","platform":"Linux X11 composited virtual desktop","runs":[]}
    report["status"]="incomplete"
    (out/"idle-comparison.json").write_text(json.dumps(report,indent=2))
    for index,key in enumerate(("baseline","candidate","candidate","baseline","baseline","candidate"),1):
        checkout,exe=inputs[key]
        result=run_one(exe,checkout,f"{index}-{key}",out)
        report["runs"].append(result|{"revision_role":key})
        (out/"idle-comparison.json").write_text(json.dumps(report,indent=2))
    metrics=("mapped_seconds","cpu_percent_one_core","rss_median_bytes","rss_peak_sampled_bytes")
    report["median"]={key:{metric:statistics.median(r[metric] for r in report["runs"] if r["revision_role"]==key) for metric in metrics} for key in inputs}
    report["status"]="passed"
    (out/"idle-comparison.json").write_text(json.dumps(report,indent=2))
    print(json.dumps(report["median"],indent=2))

if __name__=="__main__":main()
