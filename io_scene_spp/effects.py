"""Translate common Painter inputs to editable values and local mask operations."""
import json
import numpy as np
from . import replay, library, patterns, modes, mask_projection, mask_fields, projection


def settings(proc):
    name=proc.get("urlToSbsRes","").split("?")[0].split("/")[-1]
    values={t["identifier"]:t.get("value") for t in proc.get("tweaks",[])}
    return name,values


def fill_values(row,source,channels):
    """Use exposed numeric values where possible. No compiled material graphs run."""
    name,values=settings(source["procedural"])
    channels &= int(source.get("channelTypes",channels))
    for key,suffix,flag in (("color","color",1),("rough","roughness",128),("metal","metallic",8192)):
        if not channels & flag or not values.get("channel_"+("basecolor" if flag==1 else suffix),1):
            continue
        if key=="metal" and name in {"metal_brushed","metal_polished"}:
            row[key] = 1.
            row.fill = True
        for prefix in ("fabric","leather","rubber_raw","plastic","warp","base","metal"):
            v=values.get(prefix+"_"+suffix)
            if key=="color" and isinstance(v,(list,tuple)) and len(v)>=3:
                # These procedural material swatches behave like sRGB in the
                # sampled files. Uniform fill values are already linear.
                row[key]=[c/12.92 if c<=.04045 else ((c+.055)/1.055)**2.4 for c in v[:3]]
            elif key!="color" and isinstance(v,(float,int)):
                row[key]=float(v)
            else:
                continue
            row.fill=True
            row["material_hint"]=name[:80]
            break


def generator(act,src):
    name,v=settings(src["procedural"])
    uv=act.get("uvTransformation") or {}
    x,y=uv.get('scaleFactors',(1,1))
    width=.5
    kind=None
    if name=="mg_uv_border_distance":
        kind="BORDER"
        width=max(.001,v.get("position",.1)*v.get("distance",.1))
    elif name=="auto_stitcher":
        kind="STITCH"
        x=48/max(.25,v.get("stitch_length",.5))
        width=max(.003,.012*v.get('stitch_size',.5))
    elif name=="mg_fiber_glass_edge_wear":
        kind="WEAR"
        width=.018*v.get("Wear_Level",.5)
    elif name=="mg_position":
        kind=max(("Y","X","Z"),key=lambda axis:v.get("position_direction_"+
                 {"X":"rightleft","Y":"topbottom","Z":"frontback"}[axis]+"_opacity",0))
    elif name in ("ratio_checker_1","checker_1"):
        kind="CHECKER"
    elif name=="circles":
        kind="DOTS"
        x,y=x*v.get("tile",8),y*v.get("tile",8)
        width=v.get("Balance",.5)
    elif name=="tile_generator":
        kind="TILES"
        x,y=x*v.get("Number_X",8),y*v.get("Number_Y",8)
        width=v.get("Size",.8)
    elif name=="star_five_branch":
        kind="STAR"
        width=v.get("scale",1)
    elif name=="ratio_stripes":
        kind="STRIPES"
        x*=v.get("Stripes",8)
        width=v.get("Width",.5)
    elif name in ("gradient_linear_1","gradient_linear_2"):
        kind="GRADIENT"
    elif name=="shape_gradient":
        kind="RADIAL"
    elif name=="gradient_weave_angle":
        kind="WEAVE"
        x,y=x*12,y*12
    elif name.startswith(("cloth_fold","creases","ratio_creased")):
        kind="FOLDS"
        x,y=x*6,y*3
    elif name.startswith(("ratio_directional","ratio_anisotropic","ratio_messy_fibers")):
        kind="NOISE"
        x,y=x*64,y*3
    elif name.startswith(("3D_perlin_noise","ratio_clouds","ratio_grunge","grunge_")):
        kind="NOISE"
        x,y=x*8,y*8
    if kind is None:
        return
    return {"kind":kind,"scale":[min(8192,max(.001,z)) for z in (x,y)],
            "angle":uv.get("rotation",0),"offset":uv.get("translation",(0,0)),
            "width":width,"seed":v.get("$randomseed",0),
            "balance":v.get("global_balance",v.get('histogram_position',.5)),
            "contrast":v.get("global_contrast",v.get("histogram_contrast",0)),
            "invert":bool(v.get("invert",v.get("global_invert",False)))}


