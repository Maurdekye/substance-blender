"""Translate inert Painter mask data to portable, editable Blender mask steps.

Only numerical controls and a bounded list of graph names are used. Embedded
programs, file paths and remote URLs are never evaluated.
"""

import math
from pathlib import Path
from zlib import crc32

from . import mask_file, mask_presets as steps, preset_read, smart_fields


def clamped(x,lo=0.,hi=1.):
    if type(x) not in (int,float,bool) or not math.isfinite(x):
        raise ValueError("Invalid mask parameter")
    return min(hi,max(lo,float(x)))


class Controls(dict):
    """Look up both the older and newer spellings of the same control."""
    def __call__(self,*names,default=0.):
        for k in names:
            if k in self:
                return clamped(self[k],-1000000,1000000)
        return default


def settings(proc):
    name = proc.get("urlToSbsRes","").partition("?")[0].rsplit("/",1)[-1].lower()
    values = Controls((v["identifier"].lower(),v["value"])
                      for v in proc.get("tweaks",()) if "value" in v)
    return name,values


def inputs(proc):
    result = {}
    for entry in proc.get("sourcesInputs",()):
        source = entry.get("source") or {}
        for inp in entry.get("inputs") or [entry.get("input") or {}]:
            result[inp.get("identifier","").lower()] = source
    return result


def texture_kind(name):
    if "bnw_spot" in name:
        return "MOTTLE"
    if "fiber" in name or "hair" in name:
        return "FIBERS"
    if "grunge" in name and "scratch" in name:
        return "SCUFFS"
    if any(k in name for k in ("scratch","streak")):
        return "SCRATCHES"
    if any(k in name for k in ("drip","leak","drain")):
        return "DRIPS"
    if any(k in name for k in ("splash","spot","splatter","speckle","dust_sp")):
        return "SPOTS"
    if "crumple" in name or "crease" in name or "fold" in name:
        return "FOLDS"
    if "weave" in name or "fabric" in name:
        return "WEAVE"
    if any(k in name for k in ("cloud","perlin","fractal","noise")):
        return "NOISE"
    return "GRUNGE"


def scale(value):
    return clamped(abs(value),.01,2048.)


def pattern(name,kind,amount,blend,*,x=1.,y=None,angle=0.,radius=.1,width=.5,seed=0,
            balance=.5,contrast=0.,invert=False):
    return steps.pattern(name,kind,scale(x),scale(x if y is None else y),
                         blend=blend,opacity=clamped(amount),radius=clamped(radius,.1,256.),
                         angle=clamped(angle,-1000,1000),width=clamped(width,.01,1.),
                         seed=int(seed)&0x7fffffff,balance=clamped(balance),
                         contrast=clamped(contrast,-1.,1.),invert_source=bool(invert))


def texture(proc,amount=1.,blend="OVERLAY",*,sx=1.,sy=None,angle=0.,invert=False,
            contrast=0.,brightness=0.,name="Texture",seed=0,kind=None):
    url,t = settings(proc)
    kind = kind or texture_kind(url)
    if name in {"Texture","Secondary texture"}:
        name = dict(smart_fields.TEXTURES).get(kind,kind.title())
    factor = {"GRUNGE":7,"SCRATCHES":18,"DRIPS":7,"SPOTS":22,"NOISE":5,
              "WEAVE":48,"FOLDS":5,"SCUFFS":17,"FIBERS":14,"MOTTLE":12}[kind]
    seed = int(t("$randomseed"))+crc32(url.encode("utf-8"))+seed
    amount = clamped(amount*t("opacity",default=1.))
    level = t("balance","histogram_position","position",default=.5)
    detail = t("contrast","histogram_contrast","historgram_contrast")
    return pattern(name,kind,amount,blend,x=sx*factor,y=(sx if sy is None else sy)*factor,
                   angle=angle,radius=3,width=t("width","scratch_width",default=.5),seed=seed,
                   balance=level+brightness*.5,contrast=detail+contrast,
                   invert=bool(t("invert"))!=bool(invert))


def grade(name,balance,contrast,invert=False):
    # Preserve negative contrast and translated endpoints by mapping both
    # the black/white inputs and the resulting output range.
    balance = clamped(balance)
    width = max(.001,1.-clamped(contrast,-1.,1.))
    center = 1.-balance
    left,right = center-width*.5,center+width*.5
    black,white = clamped(left),clamped(right)
    row = steps.levels(black,white,1.,clamped((white-left)/width))
    row.update(name=name,floor=clamped((black-left)/width),invert=bool(invert))
    return row


