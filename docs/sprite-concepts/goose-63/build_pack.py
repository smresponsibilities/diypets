"""Compile the Goose review art into a self-contained 128px eSheep pack."""
from argparse import ArgumentParser
from pathlib import Path
from xml.etree import ElementTree as ET
import base64
import io
from PIL import Image, ImageDraw, ImageSequence
from render import pose, tile

K=Image.Resampling.NEAREST
INK="#34404a"
WARM="#fff1cd"
SHADE="#bac8c2"
DARK="#839da2"
ORANGE="#ef9354"
GROUND=116

def quarter(k):
    """Review front and quarter neck shapes; runtime flips after the final pose."""
    im=Image.new("RGBA",(32,32));d=ImageDraw.Draw(im)
    f=k-1
    def p(q,c):d.polygon(q,c,outline=INK)
    for x in (11,19):
        p([(x,26),(x+3,26),(x+4,27),(x+3,28),(x-1,28),(x-2,27)],ORANGE)
    p([(8,21),(9,19),(13,17),(12+f,13),(11+f,8),(13+f,5),(17+f,5),
       (20+f,7),(20+f,10),(18+f,12),(18,17),(22,18),(25,21),
       (25,23),(23,25),(19,26),(14,26),(10,24)],WARM)
    d.polygon([(9,22),(11,23),(13,23),(15,25),(13,25),(10,24)],SHADE)
    d.polygon([(23,20),(25,22),(23,24),(20,24),(19,23)],SHADE)
    d.line([(18,13),(18,16),(19,17)],SHADE)
    for x in (13+f,17+f):
        d.rectangle((x,7,x+1,8),INK);d.point((x,7),"#fff8e4")
    x=15+f*2
    p([(x-2,9),(x+1,9),(x+2,10),(x+1,12),(x-1,12),(x-3,10)],ORANGE)
    return im

def profile(kind,k):
    # Fixed left character identity; upright watch, lifted flight tuck and
    # lower-neck touchdown are separately drawn, not scaled or whole-frame shifted.
    a=kind=="fall"; idle=kind=="watch"
    h=([0,-1,0][k] if idle else [0,1,-1][k] if a else [4,2,1,0][k])
    base=([23,24,25][k] if a else 28)
    bro=(0,1,2)[k] if idle else (1,3,2)[k] if a else (0,1,2,1)[k]
    im=Image.new("RGBA",(32,32));d=ImageDraw.Draw(im)
    def p(q,c):d.polygon(q,c,outline=INK)
    for x,f in ((14,0),(19,1)):
        foot=base-(f if a else 0)
        p([(x,foot-3),(x+2,foot-2),(x+2,foot-1),(x+1,foot),(x-2,foot),(x-3,foot-1)],
          ORANGE if not f else "#be774f")
    p([(12,base-7),(16,base-10),(20,base-10),(25,base-9),(28,base-11),
       (28,base-7),(25,base-4),(20,base-2),(14,base-3),(11,base-5)],WARM)
    d.polygon([(15,base-4),(21,base-4),(25,base-6),(24,base-4),(21,base-3),(15,base-3)],DARK)
    p([(14,base-4),(11,base-5),(11,base-9),(10,13+h),(8,12+h),
       (5,11+h),(5,8+h),(7,6+h),(10,6+h),(12,7+h),(13,10+h),
       (13,15+h),(14,base-7),(16,base-6)],WARM)
    d.line([(12,11+h),(12,14+h),(13,base-7)],SHADE)
    p([(5,8+h),(3,9+h),(2,10+h),(4,11+h),(6,10+h)],ORANGE)
    if idle and k==2:d.line([(8,8+h),(9,9+h)],INK)
    else:d.rectangle((8,8+h,9,9+h),INK);d.point((8,8+h),"#fff8e4")
    p([(16,base-8),(20,base-10-bro),(24,base-10-bro),
       (23,base-8-bro),(22,base-6),(17,base-5)],SHADE)
    d.line([(17,base-7),(21,base-8-bro),(23,base-9-bro)],WARM)
    return im

CLIPS={
    "waddle":[pose("waddle",k) for k in range(6)],
    "honk":[pose("honk",k) for k in range(4)],
    "rest":[pose("tucked-rest",k) for k in range(4)],
    "watch":[profile("watch",k) for k in range(3)],
    "turn":[pose("waddle",0)]+[quarter(k) for k in range(3)],
    "fall":[profile("fall",k) for k in range(3)],
    "land":[profile("land",k) for k in range(4)],
}
# Gesture 20 is a silent beak pose sequence, never audio, text or input.
STATES={
    "1":("waddle",140,-2,0,"1","7","5"),
    "20":("honk",140,0,0,"1",None,"5"),
    "13":("rest",320,0,0,"1",None,"5"),
    "2":("watch",280,0,0,"1",None,"5"),
    "12":("watch",280,0,0,"1",None,"5"),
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
    assert len(frames)==28
    atlas=Image.new("RGBA",(7*128,4*128))
    for i,f in enumerate(frames):
        atlas.paste(f.resize((128,128),K),(128*(i%7),128*(i//7)))
    b=io.BytesIO();atlas.save(b,format="PNG")
    data=b.getvalue()
    x=ET.Element("AnimationXML");head=ET.SubElement(x,"Header")
    sub(head,"Title","Cloud Honk (review)");sub(head,"Author","SM concept / AI-assisted coordinate art")
    img=ET.SubElement(x,"Image")
    for key,v in (("TilesX",7),("TilesY",4),("GroundY",GROUND),("Png",base64.b64encode(data).decode("ascii"))):sub(img,key,v)
    spawn=ET.SubElement(ET.SubElement(x,"Spawns"),"Spawn",id="1",probability="100")
    sub(spawn,"X","screenW/2");sub(spawn,"Y","areaH-116");sub(spawn,"Next","1")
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
    print("PASS: 28 RGBA tiles, 10 eSheep states, 21 exact decoded GIFs, and locked grounded-vs-falling contacts")

if __name__=="__main__":
    p=ArgumentParser(description=__doc__);p.add_argument("--out",type=Path,required=True)
    build(p.parse_args().out)