def height_generator(action,source):
    """Use exposed values for scalar source outputs. No external graph runs."""
    name,v = settings(source["procedural"])
    if name not in {"white_noise_custom","concrete_smooth"}:
        return generator(action,source)
    uv = action.get("uvTransformation") or action.get("uvTransformation0") or {}
    concrete = name=="concrete_smooth"
    return dict(kind="CONCRETE" if concrete else "WHITE",
                scale=uv.get("scaleFactors") or uv.get("scale") or (1.,1.),
                offset=uv.get("translation",(0.,0.)),angle=uv.get("rotation",0.),
                width=v.get("height_range" if concrete else "range",1.),
                center=v.get("height_position" if concrete else "position",.5),
                out_low=v.get("leveloutlow",0.),out_high=v.get("levelouthigh",1.),
                seed=v.get("$randomseed",0),balance=.5,contrast=0.,invert=bool(v.get("invert",0)))


def filter_settings(act):
    name,v=settings(act.get("procedural") or {})
    kind={"blur":"BLUR","invert":"INVERT","contrast_luminosity":"LEVELS",
          "mask_outline":"OUTLINE","highpass":"HIGHPASS"}.get(name)
    if not kind:
        return
    return {"kind":kind,"radius":(v.get("width",.01) if kind=="OUTLINE" else
                                  v.get("intensity",1)/256),
            "balance":.5+v.get("Luminosity",0),"contrast":v.get("Contrast",0)}


def adjustment(source):
    levels = source.get("levels") or {}
    return [levels.get(name,[default])[0] for name,default in
            (("inputMinimum",0),("inputMaximum",1),("gamma",1),("outputMinimum",0),("outputMaximum",1))]


def remap(value,data):
    lo,hi,gamma,low,high = data
    normalized = np.clip((value-lo)/max(.00001,hi-lo),0,1)
    return low+(high-low)*np.power(normalized,1/max(.01,gamma))


def projected_mask(row,act,src):
    proj = act.get("projection",0)
    if proj not in {0,1,4}:
        return
    if src.get("_class")=="DataSourceUniform":
        if proj or act.get("uvSamplingWrap")==0:
            return mask_projection.settings(act,"UNIFORM",value=src["color"][0])
    if src.get("_class")=="DataSourceBitmap" and proj in (1,4):
        for i,ref in enumerate(row.inputs):
            if ref.role=="Mask" and ref.action_uid==str(act.get("uid")):
                return mask_projection.settings(act,"IMAGE",index=i,opacity=ref.opacity)
    if src.get("_class")!="DataSourceProcedural":
        return
    name,v = settings(src["procedural"])
    if name=="shape":
        return mask_projection.settings(act,"ROUND",hardness=v.get("hardness",.5),invert=v.get("invert",0))
    if name=="tile_generator" and (proj or v.get("Pattern_Type")==9):
        return mask_projection.settings(act,"TILE",tiles=(v.get("Number_X",8),v.get("Number_Y",8)),
            width=v.get("Size",1)*v.get("Scale",1),style=v.get("Pattern_Type",0),
            bevel=v.get("Pattern_Specific",0),variation=v.get("Scale_Variation",0),
            seed=v.get("$randomseed",0),invert=v.get("invert",0))
    if name=="gradient_linear_1" and proj==1:
        return mask_projection.settings(act,"GRADIENT",invert=v.get("invert",0))


def mask_actions(stack,group=None,opacity=1.,mode=0):
    """Retain the blend of each recorded paint group, including its opacity."""
    for item in (stack or {}).get("items",[]):
        if not item.get("enabled",True):
            continue
        if item["_class"]=="DataActionGroup":
            rule=next(iter(item.get("perChannelBlending") or []),{})
            code=rule.get("blendingMode",0)
            value=float(np.clip(rule.get("opacity",1),0,1))
            yield from mask_actions(item["subStack"],item,opacity*value,
                                    mode if code in (0,1,25) else code)
        else:
            yield item,group,opacity,mode