def blend(code):
    return {0:"MIX",1:"SCREEN",2:"SUBTRACT",3:"MULTIPLY",4:"OVERLAY",5:"SOFT_LIGHT",
            6:"DARKEN",7:"LIGHTEN"}.get(int(code),"OVERLAY")


def curvature(v,opacity,operation):
    mode = int(v("curvature_mode",default=1.))
    kind = {0:"BENDS",1:"CONVEX",2:"CAVITY",3:"BENDS",4:"CAVITY"}.get(mode,"CONVEX")
    names = ("sharp","fine","soft","medium","large","big","huge")
    weights = [max(0.,v("curvature_"+n)) for n in names]
    radius = sum(w*r for w,r in zip(weights,(.15,1.,2.,4.,8.,16.,32.)))/max(sum(weights),.01)
    return pattern({"CONVEX":"Raised edges","CAVITY":"Recesses","BENDS":"All edges"}[kind],
                   kind,opacity,operation,radius=radius+4*v("global_blur"),
                   contrast=v("curvature_contrast","curv_contrast"),
                   balance=.5+v("curvature_brightness","curv_lum")*.5,
                   invert=v("curvature_invert","invert_invert"))


def direction(v,world):
    if world:
        prefix,l = "ws","object_space_direction"
        invert,level,contrast = v("ws_invert"),v("ws_balance","world_balance",default=.5),v("ws_contrast")
    else:
        prefix,l = "position","gradient_direction"
        invert,level,contrast = v("position_invert","grad_invert"),v("position_balance","gradient_direction_balance",default=.5),v("position_contrast","grad_contrast")
    old = {"X":"right_to_left","Y":"top_to_bottom","Z":"front_to_back"}
    new = {"X":"rightleft","Y":"topbottom","Z":"frontback"}
    def key(axis):
        return v(prefix+"_direction_"+new[axis]+"_opacity",l+"_"+old[axis],default=float(axis=="Y"))
    axis = max("YXZ",key=key)
    invert = bool(invert)!=bool(v(prefix+"_direction_"+new[axis]+"_invert",l+"_"+old[axis]+"_invert"))
    return pattern("World direction" if world else "Position gradient",
                   "FACING_"+axis if world else axis,v(prefix+"_opacity","ws" if world else "position_gradient"),
                   blend(v(prefix+"_blendmode","ws_blend" if world else "grad_blend",default=1)),
                   radius=v("ws_blur")*4 if world else .1,
                   balance=level,contrast=contrast,invert=invert)


def editor(name,v,sources):
    rows = []
    amount = v("ao_opacity","ao",default=float(name=="mg_ambient_occlusion"))
    if amount:
        rows.append(pattern("Ambient occlusion","AO",amount,blend(v("ao_blendmode","ao_blend_mode",default=1)),
                            radius=4*(v("ao_blur")+v("global_blur")),balance=v("ao_balance",default=.5),
                            contrast=v("ao_contrast"),invert=v("ao_invert","invert_ao")))
    amount = v("curvature_opacity","curv",default=float(name=="mg_curvature"))
    if amount:
        rows.append(curvature(v,amount,blend(v("curvature_blendmode","curv_blend_mode",default=1))))
    for world in (True,False):
        step = direction(v,world)
        if step["opacity"]:
            rows.append(step)
    amount = v("thickness_opacity","thick")
    if amount:
        rows.append(pattern("Thickness","THICKNESS",amount,"MULTIPLY",radius=4*v("thick_blur","thickness_blur"),
                            invert=v("thickness_invert","thick_invert"),
                            contrast=v("thickness_contrast","thickness_thick_contrast")))
    for i,(key,short) in enumerate((("texture","tex"),("texture2","tex2"))):
        amount = v(key+"_opacity",short)
        if not amount:
            continue
        source = sources.get(key) or sources.get("texture_sec" if i else "texture_1") or {}
        proc = source.get("procedural") or {}
        rows.append(texture(proc,amount,blend(v(key+"_blendmode",short+"_blend_mode",default=4.)),
                            sx=v(key+"_scale","tex2_scale" if i else "scale_tex",default=1),
                            invert=v(key+"_invert","invert_tex_sec" if i else "invert_tex","texutre_invert"),
                            contrast=v(key+"_contrast",short+"_contrast"),
                            brightness=v(key+"_brightness",short+"_lum"),
                            name="Secondary texture" if i else "Texture",seed=i*149))
        flag = "tex2_trip" if i else "tex1_trip"
        if v(key+"_triplanar",flag):
            rows[-1]["recipe"]["tri_blend"] = clamped(v(key+"_triplanar_contrast",flag+"_control",default=.5))
    return rows


