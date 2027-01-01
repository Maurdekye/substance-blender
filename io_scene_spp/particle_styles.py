"""Original particle effects and bounded conversion of local tool settings.

Only named numeric controls are used. Referenced particle programs are never
opened, evaluated or downloaded. Effects are solved directly on the surface.
"""
import math

# Counts, nominal diameter, travel, spread, gravity and curl. All lengths
# are in fractions of a texture set's longest side, independent of zoom.
PRESETS = {
    "DRIP": ("Drips",10,.008,.20,.06,1.,.22),
    "WASH": ("Heavy wash",19,.022,.28,.08,1.,.53),
    "OIL": ("Oil trails",7,.013,.35,.07,1.,.27),
    "FIBER": ("Fur strands",34,.0034,.082,.068,.70,.52),
    "SPLAT": ("Ink splatter",32,.010,.112,.018,.24,.12),
    "RAIN": ("Rain",42,.005,.162,.22,1.,.13),
    "DUST": ("Windblown dust",56,.0042,.072,.20,.36,.86),
    "FLOW": ("Runoff",13,.015,.32,.045,1.,.26),
    "POOL": ("Puddles",39,.033,.076,.094,.41,.75),
    "BURN": ("Scorch",39,.023,.085,.04,-.81,.92),
    "CRACK": ("Cracks",5,.0036,.22,.004,.0,.74),
    "WEB": ("Shattered glass",12,.0034,.205,.009,.0,.21),
    "VEIN": ("Veins",4,.006,.164,.006,.0,.91),
    "BOLT": ("Lightning",3,.0037,.27,.002,.0,.82),
    "SPARK": ("Impact",25,.005,.135,.009,.06,.26),
    "GROW": ("Lichen",29,.009,.11,.023,.0,1.55),
    "VINE": ("Fine vines",5,.0034,.19,.007,.0,.68),
    "SCROLL": ("Filigree",6,.0032,.288,.026,.0,.32),
    "BLOOM": ("Diffusion",78,.028,.105,.003,.0,.38),
}
NAMES = {k:v[0] for k,v in PRESETS.items()}
WORLD = {"RAIN","POOL","DUST"}
FORKS = {"CRACK","VEIN","BOLT","VINE","GROW"}
RANGE = dict(count=(1,96),width=(.0001,.09),travel=(.003,1.),
             spread=(0.,.7),gravity=(-3.,3.),turbulence=(0.,4.),flow=(0.,1.),
             wind_x=(-3.,3.),wind_y=(-3.,3.),fade=(0.,1.),softness=(0.,1.),
             speed=(.1,5.),seed=(0,2**30-1))


def clamp(key,x):
    low,high = RANGE[key]
    x = float(x)
    if not math.isfinite(x):
        raise ValueError("Nonfinite particle setting")
    x = min(high,max(low,x))
    return int(round(x)) if key in {"count","seed"} else x


def settings(kind,**changes):
    if not isinstance(kind,str) or kind not in PRESETS:
        raise ValueError("Unknown particle effect")
    _,count,width,travel,spread,gravity,turbulence = PRESETS[kind]
    soft = .72 if kind in {"BURN","BLOOM","DUST","FLOW","WASH","POOL"} else .24
    fade = .22 if kind in {"WASH","POOL","SCROLL","OIL","BLOOM"} else .61 if kind in {"WEB","BOLT","CRACK"} else .85
    data = dict(count=count,width=width,travel=travel,spread=spread,gravity=gravity,
                turbulence=turbulence,wind_x=.75 if kind=="DUST" else 0.,wind_y=0.,
                softness=soft,fade=fade,flow=1.,seed=0,speed=1.)
    for key in data.keys() & changes.keys():
        data[key] = clamp(key,changes[key])
    return dict(kind=kind,**data)


def preset(emitter,brush,tip,flow):
    """Map known receiver families and their saved parameters, ignoring file names."""
    ident = lambda k: emitter.get(k,"").partition("?")[0].rsplit("/",1)[-1].split(".")[0]
    emit,receive = ident("urlEmitter"),ident("urlReceiver")
    if emit not in {"EmitPaint","EmitRain","Single","EmitSingle","ManualRain","EmitManRain"}:
        raise ValueError("Unknown particle emitter")
    controls = {}
    for group in ("tweaksEmitter","tweaksReceiver"):
        for tweak in emitter.get(group) or []:
            key = tweak.get("identifier")
            if isinstance(key,str) and "value" in tweak:
                controls[key] = tweak["value"]
    def number(k,default):
        v = float(controls.get(k,default))
        if not math.isfinite(v):
            raise ValueError("Nonfinite particle control")
        return v

    life = number("ParticleLife",number("LifeMax",1.))
    speed = number("ParticleSpeed",.2)
    turbulence = number("TurbulencePower",0.)
    gravity = number("GravityFactor",1.)
    if receive=="RcvLeak":
        if emit=="EmitRain":
            kind = "DUST" if gravity<.65 or turbulence>=3 else "RAIN"
        elif number("Spread",0)>.4 or number("InheritVelocity",0)>1.:
            kind = "SPLAT"
        elif life<.42:
            kind = "FIBER"
        elif life>2.:
            kind = "OIL"
        elif number("Friction",0.)<.8:
            kind = "WASH"
        else:
            kind = "DRIP"
    elif receive=="RcvRust":
        kind = "POOL" if emit=="EmitRain" else "FLOW"
    elif receive=="RcvFrac":
        kind = "CRACK" if speed>.75 else "VEIN"
    elif receive=="Spiral":
        kind = "SCROLL" if "Rain" in emit else "VINE"
    else:
        kind = {"RcvGlass":"WEB","RcvBurn":"BURN","Lightning":"BOLT",
                "RcvBrush":"BLOOM","RcvLaser":"SPARK","RcvAlgea":"GROW"}.get(receive)
    data = settings(kind)
    # Painter's simulation and this solver have different units. Preserve
    # relative differences within a family and constrain extreme input.
    data["flow"] = flow
    data["width"] = math.sqrt(max(0.,float(brush.get("brushSize",data["width"])))*data["width"])
    if "GravityFactor" in controls:
        data["gravity"] = gravity
    if "FadeSize" in controls and kind!="FIBER":
        data["fade"] = .24*data["fade"]+.76*number("FadeSize",1)
    if "ParticleLife" in controls or "LifeMax" in controls:
        base = {"FIBER":.2,"OIL":4.,"GROW":5.,"VEIN":4.,"CRACK":4.,"FLOW":5.,
                "BLOOM":2.,"WASH":1.5,"POOL":2.,"SPLAT":1.5,"RAIN":.5,
                "VINE":.25,"SCROLL":.25,"WEB":.5}.get(kind,1.)
        data["travel"] *= min(2.6,max(.24,life/base)**.5)
    if "SpawnRateFactor" in controls:
        data["count"] *= (max(0.,number("SpawnRateFactor",1.))*
                          (10. if kind in WORLD else 1.))**.5
    if "SpawnSpread" in controls:
        data["spread"] *= min(3.,max(.08,number("SpawnSpread",.25)/.25)**.5)
    if "TurbulencePower" in controls:
        data["turbulence"] *= .64+.36*math.sqrt(max(0.,turbulence))
    wind = controls.get("GlobalWind")
    if isinstance(wind,(list,tuple)) and len(wind)==3:
        data["wind_x"] += wind[0]
        data["wind_y"] -= wind[2]
        if wind[1]:
            data["gravity"] = -wind[1]
    if "hardness" in tip:
        data["softness"] *= 1.-.9*float(tip["hardness"])
    return settings(**data)
