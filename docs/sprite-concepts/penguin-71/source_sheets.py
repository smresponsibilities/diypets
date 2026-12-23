"""Export four role sheets from the exact native Penguin review atlas."""
from argparse import ArgumentParser
from hashlib import sha1
from io import BytesIO
from itertools import groupby
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET
import base64
import json
import shutil
import subprocess

from PIL import Image, ImageDraw, ImageSequence

ROOT=Path(__file__).resolve().parent
EXPECTED="3aef745d03234ed0ccaa60dc799c89ae28fa5881"
N=128
LOW=32
K=Image.Resampling.NEAREST
BACKGROUND=("#293343","#39485b")
ROLES={
    "01-waddle":("1",(0,2,3,5),True,"Four contact anchors from the full six-pose waddle."),
    "02-doze":("13",(0,1,2,3),True,"Four complete doze poses."),
    "03-turn":("7",(0,1,2,3),False,"Four complete profile/quarter/front pivot poses."),
    "04-soft-landing":("9",(0,1,2,3),False,"Four complete floor-contact/compression poses."),
}

def source(path):
    body=path.read_bytes()
    if sha1(f"blob {len(body)}\0".encode("ascii")+body).hexdigest()!=EXPECTED:
        raise ValueError("Expected exact tested native Penguin XML blob")
    xml=ET.fromstring(body)
    img=xml.find("Image")
    if (img.findtext("TilesX"),img.findtext("TilesY"),img.findtext("GroundY"))!=("8","4","112"):
        raise ValueError("Unexpected atlas layout")
    with Image.open(BytesIO(base64.b64decode(img.findtext("Png"),validate=True))) as png:
        if png.size!=(1024,512) or png.mode!="RGBA":raise ValueError("Expected tested 128px RGBA atlas")
        frames=[png.crop((i%8*N,i//8*N,(i%8+1)*N,(i//8+1)*N)) for i in range(32)]
    return {node.get("id"):node for node in xml.findall("Animation")}, frames

def softened_turn(start):
    """New review-only quarter view: rotate head before pivoting the body."""
    im=start.resize((LOW,LOW),K)
    d=ImageDraw.Draw(im)
    ink="#1f2a3b"
    d.rectangle((2,4,16,13),fill=(0,0,0,0))
    d.polygon([(6,13),(6,9),(8,6),(11,5),(14,5),(17,6),(18,8),(19,11),
        (18,14),(16,16),(12,16),(9,15),(7,14)],fill="#3e5265",outline=ink)
    d.line([(7,9),(9,7),(11,6),(14,6),(16,7)],fill="#617b83")
    d.polygon([(8,10),(10,9),(13,9),(15,11),(14,13),(11,14),(8,12)],fill="#f3e4bb")
    d.rectangle((9,10,10,11),fill=ink)
    d.point((9,10),fill="#fff2cb")
    d.point((14,10),fill=ink)
    d.polygon([(8,12),(11,12),(12,13),(10,15),(8,14),(7,13)],fill="#d17749",outline=ink)
    d.point((9,13),fill="#f9b765")
    # Shift the bib and second toe toward their front-view positions in the
    # same transition, with the side flipper and far mantle still visible.
    d.polygon([(10,14),(13,14),(16,15),(18,17),(18,21),(17,24),
        (13,24),(10,22),(9,19),(9,16)],fill="#f3e4bb")
    d.line([(17,23),(18,20),(17,18)],fill="#b6c4b0")
    d.polygon([(17,26),(18,25),(20,25),(21,26),(21,27),(17,27)],fill="#d17749",outline=ink)
    d.point((18,26),fill="#f9b765")
    return im.resize((N,N),K)

def visually_scaled(f,n):
    out=Image.new("RGB",(n,n),BACKGROUND[0]);d=ImageDraw.Draw(out)
    for y in range(8):
        for x in range(8):
            if (x+y)%2:
                d.rectangle((x*n//8,y*n//8,(x+1)*n//8-1,(y+1)*n//8-1),fill=BACKGROUND[1])
    im=f.resize((n,n),K)
    out.paste(im,(0,0),im.getchannel("A"))
    return out

def diff(a,b):
    x,y=a.tobytes(),b.tobytes()
    return sum(x[i:i+4]!=y[i:i+4] for i in range(0,len(x),4))

def check_tile(f):
    left,top,right,bottom=f.getbbox()
    if not (0<left<right<N and 0<top<bottom<N and bottom==112):
        raise ValueError(f"Unexpected grounded registration: {(left,top,right,bottom)}")
    if set(f.getchannel("A").tobytes())!={0,255}:
        raise ValueError("Review art needs binary alpha")
    lo=f.resize((LOW,LOW),K)
    if lo.resize((N,N),K).tobytes()!=f.tobytes():
        raise ValueError("Production tile is not aligned to the original integer pixel grid")
    return lo

def generate(xml,out):
    anim,frames=source(xml)
    out.mkdir(parents=True,exist_ok=True)
    gallery=Image.new("RGB",(4*N,4*N),BACKGROUND[0])
    receipt={}
    for row,(role,(ident,positions,cycle,desc)) in enumerate(ROLES.items()):
        state=anim[ident]
        ids=[int(node.text) for node in state.findall("Sequence/Frame")]
        ms=int(state.findtext("Start/Interval"))
        if (ms<=0 or ms%10 or int(state.findtext("End/Interval"))!=ms):
            raise ValueError(f"Variable/invalid animation holds are outside this exporter: {ident}")
        art=[frames[i] for i in ids]
        if role=="03-turn":art[1]=softened_turn(art[0])
        lo=[check_tile(f) for f in art]
        marks=[ids[i] for i in positions]
        if len(set(lo[i].tobytes() for i in positions))!=4:
            raise ValueError(f"Duplicate authored sheet cell: {role}")
        for n,label in ((LOW,"1x"),(N,"4x")):
            sheet=Image.new("RGBA",(2*n,2*n))
            for place,i in enumerate(positions):
                f=lo[i].resize((n,n),K)
                sheet.paste(f,(place%2*n,place//2*n))
                if n==N:gallery.paste(visually_scaled(f,N),(place*N,row*N))
            sheet.save(out/f"{role}-{label}-2by2.png")
        order=list(range(len(ids)))
        if not cycle:order.extend(range(len(ids)-2,0,-1))
        motions=[lo[i] for i in order]
        jumps=[diff(a,b) for a,b in zip(motions,motions[1:]+motions[:1])]
        if min(jumps)==0 or jumps[-1]>max(jumps[:-1])+8:
            raise ValueError(f"Duplicate or gross wrap drift in {role}: {jumps}")
        for n in (128,256):
            pics=[visually_scaled(art[i],n) for i in order]
            p=out/f"{role}-{n}px.gif"
            pics[0].save(p,save_all=True,append_images=pics[1:],duration=ms,loop=0,disposal=2,optimize=False)
            with Image.open(p) as saved:
                if (saved.n_frames,saved.info.get("loop"))!=(len(pics),0):
                    raise ValueError(f"Lost frame or loop: {p}")
                for i,f in enumerate(ImageSequence.Iterator(saved)):
                    if f.info.get("duration")!=ms or f.convert("RGB").tobytes()!=pics[i].tobytes():
                        raise ValueError(f"Decoded playback mismatch: {p}, frame {i}")
        receipt[role]={"role":desc,"native_state":ident,"atlas_ids":ids,"sheet_ids":marks,"review_pose_override":1 if role=="03-turn" else None,
           "review_loop_ids":[ids[i] for i in order],"holds_ms":[ms for _ in order],
           "cycle_style":"authored cycle" if cycle else "review ping-pong; actual state is one-shot",
           "adjacent_and_wrap_changed_32px_pixels":jumps,"ground_y":112}
    gallery.save(out/"contact-sheet.png")
    (out/"playback-receipt.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8")
    print("Four role sheets, historical XML unmodified, eight GIFs exact at native and 2×.")
    for k,item in receipt.items():
        print(k,item["review_loop_ids"],item["holds_ms"],item["adjacent_and_wrap_changed_32px_pixels"])

def verify(xml,checked):
    with TemporaryDirectory() as t:
        fresh=Path(t)
        generate(xml,fresh)
        names={f.name for f in fresh.iterdir()}
        if {p.name for p in checked.iterdir()}!=names:raise ValueError("Missing or extra sheet contents")
        for n in sorted(names):
            if n.endswith(".json"):
                if (fresh/n).read_bytes()!=(checked/n).read_bytes():raise ValueError("Receipt mismatch")
                continue
            with Image.open(fresh/n) as a,Image.open(checked/n) as b:
                if (a.format,a.size,a.n_frames,a.info.get("loop"))!=(b.format,b.size,b.n_frames,b.info.get("loop")):
                    raise ValueError(f"Media structure mismatch {n}")
                for i in range(a.n_frames):
                    a.seek(i);b.seek(i)
                    if a.info.get("duration")!=b.info.get("duration") or a.convert("RGBA").tobytes()!=b.convert("RGBA").tobytes():
                        raise ValueError(f"Media frame/duration mismatch {n} #{i}")
    print(f"PASS clean directory regenerated and matched {len(names)} output files.")

def play(checked,strip=None):
    if not shutil.which("ffmpeg"):
        raise SystemExit("FFmpeg is required for independent timed playback")
    result=Image.new("RGB",(12*N,4*N),BACKGROUND[0])
    for y,role in enumerate(ROLES):
        p=checked/f"{role}-128px.gif"
        with Image.open(p) as gif:
            expected=[f.convert("RGB").tobytes() for f in ImageSequence.Iterator(gif)]
            hold=[f.info.get("duration") for f in ImageSequence.Iterator(gif)]
        if any(ms%20 for ms in hold):
            raise ValueError("This 50fps review requires exact 20ms hold multiples")
        # Give two complete measured loops plus one extra partially sampled pose.
        seconds=(sum(hold)*2+max(hold)//2)/1000
        run=subprocess.run(["ffmpeg","-v","error","-ignore_loop","0","-i",str(p),
          "-vf","fps=50","-t",str(seconds),"-pix_fmt","rgb24","-f","rawvideo","-"],
          check=True,capture_output=True).stdout
        z=N*N*3
        identities=[expected.index(run[i:i+z]) for i in range(0,len(run),z)]
        groups=[(i,len(list(g))) for i,g in groupby(identities)]
        plan=[expected.index(frame) for frame in expected]*3
        if [i for i,n in groups]!=plan[:len(groups)] or len(groups)<=len(expected)*2:
            raise ValueError(f"Incomplete or out-of-order decoder sequence for {role}")
        if any(n*20!=hold[k%len(hold)] for k,(_,n) in enumerate(groups[:-1])):
            raise ValueError(f"Live hold mismatch for {role}: {groups}")
        for x,(i,n) in enumerate(groups[:12]):
            result.paste(Image.frombytes("RGB",(N,N),expected[i]),(x*N,y*N))
        print(f"PASS FFmpeg {role}: {len(identities)} 50fps samples, timing and two loop seams")
    if strip:result.save(strip)

if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--xml",type=Path,default=ROOT/"review-pack"/"deskpet.xml")
    parser.add_argument("--verify",action="store_true")
    parser.add_argument("--play",action="store_true")
    parser.add_argument("--play-strip",type=Path)
    a=parser.parse_args()
    if a.verify:verify(a.xml,a.out)
    else:generate(a.xml,a.out)
    if a.play:play(a.out,a.play_strip)