def builder(v,sources):
    rows = []
    if v("ao"):
        rows.append(pattern("Occlusion","AO",abs(v("ao")),"SCREEN",radius=1.2,
                            balance=v("ao_range",default=.5),contrast=v("ao_contrast"),
                            invert=(v("ao")>0)!=bool(v("ao_invert"))))
    for side,kind,title in (("convex","CONVEX","Raised edges"),("concave","CAVITY","Recesses")):
        k = "curvature_"+side
        if v("curvature") and v(k+"_range"):
            rows.append(pattern(title,kind,abs(v("curvature")),"SCREEN",radius=1+v("curvature_smoothness")*4,
                                balance=v(k+"_range"),contrast=v(k+"_contrast"),invert=v(k+"_invert")))
    if v("top_down_gradient"):
        rows.append(pattern("Vertical fade","Y",abs(v("top_down_gradient")),"MULTIPLY",
                            balance=v("gradient_range",default=.5),contrast=v("gradient_contrast"),
                            invert=v("gradient_invert")))
    if v("world_space_normal"):
        for side,axis,flip in (("top","Y",False),("bottom","Y",True),("left","X",True),
                               ("right","X",False),("front","Z",False),("back","Z",True)):
            opacity = v("world_space_normal_"+side+"_intensity")*v("world_space_normal")
            if opacity>0:
                rows.append(pattern(side.title()+" light","FACING_"+axis,opacity,"SCREEN",invert=flip))
    if v("grunge"):
        proc = (sources.get("grunge") or {}).get("procedural") or {}
        rows.append(texture(proc,abs(v("grunge")),sx=v("grunge_scale",default=3.),name="Grunge",
                            seed=int(v("$randomseed")),invert=v("grunge_invert")))
    if v("scratches"):
        rows.append(texture({},v("scratches"),"SCREEN",sx=2*v("scratches_scale",default=.5),
                            name="Scratches",kind="SCRATCHES"))
    if v("scatter"):
        rows.append(texture({},v("scatter"),"SCREEN",sx=v("scatter_scale",default=20)/20,
                            name="Scattered spots",kind="SPOTS"))
    return rows


def generator(proc):
    name,v = settings(proc)
    sources = inputs(proc)
    level,contrast,flip = v("global_balance","level",default=.5),v("global_contrast","contrast"),v("global_invert","invert")
    if name in {"mg_mask_editor","mg_curvature","mg_ambient_occlusion"}:
        rows = editor(name,v,sources)
    elif name=="mg_mask_builder":
        rows = builder(v,sources)
    elif name=="mg_metal_edge_wear":
        rows = [pattern("Raised edges","CONVEX",v("curvature_weight",default=1.),"ADD",
                        radius=1.+4*v("edges_smoothness"))]
        if v("ambient_occlusion_masking"):
            rows.append(pattern("Occlusion","AO",v("ambient_occlusion_masking"),"MULTIPLY"))
        if v("grunge_amount"):
            rows.append(texture({},v("grunge_amount"),sx=v("grunge_scale",default=4),
                                name="Grunge",seed=int(v("$randomseed"))))
        level,contrast = v("wear_level",default=.5),v("wear_contrast")
    elif name in {"mg_dirt","mg_dripping_rust"}:
        rows = [pattern("Occluded areas","AO",1.,"ADD",radius=2.,invert=True)]
        if v("edges_masking"):
            rows.append(pattern("Protect edges","CONVEX",v("edges_masking"),"MULTIPLY",radius=2.,invert=True))
        rows.append(texture({},v("grunge_amount",default=.78),"SCREEN",sx=v("grunge_scale",default=3.),
                            name="Dirt",seed=int(v("$randomseed"))))
        if name=="mg_dripping_rust":
            rows.append(texture({},.68,"SCREEN",name="Rust streaks",kind="DRIPS"))
        level,contrast = v("dirt_level",default=.5),v("dirt_contrast")
    else:
        return []
    if v("use_triplanar"):
        for step in rows:
            recipe = step.get("recipe",{})
            if recipe.get("kind") in smart_fields.WRAP:
                recipe["tri_blend"] = clamped(v("triplanar_blending_contrast",default=.5))
    if rows and (level!=.5 or contrast or flip):
        rows.append(grade("Global levels",level,contrast,flip))
    return rows


