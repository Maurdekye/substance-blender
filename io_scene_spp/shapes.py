"""Original brush masks and vector-style patches generated on a small square grid."""
import math
import numpy as np


# Brush label, spacing as a fraction of diameter, orient to stroke, scatter rotation.
TIPS = {"ROUND":("Round",.08,False,False), "SOFT":("Airbrush",.08,False,False),
        "INK":("Calligraphy",.06,False,False), "PENCIL":("Pencil",.12,False,True),
        "CHALK":("Chalk",.13,False,True), "BROOM":("Bristle",.08,True,False),
        "SPRAY":("Spray",.22,False,True), "DASH":("Stitch",.62,True,False),
        "DOUBLE":("Twin stitch",.62,True,False), "LACE":("Cross stitch",.66,True,False),
        "RIVET":("Rivets",.89,False,False), "TRACK":("Track",.72,True,False)}
# Additional original tips. Parameters are local recipes, independent of any external shelf.
RECIPES = {
    "FLUFF":("Short fur",.18,True,False,"fur_plume",{"number":22},"avatar coat hair animal"),
    "FUR":("Fine fur",.11,True,False,"fur_plume",{"number":47,"length":.96},"avatar hair strands"),
    "LOCKS":("Hair clumps",.14,True,False,"fur_plume",{"number":8,"width":.077},"avatar hair locks"),
    "LASH":("Eyelashes",.72,True,False,"lashes",{},"avatar eye makeup hair"),
    "FRECKLE":("Freckles",.54,False,True,"dots_sparse",{"number":40,"size":.125},"avatar face skin nose"),
    "PAWS":("Paw trail",1.03,True,False,"paw_print",{},"avatar animal"),
    "STUD":("Pearls",.85,False,False,"pearl",{},"accessory bead shiny jewelry"),
    "BUTTON":("Button",1.3,True,False,"button",{},"fashion shirt sewing"),
    "EYELET":("Eyelet",.95,False,False,"tightening_cord_eyelet",{},"grommet metal strap"),
    "ZIP":("Zipper",.9,True,False,"zipper",{},"fashion seam jacket fabric"),
    "SEAM":("Puckered seam",.81,True,False,"seam_puckering",{},"fashion edge stitched thread"),
    "OVERLOCK":("Overlock",.44,True,False,"line_dashed_diagonal",{"line_scale_x":.57},"thread sewing stitch"),
    "BRAID":("Braid",.78,True,False,"braid",{},"plait rope trim hair thread cord"),
    "SCALLOP":("Scallop",.82,True,False,"scallop",{},"lace edging trim sewing"),
    "BANDAGE":("Bandage",.6,True,False,"bandage",{},"cloth tape strip fabric"),
    "RIP":("Torn edge",.49,True,False,"fabric_tear",{},"cloth fabric distressed tear rip"),
    "WASH":("Watercolor",.14,False,True,"watercolor",{},"watercolour art wet traditional"),
    "DRY":("Dry brush",.14,True,False,"gouache_paint",{},"paint bristles hair"),
    "HATCH":("Hatching",.24,False,False,"hatched_01",{"number":80},"cross hatch sketch drawing"),
    "STREAK":("Scratch",.41,False,False,"scratches",{"number":30,"size_y":.43},"wear cuts metal"),
    "SPONGE":("Sponge",.26,False,True,"sponge_01",{},"paint dirt porous patina"),
    "INK_SPOT":("Ink drops",.69,False,True,"ink_splatter",{},"splash splatter grime dirt"),
    "GLITTER":("Glitter",.48,False,True,"glitter",{"number":340,"size":.072},"sparkle cosmetic spray"),
    "SOIL":("Grunge",.23,False,True,"grunge_01",{"hardness":.21},"wear grime dirt rock sand"),
    "LEAVES":("Leaves",.71,True,False,"autumn_leaf",{},"leaf natural floral foliage vine"),
    "BLOSSOM":("Blossom",.88,False,True,"petal_star",{},"flower floral rose plant"),
    "FISSURE":("Cracks",.67,False,True,"crack",{},"grunge broken fracture glass"),
    "RIFLE":("Impact",1.14,False,True,"bullet_impact",{},"metal damage cracks"),
    "MESH":("Diamond grip",.35,False,False,"grip",{},"rubber net pattern"),
    "TREAD":("Tyre",.92,True,False,"tire2",{},"tire wheel track shoe sole rubber"),
    "SCREW":("Screws",1.17,False,False,"nail",{},"fastener metal hard surface hardware"),
    "ARC":("Weld bead",.65,True,False,"welding",{},"welding seam metal"),
}
TIPS.update({key:value[:4] for key,value in RECIPES.items()})


