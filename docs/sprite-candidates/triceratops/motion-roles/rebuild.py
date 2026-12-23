"""Publish exact ordered Triceratops #22 source-role sheets for visual review.

Depends on the same pinned original files and five conservative repairs as #104.
This is review evidence, not a runnable configuration or a new shipped mascot.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

from PIL import Image, ImageChops, ImageSequence, ImageStat

HERE = Path(__file__).resolve().parent

# Two continuous walks share the same ordered cells; 7/19 are aliases, not newly
# authored motions. The third sheet's rows are separate runtime dispositions.
GROUPS = {
    "01-gait-source": [[1], [8]],
    "02-idle-and-turn-source": [[2], [7]],
    "03-fall-and-rest-source": [[10], [6], [9], [13]],
    "04-frill-source": [[3]],
}
MOVIES = {
    "walk": [1],
    "idle": [2],
    "hard-fall-and-recover": [10,6],
    "sleep": [13],
    "frill-action": [3],
}


def cleaner(path):
    sys.path.insert(0,str(path.parent))
    import validate_triceratops_candidate
    if Path(validate_triceratops_candidate.__file__).resolve()!=path.resolve():
        raise ValueError("wrong candidate cleaner")
    return validate_triceratops_candidate


def gather(module, original):
    tree, atlas, _ = module.read_original(original)
    sheet, _ = module.atlas_with_cleanup(atlas)
    inspected = module.inspect(tree, sheet)
    out={}
    for a in tree.findall("Animation"):
        aid=int(a.attrib["id"])
        start=int(a.findtext("Start/Interval"))
        end=int(a.findtext("End/Interval"))
        if start!=end or start < 50:
            raise ValueError(f"unexpected variable/too-short example delay: state {aid}")
        seq=a.find("Sequence")
        frames=inspected[str(aid)]["frames"]
        out[aid]={"id":aid,"name":a.findtext("Name"),"cells":frames,"interval_ms":start,
                  "repeat":int(seq.attrib["repeat"]),"repeatfrom":int(seq.attrib["repeatfrom"]),
                  "sequence_next":a.findtext("Sequence/Next")}
    if out[10]["sequence_next"]!="6":
        raise ValueError("hard-fall no longer moves into recovery")
    if out[7]["cells"]!=out[1]["cells"][:3] or out[19]["cells"]!=out[1]["cells"][:4]:
        raise ValueError("turn or climb alias changed; re-audit role narrative")
    return sheet,out


def source_sheet(rows,states,tile):
    columns=max(sum(len(states[a]["cells"]) for a in row) for row in rows)
    labels=[]
    out=Image.new("RGBA",(128*columns,128*len(rows)))
    for y,row in enumerate(rows):
        col=0
        for a in row:
            cells=states[a]["cells"]
            for cell in cells:
                out.paste(tile(cell),(col*128,y*128))
                labels.append({"row":y,"col":col,"state":a,"atlas_cell":cell})
                col+=1
    return out,labels


def centisecond_schedule(delays):
    nominal=0
    previous=0
    result=[]
    for d in delays:
        nominal+=d
        rounded=((nominal+5)//10)*10
        result.append(rounded-previous)
        previous=rounded
    return result


def composite(tile):
    rgb=Image.new("RGBA",(128,128),"#e8dfce")
    rgb.alpha_composite(tile)
    return rgb.convert("RGB")


def prepare_movie(roles, states, tile):
    raw=[]
    source_delays=[]
    indices=[]
    for a in roles:
        state=states[a]
        for c in state["cells"]:
            indices.append(c)
            raw.append(composite(tile(c)))
            source_delays.append(state["interval_ms"])
    delays=centisecond_schedule(source_delays)
    shots=[]
    encoded=[]
    expected=[]
    max_channel=0
    max_mean=0.0
    for im, delay in zip(raw,delays):
        q=im.quantize(colors=256,method=Image.Quantize.FASTOCTREE,dither=Image.Dither.NONE)
        rgb=q.convert("RGB")
        diff=ImageChops.difference(im,rgb)
        max_channel=max(max_channel,*(idx[1] for idx in diff.getextrema()))
        max_mean=max(max_mean,*ImageStat.Stat(diff).mean)
        if shots and rgb.tobytes()==expected[-1]:
            encoded[-1]+=delay
        else:
            shots.append(q)
            encoded.append(delay)
            expected.append(rgb.tobytes())
    if max_channel>18 or max_mean>2:
        raise ValueError("unexpected color loss in GIF preview")
    return shots,encoded,expected,{"xml_ids":roles,"atlas_cells":indices,"xml_delays_ms":source_delays,
            "centisecond_schedule_ms":delays,"encoded_frame_durations_ms":encoded,
            "max_rgb_quantization_delta":max_channel,"max_mean_channel_quantization_delta":round(max_mean,3),"duration_ms":sum(encoded)}


def read_gif(path):
    with Image.open(path) as im:
        if im.size!=(128,128) or im.info.get("loop")!=0:
            raise ValueError("invalid review GIF dimensions or loop")
        return [(f.convert("RGB").tobytes(),f.info["duration"]) for f in ImageSequence.Iterator(im)]


def export(module, original, out):
    sheet,states=gather(module,original)
    tile=lambda n: sheet.crop(module.bbox(n))
    out.mkdir(parents=True,exist_ok=True)
    indexes={}
    videos={}
    for name,roles in GROUPS.items():
        im,idx=source_sheet(roles,states,tile)
        im.save(out/(name+".png"))
        indexes[name]={"size":im.size,"slots":idx}
    for name,roles in MOVIES.items():
        shots,delays,rgb,log=prepare_movie(roles,states,tile)
        dest=out/(name+".gif")
        shots[0].save(dest,save_all=True,append_images=shots[1:],duration=delays,loop=0,disposal=2,optimize=False)
        if read_gif(dest)!=list(zip(rgb,delays)):
            raise ValueError(f"exact decoded GIF playback changed: {name}")
        videos[name]=log
    receipt={"source_commit":module.SOURCE,"source_sha256":module.EXPECTED,"ground_y":119,"sheets":indexes,
             "movie_evidence":videos,"turn_walk_alias":states[7]["cells"],"climb_walk_alias":states[19]["cells"],
             "hard_fall_recovery_rgba_alias_pairs":[[a,b] for a,b in zip(states[10]["cells"],states[6]["cells"])
                 if tile(a).tobytes()==tile(b).tobytes()],
             "movie_scope":"One XML sequence per review clip, repeated for inspection. No runtime conformance.",
             "shipping_roster_modified":False}
    (out/"motion-roles.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8")
    return receipt


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source-dir",type=Path,required=True)
    p.add_argument("--cleaner",type=Path,help="candidate cleaner path if outside a repository checkout")
    p.add_argument("--out",type=Path,default=HERE)
    a=p.parse_args()
    module_path=a.cleaner or HERE.parents[3]/"scripts"/"validate_triceratops_candidate.py"
    export(cleaner(module_path),a.source_dir,a.out)
