"""Original procedural alpha shapes used for local brushes and preset approximations.

These functions read scalar controls only. They do not execute Substance graphs.
"""
import math
import numpy as np

from . import shapes


def clip(x):
    return np.clip(x,0.,1.)


def smooth(x):
    x = clip(x)
    return x*x*(3.-2.*x)


def grain(x,y,n,rng):
    """Bilinear value noise with a smooth first derivative at cell boundaries."""
    heights = rng.random((n+2,n+2),dtype=np.float32)
    u = (x+1.)*(n*.5)
    v = (y+1.)*(n*.5)
    i,j = u.astype(np.int32),v.astype(np.int32)
    a,b = smooth(u-i),smooth(v-j)
    return ((1-b)*((1-a)*heights[j,i]+a*heights[j,i+1])+
            b*((1-a)*heights[j+1,i]+a*heights[j+1,i+1])).astype(np.float32)


def dab(x,y,d,feather=.015):
    return smooth(.5+(d-np.hypot(x,y))/feather)


def specks(x,y,rng,n,radius,scatter=1.,spread=.8):
    """Render ellipses inside small local windows to keep dense tips quick."""
    side = len(x)
    result = np.zeros_like(x)
    for u,v,k,a in rng.random((min(900,int(n)),4)):
        u,v = (u*2-1)*scatter,(v*2-1)*scatter
        r = max(1.5/side,radius*(1-spread*k))
        i,j = int((u+1)*side*.5),int((v+1)*side*.5)
        width = max(2,math.ceil(r*side*.55)+1)
        box = np.s_[max(0,j-width):j+width+1,max(0,i-width):i+width+1]
        chip = dab(x[box]-u,y[box]-v,r,max(2/side,.23*r))
        np.maximum(result[box],chip*(.26+.74*a),out=result[box])
    return result


def cuts(x,y,rng,count,width,length,angle,turn):
    side = len(x)
    result = np.zeros_like(x)
    for u,v,k,spin,a in rng.random((min(180,int(count)),5)):
        u,v = u*1.7-.85,v*1.7-.85
        phi = angle+turn*(spin-.5)*math.pi
        dx,dy = math.sin(phi)*length*k,math.cos(phi)*length*k
        i,j = int((u+1)*side*.5),int((v+1)*side*.5)
        w,h = [math.ceil((abs(span)+width)*side*.5)+2 for span in (dx,dy)]
        box = np.s_[max(0,j-h):j+h+1,max(0,i-w):i+w+1]
        dist = shapes.segment(x[box],y[box],u-dx,v-dy,u+dx,v+dy)
        value = clip(.5+(max(1/side,width)-dist)*side*.44)*(.35+.65*a)
        np.maximum(result[box],value,out=result[box])
    return result


def fissures(x,y,rng,soft):
    line = np.zeros_like(x)
    for i in range(5):
        angle = math.pi*(i*.4+.17)
        c,s = math.cos(angle),math.sin(angle)
        u,v = x*c+y*s,-x*s+y*c
        offset = (.018*np.sin(52*u+i)+.045*np.sin(17*u-i)+.09*np.sin(6*u+i))
        width = np.maximum(.002,.019-.016*u)
        stream = smooth((width-np.abs(v-offset))/.012+.5)
        for loc,weight in ((.44,.7),(.62,.5)):
            along = u-loc
            branch = np.abs(v-offset+(1 if i%2 else -1)*np.maximum(0.,along)*.75)
            stream = np.maximum(stream,weight*smooth((width*.85-branch)/.01+.5)*
                                smooth(along/.04)*smooth((.3-along)/.07))
        line = np.maximum(line,stream*smooth((u+.03)/.18))
    return line*soft


def generate(name,params,side):
    if not 32<=side<=1024:
        raise ValueError("Invalid tip resolution")
    x,y = shapes.grid(side)
    return render(name,params,x,y)


