"""Compile the original #47 Raccoon art into a review-only native pack."""
from argparse import ArgumentParser
from pathlib import Path
from xml.etree import ElementTree as ET
import base64
import io
from PIL import Image, ImageDraw, ImageSequence
from render import frame, PALETTE as P

K=Image.Resampling.NEAREST
GROUND=112

def tile(f,s):
    dst=Image.new("RGB",(32*s,32*s),"#293343");d=ImageDraw.Draw(dst)
    for y in range(8):
        for x in range(8):
            if (x+y)%2:d.rectangle((4*x*s,4*y*s,4*(x+1)*s-1,4*(y+1)*s-1),fill="#39485b")
    pix=f.resize(dst.size,K);dst.paste(pix,(0,0),pix);return dst

def gait(k,quick=False):
    im=frame(False); d=ImageDraw.Draw(im)
    # Replace only the lower-leg workspace; ears, stripes and snout remain
    # locked to the previous reviewed master. Four point contacts alternate.
    d.rectangle((4,24,24,28),fill=(0,0,0,0))
    stride=[(-2,1,2,-1),(-1,2,1,-2),(0,3,0,-3),(2,1,-2,-1),
            (2,-1,-2,1),(1,-2,-1,2),(0,-3,0,3),(-2,-1,2,1)]
    s=stride[k if not quick else (0,1,3,4,5,7)[k]]
    lifted=([0,1,2,2,1,0,0,0],[1,0,0,0,1,2,2,0])
    for n,x in enumerate((10,20,12,22)):
        other=(n+1)%2
        low=27-(lifted[other][k%8] if n<2 else lifted[1-other][k%8])
        if n==0 and k%2==0 or n==3 and k%2==1:low=27
        xx=x+s[n]+((1 if s[n]>0 else -1) if quick and s[n] else 0)
        d.polygon([(x,22),(x+2,23),(xx+2,low-1),(xx+1,low),
                   (xx-2,low),(xx-2,low-1)],fill=P["dusk"] if n<2 else P["back"],outline=P["ink"])
        if n>=2:d.point((xx,low-1),P["silver"])
    return im

def snack(k):
    if k==0:return frame(False)
    im=frame(True);d=ImageDraw.Draw(im)
    # The original offering is retained byte-for-byte at phase 1. Later
    # phases alter paw + snack only; clutch, nibble, lower.
    if k in (2,3):
        d.rectangle((4,21,6,23),fill=(0,0,0,0))
        y=20 if k==2 else 23
        d.line([(8,22),(7,y+1),(6,y+1)],fill=P["back"],width=2)
        d.rectangle((4,y,6,y+2),fill=P["food"])
        d.point((4,y),P["gold"]);d.point((5,y+1),P["cream"])
    return im

def posture(kind,k):
    im=Image.new("RGBA",(32,32));d=ImageDraw.Draw(im)
    idle=kind=="idle";sit=kind=="sit";nap=kind=="nap";air=kind=="fall"
    def p(q,c):d.polygon(q,fill=P[c],outline=P["ink"])
    h=(0,1,1,0)[k] if idle else (1,2,2,1)[k] if sit else (3,4,4,3)[k] if nap else (0,2,1)[k] if air else (4,3,1,0)[k]
    floor=(22,24,25)[k] if air else 27
    y=10+h
    # Ring tail and paws move independently of the eyes. Sleep tail wraps front.
    p([(20,floor-6),(23,floor-9),(25,floor-13+h),(28,floor-14+h),
       (30,floor-12+h),(28,floor-8),(24,floor-5),(22,floor-4)],"silver")
    d.line([(27,floor-13+h),(29,floor-12+h)],fill=P["mask"],width=2)
    d.line([(25,floor-9),(27,floor-8)],fill=P["mask"],width=2)
    d.line([(23,floor-7),(25,floor-6)],fill=P["mask"],width=2)
    p([(12,floor-6),(17,floor-10),(22,floor-10),(24,floor-7),(23,floor-3),
       (19,floor-2),(14,floor-3),(10,floor-5)],"body")
    d.line([(16,floor-8),(19,floor-9),(22,floor-8)],fill=P["back"])
    for x,j in ((10,0),(20,1)):
        foot=floor-int(air and (k+j)%2==1)
        p([(x,foot-4),(x+2,foot-3),(x+1,foot-1),(x+2,foot),(x-2,foot),(x-3,foot-1)],"dusk")
        d.point((x,foot-1),P["silver"])
    p([(5,y+7),(5,y+4),(6,y),(8,y-1),(10,y+2),(13,y+2),(15,y),(16,y+2),
       (16,y+5),(15,y+8),(12,y+11),(9,y+12),(5,y+10),(3,y+9),(2,y+8)],"back")
    d.line([(7,y+4),(10,y+3),(13,y+4)],fill=P["cream"],width=2)
    p([(5,y+7),(8,y+5),(13,y+5),(15,y+6),(13,y+8),(9,y+8),(6,y+9)],"mask")
    d.polygon([(4,y+8),(6,y+8),(8,y+9),(10,y+10),(8,y+11),(5,y+10)],fill=P["cream"])
    d.rectangle((3,y+7,4,y+8),fill=P["mask"])
    if nap or (idle and k in (1,2)):
        d.line([(8,y+6),(9,y+7),(10,y+6+(k%2))],fill=P["gold"])
    else:
        d.point((9,y+6),P["light"])
    # Keep all three breathing/rest poses distinctly authored at 1×.
    d.point((7+(k%2),y+9),P["silver"])
    if nap:
        p([(20,floor-5),(24,floor-5),(26,floor-3),(24,floor-1),
           (18,floor),(16,floor-1),(18,floor-2),(21,floor-2)],"silver")
        d.point((22,floor-3-(k%2)),P["mask"])
    if sit or idle:
        d.point((24,floor-7+k%2),P["silver"])
    return im