def keywords(key):
    return RECIPES[key][-1] if key in RECIPES else {
        "DASH":"fabric seam sewing thread", "DOUBLE":"fabric seam sewing thread",
        "LACE":"fabric seam sewing thread", "BROOM":"hair paint dry", "SOFT":"spray soft",
        "ROUND":"hard basic", "INK":"pen nib writing"}.get(key,"")


STAMPS = {"PAW":"Paw", "HEART":"Heart", "STAR":"Star", "BOLT":"Bolt",
          "PETAL":"Flower", "MOON":"Crescent", "ROSE":"Compass", "WAVE":"Waves",
          "STRIPE":"Stripes", "GRID":"Checker", "HONEY":"Honeycomb", "DOTS":"Halftone"}
PATCHES = {"PEAK":"Alpine", "ORBIT":"Orbit", "CITRUS":"Citrus", "PAD":"Paw print",
           "SPARK":"Flash", "RIDGE":"Summit", "CUT":"Heart", "FLOWER":"Bloom",
           "NORTH":"Compass", "OCEAN":"Tide", "GLOW":"Starlight", "ECLIPSE":"Eclipse"}


def grid(side):
    a = (np.arange(side,dtype=np.float32)+.5)*(2./side)-1.
    return np.meshgrid(a,a)


def segment(x,y,u,v,a,b):
    dx,dy = a-u,b-v
    t = np.clip(((x-u)*dx + (y-v)*dy)/(dx*dx+dy*dy),0.,1.)
    return np.hypot(x-u-t*dx,y-v-t*dy)


def tip(key, x, y):
    if key in RECIPES:
        from . import preset_shapes
        *_,shape,params,keywords = RECIPES[key]
        x,y = np.broadcast_arrays(x,y)
        mask = preset_shapes.render(shape,params,x,y)
        return mask.T[::-1] if shape in {"zipper","seam_puckering","line_dashed_diagonal","bandage",
            "fabric_tear","gouache_paint","autumn_leaf","tire2","welding"} else mask
    radius = np.hypot(x,y)
    clip = lambda k: np.clip(k,0.,1.)
    if key=="ROUND":
        return clip((.93-radius)*100+.5)
    if key=="SOFT":
        return clip(1.-radius**1.4)**2
    if key=="INK":
        return clip((1.-np.hypot((x+y)*.77,(y-x)*3.2))*30+.5)
    if key in {"PENCIL","CHALK","SPRAY"}:
        rng = np.random.default_rng(25)
        noise = rng.random(radius.shape,dtype=np.float32)
        if key=="PENCIL":
            return clip((.52-radius)*3)*(.28+.72*noise)
        if key=="CHALK":
            dry = np.sin(142*x+3*np.sin(45*y))*np.cos(87*y-2*np.cos(29*x))
            return clip((.88-radius+dry*.14)*5)*clip(noise*1.4+dry*.8-.28)
        dot = np.zeros_like(x)
        for cx,cy,r in rng.uniform((-.83,-.83,.009),(.83,.83,.073),(100,3)):
            if cx**2+cy**2<.87:
                np.maximum(dot,clip((r-np.hypot(x-cx,y-cy))*160+.5),out=dot)
        return dot
    if key=="BROOM":
        v = np.sin(x*83+np.cos(57*x))+np.sin(158*x)
        return clip((.86-radius+.07*v)*9)*clip(.37+.29*v)
    if key in {"DASH","DOUBLE"}:
        axis = x if key=="DASH" else abs(x)-.28
        return clip((.086-segment(axis,y,0,-.36,0,.36))*180+.5)
    if key=="LACE":
        return clip((.083-segment(abs(x),abs(y),0,0,.42,.42))*120+.5)
    if key=="RIVET":
        return np.maximum(clip((.55-radius)*80),clip((.064-abs(radius-.70))*80))
    if key=="TRACK":
        return clip((.089-segment(abs(x),y,.03,-.27,.68,.24))*140+.5)
    raise ValueError("Unknown brush tip")