def render(name,params,x,y):
    def setting(key,default,low=0.,high=1.):
        value = params.get(key,default)
        if not isinstance(value,(int,float)) or not math.isfinite(value):
            return default
        return min(high,max(low,value))

    seed = int(setting("$randomseed",setting("Seed",27,0,2**32-1),0,2**32-1))
    rng = np.random.default_rng(seed)
    side = len(x)
    delta = 2./side
    hard = setting("hardness",.78)
    r = np.hypot(x,y)
    envelope = smooth((.99-r)/.27)
    rim = smooth((1.-r)/max(delta,1-hard))
    k = name.lower()
    if k in {"fur_plume","lashes"}:
        length = setting("length",.68,.16,.98)
        width = setting("width",.022,.004,.16)
        count = int(setting("number",7 if k=="lashes" else 23,2,110))
        value = np.zeros_like(r)
        for u,amount,curve,a in rng.random((count,4)):
            if k=="lashes":
                v = (x+.62)/1.27
                d = np.abs(y-(u-.5)*1.27*(1+.47*v)-.31*v*v)
                end = .7+.3*amount
            else:
                v = (y+.64)/(length+.84)
                d = abs(x-(u-.5)*1.42-(curve-.5)*v*.26+.13*v*v)
                end = .57+.43*amount
            taper = smooth((end-v)*2)*smooth(v*6.)
            coverage = smooth(.5+(width*taper-d)/max(delta,.01))
            value = np.maximum(value,coverage*(.42+.58*a)*smooth(taper*8.))
        value *= smooth((1.-r)/.1)
    elif k=="paw_print":
        value = shapes.stamp("PAW",x*1.11,y*1.1)*(.49+.51*grain(x,y,53,rng))
    elif k=="petal_star":
        spokes = np.cos(6.*np.arctan2(y,x))
        value = smooth((.64+.19*spokes-r)*55)*(.36+.5*r+.14*spokes)
        value = np.maximum(value,dab(x,y,.18))
    elif k=="pearl":
        value = smooth((.77-r)*65)*clip(.21+.59*(1-r**2)+.37*y-.25*x)
        value = np.maximum(value,dab(x+.24,y-.29,.15,.18))
        value = np.maximum(value,smooth((.07-abs(r-.72))*45)*.46)
    elif k=="button":
        value = np.maximum(dab(x,y,.72)*.55,.97*smooth((.086-abs(r-.67))*100))
        value *= 1.-dab(abs(x)-.19,abs(y)-.19,.097,.03)
    elif k=="braid":
        value = np.zeros_like(r)
        for idx in range(3):
            phi = y*math.pi+idx*(math.tau/3.)
            ribbon = smooth((.167-abs(x-.4*np.sin(phi)))*80)
            value = np.maximum(value,ribbon*(.69+.31*np.cos(phi)))
        value *= smooth((1.-r)*16.)
    elif k=="scallop":
        d = np.hypot(x+.28,y)
        value = smooth((.064-abs(d-.73))*90)*smooth((x+.27)*70)
        value = np.maximum(value,smooth((.04-abs(x+.27))*100)*smooth((.85-abs(y))*80))
        value = np.maximum(value,smooth((.04-abs(d-.48))*75)*smooth((x+.28)*70))
        leaf = smooth((.044-abs(d-.607))*100)*smooth(12*np.sin(np.arctan2(y,x+.28)*21))
        value = np.maximum(value,leaf*smooth((x+.28)*70))
    elif k in {"roundbrush","shape","shape_v2","squarebrush","brush_maker_photoshop",
             "shape_cone","gaussian","square_rectangle","shape_brick"}:
        sx,sy = 1.,1.
        size = params.get("size",params.get("Size_xy"))
        if isinstance(size,(list,tuple)) and len(size)==2:
            sx,sy = [min(1.,max(.01,float(v))) for v in size]
        sy *= setting("roundness",setting("Roundness",100.,1.,100.)*.01,.01,1.)
        sy *= 1.-setting("Squeeze",0.,0.,99.)*.01
        sy *= setting("size_ratio",1.,.01,2.)
        square = k in {"squarebrush","square_rectangle","shape_brick"}
        d = np.maximum(abs(x/sx),abs(y/sy)) if square else np.hypot(x/sx,y/sy)
        if k in {"gaussian","shape_cone"}:
            value = np.exp(-6*r*r)*envelope if k=="gaussian" else clip(1.-d)
        else:
            value = smooth((1.-d)/max(1-hard,delta)+(.5 if hard==1 else 0.))
    elif k in {"sharpline","line_dashed","line_oblong","line_dashed_diagonal","stitches_roller",
               "topstitches","stitch","seam_puckering","tightening_cord_lace"}:
        length = setting("line_scale_x",setting("Length",.62),.06,.86)
        radius = setting("line_scale_y",.19,.02,.8)*.53
        count = int(setting("line_count",2 if k=="topstitches" else 1,1,6))
        gap = setting("line_spacing",.37,.08,1.)
        cross = int(setting("stitch_type",0,0,4))==1
        value = np.zeros_like(r)
        for i in range(count):
            v = y-(i-(count-1)*.5)*min(gap,1.45/max(1,count-1))
            if k=="line_dashed_diagonal":
                v = v-x*.6
            if cross:
                d = np.minimum(shapes.segment(x,v,-length,-.37,length,.37),
                               shapes.segment(x,v,-length,.37,length,-.37))
            else:
                d = np.hypot(np.maximum(0.,abs(x)-length),v)
            shade = 1-.22*setting("line_stripes_opacity",.6)*(.5+.5*np.sin(93*x+39*v))
            value = np.maximum(value,smooth((radius-d)/(delta+.04+setting("Blur",0)*.2)+.5)*shade)
        if k=="seam_puckering":
            value = np.maximum(value,smooth(1.-abs(y))*.46*(.5+.5*np.cos(18*x+y*y*6)))
    elif k in {"zipper","zipper_tape"}:
        v = abs(y)
        tape = .26*smooth((.62-v)*35)
        teeth = smooth((.26-np.abs((x+.23*np.sign(y)+.5)%1.-.5))*55)
        spine = smooth((.16-abs(v-.31))*45)
        value = tape+(1-tape)*np.maximum(teeth*smooth((.34-v)*45),spine*.7)
    elif k in {"line_zigzag","line_wave","wiggly_stroke","shape_offset"}:
        t = np.sin(x*math.pi)
        if k=="line_zigzag":
            t = 2.*np.arcsin(t)/math.pi
        value = smooth((.12-abs(y-.48*t))/.06+.5)
    elif k in {"nail","tightening_cord_eyelet","bullet_impact"}:
        value = smooth((.15-np.abs(r-.55))/.035+.5)
        if k=="nail":
            value = np.maximum(smooth((.55-r)/.04)*(.65-.36*y),value)
            value *= .32+.68*smooth((np.abs(y+x*.3)-.045)/delta)
        if k=="bullet_impact":
            value = np.maximum(fissures(x,y,rng,envelope),smooth((.45-r)*18))
    elif k in {"tire","tire_1","tire2","grip","shutter_parting_line"}:
        v = abs(y)
        offset = x+.46*v*(1 if k!="tire2" else -1)
        mark = np.abs((offset+.25)%.5-.25)
        value = smooth((.135-mark)*45)*smooth((.78-v)*45)
        value *= .2+.8*smooth((np.abs(v-.39)-.04)*70)
        if k=="grip":
            value = clip((np.cos(15*(x+y))+np.cos(15*(x-y)))*2-.22)*envelope
    elif k in {"ornament_leaf","autumn_leaf","ivy_branch"}:
        width = setting("width",.6,.18,.95)
        d = abs(y+.11*np.sin(4*x))-width*(1.-(x/.9)**2)
        ribs = np.abs(np.sin((x-.6*np.abs(y))*21))
        value = smooth(-d/.025+.5)*(.55+.42*ribs)*smooth((.94-abs(x))/.08)
        value = np.maximum(value,clip(1.-abs(y+.11*np.sin(4*x))*27)*envelope)
    elif k=="footprints":
        value = dab(x+.36,y,.29)+dab((x-.3)*.75,y,.33)
        value *= .53+.47*clip(np.sin(x*38)*8)
    elif k in {"gradient_linear_1","gradient_linear_3","hard_surface_gradient","normal_vector_uniform"}:
        value = clip((1.-y)*.5) if k=="gradient_linear_1" else clip(1-abs(y))
    elif "crack" in k or k=="alpha_frost_01":
        value = fissures(x,y,rng,envelope)
        if k=="alpha_frost_01":
            value = np.maximum(value,shapes.stamp("STAR",x,y)*.25)
    elif "scratch" in k or k=="hatched_01":
        value = cuts(x,y,rng,setting("number",46,3,160),setting("size_x",.012,.002,.2),
                     setting("size_y",.22,.02,.55),setting("rotation",0.)*math.tau,
                     setting("rotation_variation",.15))
        if k=="hatched_01" and setting("Perpendicular",1.):
            value = np.maximum(value,value.T)
        value *= envelope
    elif k.startswith(("dots_","ink_splatter")) or k in {"splash","mold","glitter","pebble"}:
        n = setting("number",setting("layer-01_amount",125,2,900),2,900)
        rad = setting("size",.14,.01,.95)*.55
        value = specks(x,y,rng,n,rad,.94,setting("size_random",.86))*envelope
        if "splatter" in k or k=="splash":
            value = np.maximum(value,smooth((.34-r+.08*np.sin(12*x+23*y))/.03))
    elif k in {"brush_maker_paint_roller_grayscale","alpha_fibers_01","alpha_stroke_fingerprint",
               "charcoal_brush","brush_paint_fluid","gouache_paint"} or k.startswith("alpha_stroke"):
        if k=="alpha_stroke_fingerprint":
            runs = np.hypot(x+y*y*.45,y*1.25)
        else:
            runs = y+.04*np.sin(x*3)+.09*grain(x,y,4,rng)
        strands = .5+.5*np.sin(121*runs+4.*np.sin(50*runs))
        weave = grain(x,y,62,rng)
        value = envelope*clip(.15+strands*.9+weave*.78-.43+(.55-r)*.3)
    elif k in {"pencil","anisotropic_pencil","knife_01","pen","shape_inky"}:
        wet = setting("wet_intensity",.24)
        value = clip((.9-np.hypot(x,y*(2.25 if k=="anisotropic_pencil" else 1.)))*5.)
        value *= clip(wet+grain(x,y,97,rng)*1.2+rng.random(x.shape,dtype=np.float32)*.47-.36)
    elif k.startswith("watercolor") or k.startswith("alpha_dirt") or k in {
            "grunge_01","sponge_01","alpha_sandpaper_01"}:
        noise = sum(amount*grain(x,y,n,rng) for n,amount in ((6,.32),(15,.29),(40,.21),(124,.18)))
        if k.startswith("watercolor"):
            d = r+(noise-.5)*.46
            value = smooth((.91-d)/.06)*(.29+.6*noise+.3*np.exp(-((.84-d)*19)**2))
        else:
            value = smooth((noise-.32)*3.2)*rim
            if k in {"alpha_sandpaper_01","sponge_01"}:
                value *= .3+.7*grain(x,y,105,rng)
    elif "welding" in k:
        arcs = np.sin(22*(x+.52*y*y))
        value = smooth((.43-abs(y))*16)*(.27+.73*smooth(.5+arcs))
    elif k in {"fabric_tear","fabric_edge_wear","bandage","tape_gaffer","tape_plastic",
               "leather_strip","custom_ribbon_material","custom_ribbon_grayscale"}:
        rough = .27 if k in {"fabric_tear","fabric_edge_wear"} else .065
        edge = abs(y)+rough*(.75*grain(x,y,13,rng)+.45*grain(x,y,41,rng))
        value = smooth((.62-edge)/.07)*(.84+.16*np.sin(130*x)*np.sin(142*y))
        if k=="bandage":
            value *= 1.-.83*specks(x,y,rng,166,.035)
        if k=="fabric_tear":
            value *= smooth((edge-.24)/.12)
    else:
        raise ValueError("Unknown procedural brush tip")
    if setting("invert",0.)>.5:
        value = (1.-value)*envelope
    result = np.asarray(clip(value),dtype=np.float32)
    if not np.isfinite(result).all() or np.max(result)<.001:
        raise ValueError("This preset produced an empty tip")
    return result
