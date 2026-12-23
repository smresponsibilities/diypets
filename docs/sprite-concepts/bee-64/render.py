"""Generate Pollen Parcel from native pixel coordinates (Python 3 + Pillow)."""
from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent
ZOOM = Image.Resampling.NEAREST
INK = "#3b2830"
DARK = "#55404a"
FUR = "#b86b36"
GOLD = "#efad40"
CREAM = "#ffdd83"
TAIL = "#ece2c7"
WING_EDGE = "#516678"
FAR = "#8295a5"
WING = "#accece"
GLASS = "#e5f2e6"
POLLEN = "#e87d46"
CHECK = ("#f2eadc", "#e1d5c6")
# The wing root stays fixed as the leading edge traces a shallow arc.
WINGS = [
    [(15,14),(13,10),(10,6),(11,3),(14,3),(17,6),(18,10),(18,14)],
    [(15,14),(16,9),(18,4),(21,3),(23,5),(22,8),(19,13),(18,14)],
    [(15,14),(18,10),(23,7),(27,7),(28,9),(26,11),(20,14)],
    [(15,14),(15,11),(20,6),(23,5),(25,7),(22,10),(19,14)],
]
FAR_WINGS = [
    [(15,14),(14,8),(16,4),(18,4),(19,7),(18,12)],
    [(15,14),(19,7),(23,5),(25,6),(24,9),(19,13)],
    [(15,14),(21,10),(26,10),(27,12),(23,14)],
    [(15,14),(18,8),(21,5),(23,6),(22,9),(18,14)],
]
GLINT = [[(12,5),(13,5),(15,7)],[(20,5),(21,5),(19,8)],
         [(24,8),(26,8)],[(21,7),(23,7)]]
FRONT_LEG = [
    [(12,19),(11,21),(9,22)], [(12,19),(10,20),(8,20)],
    [(12,19),(10,18),(8,18)], [(12,19),(11,21),(8,21)],
]
HIND_LEG = [
    [(19,18),(20,21),(22,23)], [(19,18),(21,20),(23,21)],
    [(19,18),(21,19),(23,18)], [(19,18),(21,20),(23,22)],
]

def sprite(motion, k):
    if motion not in ("hover","comb") or k not in range(4):
        raise ValueError("unknown motion/phase")
    im = Image.new("RGBA",(32,32))
    d = ImageDraw.Draw(im)
    def poly(points, fill, edge=INK):
        d.polygon(points,fill,outline=edge)
    # Far legs read through the gaps. Feet are not little human shoes.
    d.line([(17,18),(17,22),(16,23)], DARK)
    d.line([(22,18),(23,20),(25,20)], DARK)
    # Warm-white rump with a clipped, not pointed, tip; two chocolate bands.
    poly([(14,12),(19,11),(22,11),(26,13),(28,15),(28,16),(26,18),
          (23,19),(19,20),(15,19),(13,16)], TAIL)
    poly([(17,12),(20,12),(22,13),(23,15),(22,18),(19,19),(17,18)], GOLD)
    d.line([(22,12),(23,13),(24,15),(23,17),(23,18)], DARK,2)
    d.line([(26,14),(27,15),(27,16)],"#ffefcf")
    # Short soft nap: hand-stepped back, one cream shoulder tuft.
    poly([(11,12),(12,10),(13,11),(15,10),(16,11),(18,11),(19,12),
          (20,13),(19,14),(20,15),(19,16),(20,17),(18,18),(17,20),
          (15,19),(14,20),(12,19),(10,17)], FUR)
    d.polygon([(11,13),(13,12),(15,12),(16,13),(17,13),(16,14),(14,14),
               (13,16),(11,16)], GOLD)
    d.line([(12,13),(14,12),(15,12)], CREAM)
    # The veined, paired wings connect to a single thoracic socket.
    w = k if motion == "hover" else (2 if k in (0,3) else 3)
    poly(FAR_WINGS[w], FAR, WING_EDGE)
    poly(WINGS[w], WING, WING_EDGE)
    d.line(GLINT[w],GLASS)
    d.line([(16,13),(17,12)],FAR)
    # Side-facing head, elbowed feelers, and one cream eye glint.
    d.line([(9,12),(8,10),(5,9)], INK)
    d.point((5,8),INK)
    d.line([(10,12),(10,9),(9,8)], DARK)
    poly([(7,12),(11,11),(13,13),(13,15),(12,18),(9,19),(7,18),
          (6,17),(5,17),(6,15),(6,13)], DARK)
    d.line([(7,13),(9,12)],"#a58a70")
    d.rectangle((7,14,9,16),INK); d.point((7,14),GLASS)
    d.point((6,17),FUR)
    # The near tibia holds a single burnt-orange pollen parcel. In 'comb'
    # the near foreleg rises to the face and the basket folds under the body.
    l = k if motion == "comb" else 0
    d.line(FRONT_LEG[l], INK)
    d.line(HIND_LEG[l], INK)
    bx,by=HIND_LEG[l][1]
    d.ellipse((bx-1,by-1,bx+1,by+1),POLLEN)
    d.point((bx,by-1),CREAM)
    return im

def checkboard(im, scale):
    s=im.width*scale
    out=Image.new("RGB",(s,s),CHECK[0])
    d=ImageDraw.Draw(out); tile=4*scale
    for y in range(0,s,tile):
        for x in range(0,s,tile):
            if (x//tile+y//tile)%2:
                d.rectangle((x,y,x+tile-1,y+tile-1),CHECK[1])
    out.paste(im.resize((s,s),ZOOM),(0,0),im.getchannel("A").resize((s,s),ZOOM))
    return out

def render(path=ROOT):
    path.mkdir(parents=True,exist_ok=True)
    master=sprite("hover",0)
    master.save(path/"master-32.png")
    master.resize((128,128),ZOOM).save(path/"master-128.png")
    contact=Image.new("RGB",(512,256))
    for row,motion in enumerate(("hover","comb")):
        frames=[sprite(motion,k) for k in range(4)]
        strip=Image.new("RGBA",(128,32))
        for k,frame in enumerate(frames):
            strip.paste(frame,(32*k,0))
            contact.paste(checkboard(frame,4),(128*k,128*row))
        strip.save(path/(motion+"-strip.png"))
        for scale in (1,4):
            imgs=[checkboard(frame,scale) for frame in frames]
            imgs[0].save(path/f"{motion}-{32*scale}px.gif",save_all=True,
                         append_images=imgs[1:],duration=140,loop=0,disposal=2,optimize=False)
    contact.save(path/"contact-sheet.png")

if __name__=="__main__":
    render()