def polygon(x,y,points):
    inside = np.zeros_like(x,dtype=bool)
    for (a,b),(c,d) in zip(points,points[1:]+points[:1]):
        if b!=d:
            inside ^= ((y>b)!=(y>d)) & (x<(c-a)*(y-b)/(d-b)+a)
    return inside


def star(x,y,n,r=.89,inner=.45):
    angles = np.arange(2*n) * math.pi/n
    points = [(math.sin(a)*size,math.cos(a)*size) for i,a in enumerate(angles)
              for size in (inner if i%2 else r,)]
    return polygon(x,y,points)


def stamp(key,x,y):
    r = np.hypot(x,y)
    t = np.arctan2(y,x)
    if key=="PAW":
        u = abs(x)
        return ((np.hypot(x,(y+.35)*1.15-.11*np.cos(8*x))<.52) |
                (np.hypot((u-.24)*1.35,y-.52)<.27) |
                (np.hypot((u-.648)*1.34,(y-.17)+.38*(u-.648))<.236))
    if key=="HEART":
        a,b = x*1.44,(y+.12)*1.48
        return (a*a+b*b-1)**3 < a*a*b**3
    if key=="STAR":
        return star(x,y,5,.89,.407)
    if key=="BOLT":
        return polygon(x,y,[(-.14,.87),(.56,.87),(.09,.16),(.63,.16),(-.43,-.92),
                            (-.16,-.15),(-.58,-.15)])
    if key=="PETAL":
        return (r<(.64-.206*np.cos(6*t))) & (r>.204)
    if key=="MOON":
        return (np.hypot(x+.043,y)<.816)&(np.hypot(x-.282,y-.235)>.725)
    if key=="ROSE":
        return (star(x,y,8,.9,.232) | (abs(r-.627)<.041)) & (r>.15)
    if key=="WAVE":
        return (np.abs((y+.13*np.cos(x*7)+.21)%.42-.21)<.096)&(abs(y)<.68)&(abs(x)<.89)
    if key=="STRIPE":
        return ((x-y+.12)%.48<.24)&(np.maximum(abs(x),abs(y))<.87)
    if key=="GRID":
        return ((np.floor(x*3.55)+np.floor(y*3.55))%2==0)&(np.maximum(abs(x),abs(y))<.843)
    if key=="HONEY":
        def tile(a,b):
            u,v = abs((a+.27)%.54-.27),abs((b+.46765)%.9353-.46765)
            return np.maximum(u,(u+1.732*v)*.5)<.225
        return (tile(x,y)|tile(x+.27,y+.46765))&(np.maximum(abs(x),abs(y))<.902)
    if key=="DOTS":
        return (np.hypot((x+.11)%.22-.11,(y+.11)%.22-.11)<.103*(1-r**1.6))&(r<.9)
    raise ValueError("Unknown stencil")


