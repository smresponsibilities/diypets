"""Native eSheep review-pack builder for #51. No catalog or built-in changes."""
from argparse import ArgumentParser
from pathlib import Path
from xml.etree import ElementTree as ET
import base64
import io
from PIL import Image, ImageDraw, ImageSequence
from render import pose, tile

K=Image.Resampling.NEAREST
INK="#40263a"
CORAL="#ce6555"
MID="#a84a57"
LIT="#f8ad7c"
DARK="#70435d"
GLINT="#fff0c9"
GROUND=112

def front(k):
    """Body pivots through two quarter views around plated support feet."""
    im=Image.new("RGBA",(32,32));d=ImageDraw.Draw(im)
    t=k-1
    def p(q,c):d.polygon(q,c,outline=INK)
    for x,offset in [(11,-t),(20,t)]:
        d.line([(x,18),(x-1+offset,23),(x-3+offset,26),(x-1+offset,26)],INK,3)
        d.line([(x,19),(x+offset,23),(x-2+offset,26)],MID)
    p([(7,17),(8,13),(12,10),(16,9),(22,10),(25,13),
       (26,17),(24,20),(20,22),(12,22),(9,20)],CORAL)
    d.line([(11,12),(15,10),(21,11)],LIT)
    d.line([(14,21),(19,21),(23,19)],MID)
    for x in (12+t,19+t):
        d.line([(x+1,15),(x,10)],INK,2)
        d.rectangle((x-1,9,x+1,11),INK)
        d.point((x-1,9),GLINT)
    left=2+t;right=26+t
    p([(9,17),(5,17),(left+1,15),(left,12),(left+2,11),
       (left+3,14),(left+5,11),(left+6,12),(left+6,16),(8,20)],LIT)
    p([(23,17),(25,16),(right,12),(right+1,12),(right+2,15),
       (right+3,14),(right+3,18),(right+1,19),(24,20)],MID)
    for x,y in ((12,13),(16,12),(21,13)):d.point((x,y),"#ffe0a5")
    return im

def side(kind,k):
    """Independent alert, tuck-in-air and squash/recovery silhouettes."""
    im=Image.new("RGBA",(32,32));d=ImageDraw.Draw(im)
    air=kind=="fall";idle=kind=="watch"
    # IDLE must communicate alert posture; not a slowed walk.
    shell=[0,-1,0][k] if idle else [0,-2,-1][k] if air else [3,2,1,0][k]
    low=([23,24,25][k] if air else 27)
    raise_claw=([1,2,0][k] if idle else [3,4,2][k] if air else [-1,0,2,1][k])
    def p(q,c):d.polygon(q,c,outline=INK)
    for x,sgn in [(13,-1),(21,1)]:
        x2=x+sgn*(1 if air else 3)
        d.line([(x,18),(x2,low-4),(x2+sgn,low-2),(x2+2*sgn,low-1)],INK,3)
        d.line([(x,19),(x2,low-4),(x2+sgn,low-2),(x2+2*sgn,low-1)],MID)
    d.line([(16,20),(17,24 if not air else low-2)],DARK,2)
    p([(8,17),(9,12+shell),(13,9+shell),(17,8+shell),(22,9+shell),
        (25,12+shell),(26,16+shell),(24,20),(21,22),(13,22),(9,20)],CORAL)
    d.line([(13,10+shell),(17,9+shell),(21,10+shell)],LIT)
    d.line([(14,21),(19,21),(23,19)],MID,2)
    for x,y in [(15,12),(19,11),(20,13),(22,14)]:
        d.point((x,y+shell),"#ffe0a5" if x in (15,20) else "#cd8a80")
    h=raise_claw
    p([(11,17),(8,17),(6,16-h),(6,12-h),(4,13-h),(3,11-h),
       (2,12-h),(2,16-h),(3,19-h),(6,20-h),(8,20),(11,19)],LIT)
    p([(9,14),(6,12),(5,9),(6,8),(7,9),(8,10),(9,11)],MID)
    for x,y in [(10,11+shell),(13,8+shell)]:
        d.line([(x+1,y+3),(x,y)],INK,2)
        d.rectangle((x-1,y-1,x+1,y+1),INK)
        if not (kind=="land" and k==0):d.point((x-1,y-1),GLINT)
    return im

CLIPS={
    "side-step":[pose("side-step",k) for k in range(6)],
    "rest":[pose("tuck-rest",k) for k in range(4)],
    "watch":[side("watch",k) for k in range(3)],
    "turn":[pose("side-step",0)]+[front(k) for k in range(3)],
    "fall":[side("fall",k) for k in range(3)],
    "land":[side("land",k) for k in range(4)],
}
# Movement applies only to the stepping animation. Rest and pivot are stationary.
STATES={
    "1":("side-step",140,-2,0,"1","7","5"),
    "2":("watch",280,0,0,"1",None,"5"),
    "12":("watch",280,0,0,"1",None,"5"),
    "13":("rest",320,0,0,"1",None,"5"),
    "7":("turn",140,0,0,"1",None,"5"),
    "4":("fall",150,0,0,"4",None,None),
    "5":("fall",100,0,5,"5","9",None),
    "9":("land",100,0,0,"1",None,None),
    "10":("land",160,0,0,"1",None,None),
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
            assert b*4==GROUND if name!="fall" else b*4<GROUND,(name,b)
        frames.extend(seq)
    assert len(frames)==24
    atlas=Image.new("RGBA",(6*128,4*128))
    for i,f in enumerate(frames):
        atlas.paste(f.resize((128,128),K),(128*(i%6),128*(i//6)))
    b=io.BytesIO();atlas.save(b,format="PNG")
    data=b.getvalue()
    x=ET.Element("AnimationXML");head=ET.SubElement(x,"Header")
    sub(head,"Title","Copper Pot (review)");sub(head,"Author","SM concept / AI-assisted coordinate art")
    img=ET.SubElement(x,"Image")
    for key,v in (("TilesX",6),("TilesY",4),("GroundY",GROUND),("Png",base64.b64encode(data).decode("ascii"))):sub(img,key,v)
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
    contact=Image.new("RGB",(768,128*len(CLIPS)),"#293343")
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
    print("PASS: 24 RGBA tiles, 9 eSheep states, 18 exact decoded GIFs, and locked grounded-vs-falling contacts")

if __name__=="__main__":
    p=ArgumentParser(description=__doc__);p.add_argument("--out",type=Path,required=True)
    build(p.parse_args().out)