def turn(k):
    if not k:return frame(False)
    im=Image.new("RGBA",(32,32));d=ImageDraw.Draw(im);s=k-2
    def p(q,c):d.polygon(q,fill=P[c],outline=P["ink"])
    p([(19,19),(21,16),(24,13),(27,13),(28,16),(26,19),(23,21)],"silver")
    d.line([(24,14),(27,15)],fill=P["mask"],width=2)
    d.line([(23,17),(25,18)],fill=P["mask"],width=2)
    p([(9,19),(13,16),(19,16),(23,19),(23,24),(20,26),(13,26),(9,24)],"body")
    for x in (11,19):
        p([(x,24),(x+2,24),(x+3,26),(x+2,27),(x-2,27),(x-3,26)],"dusk")
        d.point((x,26),P["silver"])
    p([(7+s,14),(7+s,10),(8+s,8),(10+s,8),(13+s,11),(18+s,11),(21+s,8),
       (23+s,8),(24+s,11),(24+s,15),(22+s,19),(19+s,22),(14+s,22),(9+s,19)],"back")
    d.line([(9+s,12),(10+s,10),(12+s,12)],fill=P["silver"])
    d.line([(19+s,12),(21+s,10),(22+s,12)],fill=P["silver"])
    d.line([(10+s,15),(14+s,13),(18+s,13),(22+s,15)],fill=P["cream"],width=2)
    for x in (10+s,17+s):
        p([(x,15),(x+3,14),(x+4,16),(x+2,18),(x,17)],"mask");d.point((x+2,15),P["light"])
    nose=15+2*s
    d.polygon([(nose-3,18),(nose+2,18),(nose+3,19),(nose+1,21),(nose-1,21),(nose-3,20)],fill=P["cream"])
    d.point((nose,18),P["ink"])
    return im