def patch(key,side=512):
    """Draw at twice the working resolution and resolve straight alpha."""
    x,y = grid(side*2)
    r = np.hypot(x,y)
    a = np.arctan2(y,x)
    rgba = np.zeros((*r.shape,4),dtype=np.float32)
    cream,blue,coral,gold,teal = "fff1ca","102848","fe664d","ffbd3e","34b5a5"

    def paint(mask,color):
        rgba[mask] = [c/255 for c in bytes.fromhex(color)]+[1.]

    if key in {"PEAK","RIDGE"}:
        edge = r if key=="PEAK" else np.maximum(abs(x),np.maximum(abs(x)*.49+abs(y)*.866,0.))*1.115
        paint(edge<.929,cream)
        paint(edge<.87,blue)
        inside = edge<.783
        paint(inside,coral if key=="PEAK" else teal)
        paint(inside & (np.hypot(x-.25,y-.246)<.27),gold)
        if key=="PEAK":
            paint(inside & (y<.11)&(y% .115<.032),blue)
        ridge = np.maximum(.34-abs(x+.206)*1.14,.151-abs(x-.286)*1.03)
        paint(inside & (y<ridge),cream)
        paint(inside & (y<ridge-.13),blue)
        paint((abs(y+.491)<.035)&(abs(x)<.276),gold)
    elif key=="ORBIT":
        u,v = (.933*x+.359*y),(.933*y-.359*x)
        ring = np.hypot(u,v*3.6)
        paint(r<.64,cream)
        paint(r<.575,"8859c0")
        paint((r<.575)&(v>.118),"c08beb")
        paint((r<.575)&(v<-.25),"473380")
        paint((ring<.977)&(ring>.76)&((r>.613)|(v<0)),gold)
        for px,py,size in ((-.62,.64,.169),(.45,.78,.12),(.71,-.52,.19)):
            paint(star(x-px,y-py,4,size,size*.27),cream)
    elif key=="CITRUS":
        paint(r<.891,"ff9d29")
        paint(r<.809,cream)
        paint((r<.738)&(r>.082)&(abs(np.sin(a*4))*r>.083),coral)
        paint((r<.738)&(r>.082)&(np.sin(a*4)*r>.083),gold)
        paint((r<.654)&(r>.584)&(abs(np.sin(a*4))*r>.186),cream)
    elif key in {"PAD","CUT","FLOWER","SPARK"}:
        shape,tint = {"PAD":("PAW",teal),"CUT":("HEART","e9476c"),
                      "FLOWER":("PETAL","d186fa"),"SPARK":("BOLT",gold)}[key]
        if key=="SPARK":
            paint(r<.824,cream)
            paint(r<.748,coral)
        paint(stamp(shape,x*1.025-.035,y*1.025+.05),blue)
        paint(stamp(shape,x*1.05,y*1.05),cream)
        paint(stamp(shape,x*1.20,y*1.20),tint)
        if key=="FLOWER":
            paint(r<.263,cream)
            paint(r<.197,gold)
        if key=="CUT":
            paint(star(x+.339,y-.31,4,.18,.045),cream)
    elif key=="NORTH":
        paint(r<.836,blue)
        paint((r<.783)&(r>.726),gold)
        paint(star(x,y,8,.966,.26),cream)
        paint(star(x,y,4,.913,.184),teal)
        paint(star(x,y,4,.913,.184)&(y>0)&(y>abs(x)),coral)
        paint(r<.146,blue)
        paint(r<.066,cream)
    elif key=="OCEAN":
        paint(r<.923,cream)
        paint(r<.856,blue)
        paint((r<.79)&(np.hypot(x,y-.025)<.616),gold)
        for j,col in enumerate((cream,teal,"2d7193",cream,blue)):
            base = .1-.164*j+np.sin(6*x+j*.66)*.098
            paint((r<.80)&(y<base),col)
    elif key=="GLOW":
        paint(star(x,y,5,.96,.455),cream)
        paint(star(x,y,5,.796,.372),gold)
        paint(star(x,y,5,.569,.266),coral)
        paint(star(x,y,5,.298,.132),cream)
    elif key=="ECLIPSE":
        paint(r<.921,"39285a")
        paint((r<.872)&(r>.826),cream)
        paint(stamp("MOON",x*1.26,y*1.26),"eba6d4")
        paint(star(x-.322,y-.247,4,.307,.112),gold)
        paint(star(x+.128,y-.43,4,.14,.041),cream)
        paint(star(x-.129,y+.14,4,.108,.032),cream)
    else:
        raise ValueError("Unknown patch")
    pixels = rgba.reshape(side,2,side,2,4).mean(axis=(1,3))
    pixels[:,:,:3] /= np.maximum(.000001,pixels[:,:,3:])
    return pixels


def pattern(key,side=512):
    x,y = grid(side*2)
    return stamp(key,x,y).reshape(side,2,side,2).mean(axis=(1,3),dtype=np.float32)