def record_mask(row,stack):
    # Interleave paint and effects in file order. Keep stroke records once,
    # also usable by the independent Recover marks operator.
    commands=[]
    boundaries=[]
    plan=[]
    previous=None
    for act,group,opacity,group_mode in mask_actions(stack):
        cls=act["_class"]
        kind="missing"
        data=None
        if cls in {"DataActionDecal","DataActionPaint","DataActionEraser"}:
            instruction=replay.commands({"items":[act]},True)
            if instruction:
                commands.extend(instruction)
                label={"DataActionPaint":"Paint","DataActionEraser":"Eraser","DataActionDecal":"Polygon fill"}[cls]
                # Alpha and blend belong to the completed group. Splitting
                # overlapping dabs would multiply the opacity a second time.
                extend=bool(plan and plan[-1][0]=="stroke" and previous is group)
                if extend and (opacity!=1 or group_mode):
                    boundaries[-1]=(len(commands),"Paint group")
                else:
                    boundaries.append((len(commands),label))
                if extend:
                    plan[-1][1]=len(commands)
                else:
                    plan.append(["stroke",len(commands),opacity,group_mode])
                previous=group
            elif act.get("strokes") or act.get("strokes3D") or act.get("hits"):
                plan.append(["missing",None,1,0])
            continue
        if cls=="DataActionFill":
            src=next(iter(act.get("sources") or []),{})
            placement=projected_mask(row,act,src)
            if placement:
                kind,data="projection",placement
            elif field:=mask_fields.recipe(row,act,src):
                kind,data="field",field
            elif src.get("_class")=="DataSourceBitmap":
                data=next((i for i,ref in enumerate(row.inputs) if ref.role=="Mask"
                          and ref.action_uid==str(act.get("uid")) and ref.projection in (0,4,7)),None)
                if data is not None:
                    kind="image"
            elif src.get("_class")=="DataSourceProcedural":
                data=generator(act,src)
                if data:
                    kind="pattern"
                    for inp in src["procedural"].get("sourcesInputs",[]):
                        ref=(inp.get("source") or {}).get("reference") or {}
                        if ref.get("source") and (inp.get("input") or {}).get("identifier")=="position":
                            data["anchor"]=str(ref["source"][0])
                elif sub:=mask_fields.composite(row,act):
                    kind,data="smart",sub
            elif src.get("_class")=="DataSourceReference":
                ref=src.get("reference") or {}
                if ref.get("source"):
                    kind,data="reference",str(ref["source"][0])
                    levels=adjustment(src)
                    if levels!=[0,1,1,0,1]:
                        data={"source":data,"levels":levels}
            elif src.get("_class")=="DataSourceUniform":
                kind,data="uniform",src["color"][0]
        elif cls=="DataActionFilterProcedural":
            data=filter_settings(act)
            if data:
                kind="filter"
            else:
                name,v=settings(act.get("procedural") or {})
                if name=="bevel" and v.get("bevel_mode",0)==0:
                    kind,data="bevel",[v.get("distance",0.),v.get("smoothing",0.)]
        elif cls=="DataActionFilterLevels":
            kind,data="levels",adjustment(act)
        elif cls=="DataActionAnchor":
            kind,data="anchor",str(act["uid"])
            row["has_anchor"]=True
        blend=next(iter(act.get("perChannelBlending") or []),{})
        mode=blend.get("blendingMode",0)
        if kind=="smart" and mode==2 and not row.initial and not plan:
            # A first generator using the common default must be visible on black.
            mode=0
        plan.append([kind,data,blend.get("opacity",1),mode])
    encode=lambda v:json.dumps(v,separators=(",",":")) if v else ""
    row.mask_ops=encode(commands)
    row.mask_breaks=encode(boundaries)
    row.mask_plan=encode(plan)


def capture_anchors(rows,target,size):
    target.anchors={}
    # Source layers lie below their consumers. Freeze the value at the anchor
    # action, before processing any effects placed above it on the same mask.
    for row in reversed(list(rows)):
        if row.get("has_anchor"):
            render_mask(row,target,size,[])