def climb(k):
    # Left edge is the wall. Fore/hind grips alternate on a fixed wrist x=4.
    im=Image.new("RGBA",(32,32));d=ImageDraw.Draw(im)
    def p(q,c):d.polygon(q,fill=P[c],outline=P["ink"])
    p([(13,22),(16,23),(21,22),(26,21),(29,22),(30,24),(29,26),
       (26,27),(21,26),(16,27),(12,25)],"silver")
    for x,y in ((16,25),(21,24),(26,24)):d.line([(x,y-1),(x+1,y+1)],fill=P["mask"],width=2)
    p([(7,14),(11,13),(14,15),(17,20),(16,23),(13,25),(9,24),(7,20)],"body")
    d.line([(11,15),(14,17),(15,20)],fill=P["back"])
    for x,y,t in ((9,13,8+(k%2)*3),(11,20,17+(k//2)*3)):
        p([(x,y),(x+1,y+1),(6,t+3),(4,t+2),(4,t),(6,t),(7,t+2)],"dusk")
        d.point((5,t+1),P["silver"])
    p([(4,10),(5,8),(6,5),(8,4),(10,5),(10,7),(12,8),(14,9),
       (14,12),(12,15),(9,16),(6,14),(4,12)],"back")
    d.line([(6,9),(9,8),(11,9)],fill=P["cream"],width=2)
    p([(6,11),(8,10),(11,10),(12,11),(11,13),(7,13)],"mask")
    d.point((8,11),P["light"]);d.line([(5,11),(5,12),(6,12)],fill=P["cream"])
    return im

CLIPS={
    "walk":[gait(k) for k in range(8)],
    "fast-walk":[gait(k,True) for k in range(6)],
    "snack":[snack(k) for k in range(4)],
    "nap":[posture("nap",k) for k in range(4)],
    "sit":[posture("sit",k) for k in range(4)],
    "turn":[turn(k) for k in range(4)],
    "fall":[posture("fall",k) for k in range(3)],
    "land":[posture("land",k) for k in range(4)],
    "climb":[climb(k) for k in range(3)],
    "idle":[posture("idle",k) for k in range(4)],
}
STATES={
    "1":("walk",140,-2,0,"1","7","5"),
    "8":("fast-walk",100,-3,0,"1","7","5"),
    "20":("snack",180,0,0,"1",None,"5"),
    "13":("nap",320,0,0,"1",None,"5"),
    "12":("sit",280,0,0,"1",None,"5"),
    "2":("idle",280,0,0,"1",None,"5"),
    "7":("turn",140,0,0,"1",None,"5"),
    "4":("fall",150,0,0,"4",None,None),
    "5":("fall",100,0,5,"5","9",None),
    "9":("land",100,0,0,"1",None,None),
    "10":("land",160,0,0,"1",None,None),
    "19":("climb",160,0,-3,"5","5",None),
}
def sub(parent,tag,value):
    child=ET.SubElement(parent,tag); child.text=str(value); return child

def build(out):
    index={}; frames=[]
    for name,seq in CLIPS.items():
        assert len({f.tobytes() for f in seq})==len(seq),name
        index[name]=range(len(frames),len(frames)+len(seq))
        for f in seq:
            l,t,right,b=f.getbbox()
            assert 0<l<right<32 and 0<t<b<32,(name,(l,t,right,b))
            assert set(f.getchannel("A").tobytes())=={0,255}
            if name=="fall":assert b*4<GROUND,(name,b)
            elif name=="climb":assert l==4,(name,l)
            else:assert b*4==GROUND,(name,b)
        frames.extend(seq)
    assert len(frames)==44
    atlas=Image.new("RGBA",(11*128,4*128))
    for i,f in enumerate(frames):
        atlas.paste(f.resize((128,128),K),(128*(i%11),128*(i//11)))
    b=io.BytesIO();atlas.save(b,format="PNG")
    data=b.getvalue()
    x=ET.Element("AnimationXML");head=ET.SubElement(x,"Header")
    sub(head,"Title","Midnight Pocket (review)");sub(head,"Author","SM concept / AI-assisted coordinate art")
    img=ET.SubElement(x,"Image")
    for key,v in (("TilesX",11),("TilesY",4),("GroundY",GROUND),("Png",base64.b64encode(data).decode("ascii"))):sub(img,key,v)
    spawn=ET.SubElement(ET.SubElement(x,"Spawns"),"Spawn",id="1",probability="100")
    sub(spawn,"X","screenW/2");sub(spawn,"Y","areaH-112");sub(spawn,"Next","1")
    for name,(clip,ms,dx,dy,next_state,border,gravity) in STATES.items():
        a=ET.SubElement(x,"Animation",id=name);sub(a,"Name",clip)
        for anchor in ("Start","End"):
            p=ET.SubElement(a,anchor)
            for key,v in (("X",dx),("Y",dy),("Interval",ms)):sub(p,key,v)
        seq=ET.SubElement(a,"Sequence")
        for i in index[clip]:sub(seq,"Frame",i)
        if name=="7":sub(seq,"Action","flip")
        sub(seq,"Next",next_state)
        for event,child in (("Border",border),("Gravity",gravity)):
            if child:sub(ET.SubElement(a,event),"Next",child)
    ET.indent(x);out.mkdir(parents=True,exist_ok=True)
    ET.ElementTree(x).write(out/"deskpet.xml",encoding="utf-8",xml_declaration=True)
    (out/"review-atlas.png").write_bytes(data)
    atlas.crop((0,0,128,128)).save(out/"icon.png")
    contact=Image.new("RGB",(1024,128*len(CLIPS)),"#293343")
    for y,(clip,seq) in enumerate(CLIPS.items()):
        ms=next(a[1] for a in STATES.values() if a[0]==clip)
        for i,f in enumerate(seq):contact.paste(tile(f,4),(128*i,128*y))
        for s in (1,2,4):
            panels=[tile(f,s) for f in seq]
            path=out/f"{clip}-{32*s}px.gif"
            panels[0].save(path,save_all=True,append_images=panels[1:],duration=ms,loop=0,disposal=2,optimize=False)
            with Image.open(path) as g:
                assert g.n_frames==len(seq) and g.info["loop"]==0
                for i,f in enumerate(ImageSequence.Iterator(g)):
                    assert f.info["duration"]==ms
                    assert f.convert("RGB").tobytes()==panels[i].tobytes()
    contact.save(out/"contact-sheet.png")
    print("PASS: 44 RGBA tiles, 12 eSheep states, 30 exact decoded GIFs, and separate floor/fall/wall contact contracts")

if __name__=="__main__":
    p=ArgumentParser(description=__doc__);p.add_argument("--out",type=Path,required=True)
    build(p.parse_args().out)