def components(action):
    """Translate a single procedural fill and retain per-source UV controls."""
    sources = action.get("sources",())
    if len(sources)!=1 or sources[0].get("_class")!="DataSourceProcedural":
        return []
    proc = sources[0].get("procedural") or {}
    name,v = settings(proc)
    result = generator(proc)
    if result:
        return result
    if not name.startswith(("grunge_","ratio_","dirt_","noise_","clouds_","crumple","fabric_","fractal_")):
        return []
    uv = action.get("uvTransformation") or {}
    sx,sy = uv.get("scaleFactors",uv.get("scale",(1.,1.)))
    ox,oy = uv.get("translation",(0.,0.))
    kind = texture_kind(name)
    result = texture(proc,sx=clamped(sx,-2048,2048),sy=clamped(sy,-2048,2048),
                     angle=uv.get("rotation",0.),name=kind.title())
    result["recipe"].update(offset_x=clamped(ox,-1000,1000),offset_y=clamped(oy,-1000,1000))
    if action.get("projection")==2 and kind in smart_fields.WRAP:
        result["recipe"]["tri_blend"] = clamped(action.get("sideHardness",.5))
    return [result]


def tone(action):
    levels = action["levels"]
    def sample(key,default):
        return clamped(levels.get(key,(default,))[0],.01 if key=="gamma" else 0.,20. if key=="gamma" else 1.)
    result = steps.levels(sample("inputMinimum",0),sample("inputMaximum",1),
                          sample("gamma",1),sample("outputMaximum",1))
    result["floor"] = sample("outputMinimum",0)
    return result


def translate(stack,title,extract=components,*,solid=False):
    rows = []
    skipped = set()
    actions = stack.get("items",())
    if len(actions)>128:
        raise ValueError("Too many mask actions")
    for act in actions:
        if not act.get("enabled",True):
            continue
        kind = act["_class"]
        mode = next(iter(act.get("perChannelBlending",())),{})
        opacity = clamped(mode.get("opacity",1.))
        if kind=="DataActionGroup":
            if (act.get("subStack") or {}).get("items"):
                skipped.add("mesh-specific strokes")
            continue
        if kind=="DataActionFilterLevels":
            rows.append(tone(act))
            continue
        if kind=="DataActionFilterProcedural":
            name,t = settings(act["procedural"])
            if name=="sharpen":
                # A tone change improves edge contrast but cannot sharpen a
                # raster convolution. Keep the approximation editable.
                part = grade("Edge contrast",.5,min(.45,t("intensity",default=1.)*.16))
                part["opacity"] = opacity
                rows.append(part)
                skipped.add("sharpen filter")
            elif name=="blur" and rows and rows[-1]["type"]=="pattern":
                d = rows[-1]["recipe"]
                if d["kind"] in smart_fields.MESH:
                    d["radius"] = max(d["radius"],clamped(t("intensity",default=1.)*4,.1,256))
                else:
                    skipped.add("blur filter")
            else:
                skipped.add("filter")
            continue
        if kind!="DataActionFill":
            skipped.add("action")
            continue
        sub = extract(act)
        if not sub:
            skipped.add("fill")
            continue
        code = mode.get("blendingMode",2)
        if rows:
            sub[0]["blend"] = {2:"MULTIPLY",4:"MULTIPLY",7:"ADD",10:"SUBTRACT",11:"SOFT_LIGHT",
                               14:"OVERLAY",25:"MIX",29:"MULTIPLY",31:"LIGHTEN"}.get(code,"MIX")
        else:
            sub[0]["blend"] = "ADD"
        sub[0]["opacity"] *= opacity
        if act.get("projection",0) not in {0,6}:
            skipped.add("triplanar placement" if act.get("projection")==2 else "projection")
        rows.extend(sub)
    if not any(step["type"] in ({"solid","pattern"} if solid else {"pattern"}) for step in rows):
        raise ValueError("No supported mask generators in this preset")
    data = steps.preset(title,*rows)
    mask_file.validate(data)
    return data,sorted(skipped)


def read(path):
    """Persist only translated steps, without a path back to the archive."""
    path = Path(path)
    if path.suffix.lower()!=".spmsk" or not path.is_file():
        raise ValueError("Choose a local .spmsk file")
    with preset_read.open_project(path) as archive:
        doc,token = preset_read.document(archive,archive.group(archive.root),"DataSmartMask")
    data,skipped = translate(doc["actionsStack"],path.stem.strip()[:64] or "Mask")
    return mask_file.encode(data,b""),data,token,skipped