def render_mask(row,target,size,notes,capture=None,instructions=None):
    base=np.full((size,size),float(row.initial),np.float32)
    commands=json.loads(row.mask_ops or "[]")
    plan=instructions if instructions is not None else json.loads(row.mask_plan or "[]")
    if not plan and commands:
        plan=[["stroke",len(commands),1,0]]
    start=0
    under=None
    applied=False
    for kind,data,opacity,mode in plan:
        original=data.copy() if capture and isinstance(data,dict) else data
        if kind=="anchor":
            if (len(target.anchors)+1)*size*size<=32_000_000:
                target.anchors[data]=base.copy()
            continue
        if kind=="reference":
            uid=data["source"] if isinstance(data,dict) else data
            if uid not in target.anchors:
                notes.append("Missing anchor")
                continue
            value=target.anchors[uid]
            if isinstance(data,dict):
                value=remap(value,data["levels"])
            notes.append("Anchor snapshot")
        elif kind=="projection":
            image=None
            if data["kind"]=="IMAGE":
                if data["index"]>=len(row.inputs) or not row.inputs[data["index"]].image:
                    notes.append("Mask image omitted")
                    continue
                image=projection.rgba(row.inputs[data["index"]].image)
            value=mask_projection.projected(data,target,size,base,image=image)
            notes.append("Projected mask approximation")
        elif kind=="bevel":
            value=mask_fields.bevel(base,*data)
            notes.append("Bevel approximation")
        elif kind=="smart":
            separate=capture and not applied and not row.initial and opacity==1 and mode in (0,1,25)
            def collect(step,d,pixels):
                capture("component",(step,d),pixels,step["opacity"],step["blend"])
            value=mask_fields.generated(row,target,size,data,collect=collect if separate else None)
            notes.append("Editable generator approximation" if not applied and not row.initial and opacity==1
                         and mode in (0,1,25) else "Combined generator approximation")
        elif kind=="field":
            try:
                value=mask_fields.evaluate(row,target,size,data)
            except ValueError:
                notes.append("Generator map omitted")
                continue
            notes.append("Mesh generator approximation")
        elif kind=="levels":
            value=remap(base,data)
            notes.append("Levels approximation")
        elif kind=="under":
            # Only needed if the artist separates the group's paint actions.
            under=base.copy()
            continue
        elif kind in {"stroke","erase"}:
            erase=kind=="erase"
            selected=commands[start:data]
            if erase:
                if under is None:
                    raise ValueError("Missing lower mask for this eraser")
                selected=[[cmd[0],(1.,1.,1.),*cmd[2:]] for cmd in selected]
            separate=(erase or bool(capture) or mode not in (0,1,25) or opacity!=1
                      or any(cmd[1] is None for cmd in selected))
            px=replay.replay(target,selected,size,row.initial,
                             None if separate else base,row.inputs,stroke_only=separate)
            start=data
            if px is None:
                continue
            if separate:
                if erase:
                    px[:,:,:3]=under[:,:,None]
                if capture:
                    capture("stroke",original,px,opacity,mode)
                if mode not in (0,1,25):
                    notes.append("Approximate paint group blend")
                color=modes.values(modes.MASK.get(mode,"MIX"),base,px[:,:,0])
                base+=np.clip(opacity,0,1)*px[:,:,3]*(color-base)
                np.clip(base,0,1,out=base)
                applied=True
                continue
            value=px[:,:,0]
        elif kind=="uniform":
            value=data
        elif kind=="image" and data<len(row.inputs) and row.inputs[data].image:
            ref=row.inputs[data]
            if ref.projection:
                value=library.project_pixels(ref,target,size,True)[:,:,0].copy()
                notes.append("Approximate projection")
            else:
                value=library.map_pixels(ref,size,True)[:,:,0].copy()
        elif kind=="pattern":
            inv,balance,contrast=(data.pop(k) for k in ("invert","balance","contrast"))
            ref=data.pop("anchor",None)
            if ref in target.anchors:
                raw=target.anchors[ref]
                notes.append("Anchor snapshot")
            else:
                raw=patterns.pattern(size=size,target=target,**data)
                if ref:
                    notes.append("Missing anchor")
            value=patterns.levels(raw,balance,contrast)
            if inv:
                value=1-value
            notes.append("Generator approximation")
        elif kind=="filter":
            data["radius"]*=size
            value=patterns.filtered(base,**data)
            notes.append("Filter approximation")
        else:
            notes.append("Mask input omitted")
            continue
        if capture and not (kind=="smart" and separate):
            capture(kind,original,value,opacity,mode)
        # Mode numbers are not publicly specified. Use conservative equivalents
        # for common mask combinations and flag them in the layer notes.
        if mode not in (0,1,25):
            notes.append("Approximate mask blend")
            value=modes.values(modes.MASK.get(mode,"MIX"),base,value)
        base+=np.clip(opacity,0,1)*(value-base)
        np.clip(base,0,1,out=base)
        applied=True
    if not applied:
        notes.append("Initial mask only" if plan else "Blank source mask")
    return patterns.mask_pixels(np.clip(base,0,1))
