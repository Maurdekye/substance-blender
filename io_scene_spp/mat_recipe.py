"""Read local smart materials as bounded, declarative layer and mask recipes.

Retain channel values and the controls needed by our generators. Resource labels
are only lookup keys. This reader never opens links or loads executable graphs.
"""

from pathlib import Path
import json

from . import finishes, mask_file, mask_presets as steps, modes, preset_read
from . import smart_fields, smart_recipe as source
from .smart_recipe import clamped, pattern, settings

CHANNELS = {"color":1,"rough":128,"metal":8192,"height":2,"alpha":8,"glow":16,
            "normal":4194304,"ao":8388608}
RGB = {"color","normal","glow"}
ALL = sum(CHANNELS.values())
MAX_BYTES = 1024*1024
MAX_ROWS = 96
MAX_DEPTH = 12
MAX_FIELDS = 160
MAX_STEPS = 512
LABEL = 80


def title(value,default):
    clean = "".join(c for c in str(value or "") if c.isprintable()).strip()
    return clean[:LABEL] or default


def inputs(action):
    """Blender analogues for auxiliary textures and mesh map aliases."""
    found = source.components(action)
    if found:
        return found
    if len(action.get("sources",()))!=1:
        return []
    item = action["sources"][0]
    if item["_class"]=="DataSourceBitmap":
        key = item["bitmap"].get("urlToBitmapRes","")
        kind = {"resourcealias:AmbientOcclusion":"AO","resourcealias:Curvature":"BENDS",
                "resourcealias:Thickness":"THICKNESS"}.get(key)
        if kind:
            return [pattern(dict(smart_fields.INPUTS)[kind],kind,1.,"ADD")]
        return []
    if item["_class"]=="DataSourceUniform":
        return [steps.row("Value","solid",value=clamped(item["color"][0]))]
    if item["_class"]!="DataSourceProcedural":
        return []
    proc = item["procedural"]
    key,v = settings(proc)
    uv = action.get("uvTransformation") or {}
    sx,sy = uv.get("scaleFactors",uv.get("scale",(1.,1.)))
    tx,ty = uv.get("translation",(0.,0.))
    turn = clamped(uv.get("rotation",0.),-1000,1000)
    flip = bool(v("invert"))
    if key=="auto_stitcher":
        return [pattern("Stitches","STITCH",1.,"ADD",x=6/max(.01,v("stitch_length",default=.07)),
                        radius=2.+36*v("stitch_size",default=.2),
                        width=3*v("stitch_width",default=.2),invert=flip)]
    if key=="mg_uv_border_distance":
        return [pattern("UV border","BORDER",1.,"ADD",radius=64*v("distance","position",default=.2),
                        contrast=v("contrast"),invert=not flip)]
    if key in {"mg_dust","mg_grease","mg_driping_rust","mg_dripping_rust"}:
        rust = "rust" in key
        result = [pattern("Dust" if key=="mg_dust" else "Recesses",
                          "FACING_Y" if key=="mg_dust" else "CAVITY",1.,"ADD",radius=2.5)]
        amount = v("occlusion_amount",default=.38)
        if amount:
            result.append(pattern("Occlusion","AO",amount,"SCREEN",invert=True))
        amount = v("drips_intensity","noise_opacity",default=.52)
        if amount:
            result.append(source.texture(proc,amount,"OVERLAY",kind="DRIPS" if rust else "GRUNGE"))
        result.append(source.grade("Levels",v("level","rust_spreading",default=.5),
                                   v("contrast","rust_contrast"),flip))
        return result
    if key=="mg_position":
        field = source.direction(v,False)
        field["opacity"] = 1.
        return [field,source.grade("Levels",v("global_balance",default=.5),
                                   v("global_contrast"),v("global_invert"))]
    if key=="light":
        angle = v("vertical_angle")
        return [pattern("Light direction","FACING_Y" if abs(angle)>.5 else "FACING_Z",
                        1.,"ADD",invert=(angle>0)!=flip,contrast=v("highlight_glossiness")*.6)]
    if key in {"mg_edge_select","mg_edge_wear","mg_edge_damages","mg_fiber_glass_edge_wear"}:
        return [pattern("Raised edges","CONVEX",1.,"ADD",radius=4.,invert=flip)]
    if key=="maskeditor":
        old = source.editor("mg_mask_editor",v,source.inputs(proc))
        return old or [pattern("All edges","BENDS",1.,"ADD",radius=3.)]
    kind = {"tile_generator":"TILES","circles":"DOTS","hexa":"DOTS","hexagon":"DOTS",
            "gradient_linear_2":"GRADIENT","pattern":"TILES","weave_2":"WEAVE",
            "ratio_stripes":"STRIPES","ratio_checker_1":"CHECKER"}.get(key)
    if kind:
        result = pattern(kind.title(),kind,1.,"ADD",x=sx*v("number_x",default=8),
                         y=sy*v("number_y",default=8),angle=turn+v("angle"),
                         width=v("size",default=.5),invert=flip)
    elif key.startswith(("gaussian_","perlin_","moisture_","marble_","veins","cell","bnw_",
                         "crease","crystal","weave_","anisotropic_","white_noise","wood_",
                         "directionnal_","rock_concrete_","cap")):
        result = source.texture(proc,1.,"ADD",sx=sx,sy=sy,angle=turn)
    else:
        return []
    recipe = result["recipe"]
    recipe.update(offset_x=clamped(tx,-1000,1000),offset_y=clamped(ty,-1000,1000))
    if action.get("projection")==2 and recipe["kind"] in smart_fields.WRAP:
        recipe["tri_blend"] = clamped(action.get("sideHardness",.5))
    return [result]


def mask(stack,name,initial,notes):
    if not stack:
        return None
    try:
        data,skipped = source.translate(stack,name,inputs,solid=True)
    except ValueError as exc:
        if "No supported mask generators" not in str(exc):
            raise
        if stack.get("items"):
            notes.add("Mask uses its initial value")
        data = steps.preset(name)
        data["rows"][0].update(value=float(bool(initial)),
                               name="White mask" if initial else "Black mask")
        return data
    if skipped:
        notes.add("Mask approximation")
    return data


def channels(flags):
    return (k for k,bit in CHANNELS.items() if flags&bit)


def paint(value,field):
    if field in RGB:
        if len(value)<3:
            raise ValueError("Incomplete color")
        return tuple(clamped(c) for c in value[:3])
    return clamped(value[0],-1. if field=="height" else 0.)


def blend(action,notes):
    result = {}
    for entry in action.get("perChannelBlending",()):
        code = entry.get("blendingMode",25)
        for field in channels(entry["channelTypes"]):
            mode = modes.layer_mode(field,code)
            if field=="normal" and code in {1,2,26}:
                mode = "RNM"
            elif field=="height" and code==2:
                mode = "MIX" if "subStack" in action else "ADD"
            elif code not in modes.LAYER:
                mode = {0:"MIX",1:"MIX",6:"DARKEN",7:"ADD",23:"OVERLAY",31:"LIGHTEN"}.get(code,"MIX")
                notes.add("Estimated blend")
            result[field] = [mode,clamped(entry.get("opacity",1.))]
    return result


def finish(proc,action,flags,values):
    """Retain exposed material parameters, using independent local tiles."""
    key,v = settings(proc)
    kind = finishes.SOURCE.get(key)
    if not kind:
        for word,preset in (("leather","HIDE"),("fabric","CANVAS"),("steel","METAL"),
                            ("iron","METAL"),("rust","OXIDE"),("plastic","RUBBER"),
                            ("skin","SUEDE"),("wood","TIMBER"),("marble","MARBLE"),
                            ("macro_hull","METAL")):
            if word in key:
                kind = preset
                break
    if not kind:
        return None
    dyes = []
    if key=="fabric_generator":
        custom = source.inputs(proc).get("custom_color",{})
        pattern_name,inks = settings(custom.get("procedural") or {})
        if pattern_name in {"pattern_woodland","pattern_ucp"}:
            colors = [inks.get("color_0"+str(i)) for i in range(1,5)]
            dyes = [finishes.linear(paint(t,"color")) for t in colors if isinstance(t,(tuple,list))]
            if len(dyes)>=3:
                kind = "WOODLAND" if pattern_name=="pattern_woodland" else "DIGITAL"
                if len(dyes)==3:
                    dyes.insert(2,dyes[2])
            else:
                dyes = []
    spec = finishes.FINISHES[kind]
    swatch = next((v[t] for t in ("uniform_color","base_color","basecolor","color","fabric_color",
                                   "leather_color","metal_color","wood_color","rust_color","plastic_color")
                   if isinstance(v.get(t),(tuple,list)) and len(v[t])>=3),None)
    if flags&1:
        values["color"] = finishes.linear(paint(swatch,"color") if swatch else spec.color)
    if flags&128:
        values["rough"] = clamped(v("roughness","roughness_value","base_roughness",
                                    "fabric_roughness","metal_roughness",default=spec.rough))
    if flags&8192:
        values["metal"] = clamped(v("metallic","metallic_value","metal_metallic",default=spec.metallic))
    uv = action.get("uvTransformation") or {}
    accent = next((v[t] for t in ("weft_color","color_2","rust_color","hand_tipped_color","color2")
                   if isinstance(v.get(t),(tuple,list)) and len(v[t])>=3),None)
    if dyes and flags&1:
        values["color"] = dyes[0]
    return dict(kind=kind,dyes=dyes[1:3],
                accent=dyes[-1] if dyes else finishes.linear(paint(accent,"color") if accent else spec.accent),
                flags=flags&(1|128|2|4194304|8388608),
                scale=list(uv.get("scaleFactors",(1.,1.)))[:2],
                offset=list(uv.get("translation",(0.,0.)))[:2],
                rotation=uv.get("rotation",0.),amplitude=clamped(v("height_range",default=spec.range)),
                normal=clamped(v("normal_intensity",default=.55)),spread=spec.spread,
                variation=spec.variation,ao=clamped(v("ambientocclusion_intensity",default=.25)))


def surface_action(action,config,notes):
    enabled = int(action.get("channelTypes",ALL))&ALL
    values = config["values"]
    fields = config["fields"]
    mixes = blend(action,notes)
    for item in action.get("sources",()):
        flags = int(item.get("channelTypes",0))&enabled
        if not flags:
            continue
        kind = item["_class"]
        if kind=="DataSourceUniform":
            for field in channels(flags):
                values[field] = paint(item["color"],field)
            continue
        if kind=="DataSourceProcedural":
            proc = item["procedural"]
            area = finish(proc,action,flags,values) if flags&(flags-1) else None
            if area:
                config["detail"] = area
                notes.add("Local material tile")
                if action.get("projection"):
                    notes.add("Tile mapped in UV")
                continue
        rows = inputs(dict(action,sources=[item]))
        if not rows:
            notes.add("Unresolved source")
            continue
        rows[0]["blend"] = "ADD"
        data = steps.preset("Surface",*rows)
        for field in channels(flags):
            if field=="normal":
                notes.add("Normal input omitted")
                continue
            mode,opacity = mixes.get(field,("MIX",1.))
            fields.append([field,mode,opacity*clamped(item.get("opacity",1.)),data])
        notes.add("Generated channel image")


def tone(row,act,notes):
    levels = source.tone(act)
    for key in channels(act.get("channelTypes",ALL)):
        match = next((t for t in reversed(row["fields"]) if t[0]==key),None)
        if match:
            # RGB and scalar inputs can share their earlier steps.
            data = match[3]
            match[3] = dict(data,rows=data["rows"]+[levels])
        elif key in row["values"]:
            def apply(x):
                t = clamped((x-levels["black"])/max(1e-5,levels["white"]-levels["black"]))
                return levels["floor"]+(levels["ceiling"]-levels["floor"])*t**(1./levels["gamma"])
            value = row["values"][key]
            row["values"][key] = tuple(map(apply,value)) if key in RGB else apply(value)
        elif key=="color":
            notes.add("Levels filter omitted")


def actions(stack):
    for act in (stack or {}).get("items",()):
        if not act.get("enabled",True):
            continue
        if act["_class"]=="DataActionGroup":
            yield from actions(act.get("subStack"))
        else:
            yield act


def layer(item,depth):
    notes = set()
    folder = item["_class"]=="DataLayerGroup"
    name = title(item.get("label"),"Folder" if folder else "Fill")
    row = dict(name=name,depth=depth,folder=folder,enabled=bool(item.get("enabled",True)),
               mask_on=bool(item.get("maskEnabled",True)),blend=blend(item,notes),
               mask=mask(item.get("maskActions"),name,item.get("maskInitial",0),notes),
               values={},fields=[],detail=None,adjust=None)
    for act in actions(item.get("actions")):
        kind = act["_class"]
        if kind=="DataActionFill" and not folder:
            surface_action(act,row,notes)
        elif kind=="DataActionFilterProcedural":
            key,v = settings(act.get("procedural") or {})
            if key in {"hsl","hsl_perceptive","contrast_luminosity"} and act.get("channelTypes",ALL)&1:
                row["adjust"] = [clamped(v("hue",default=.5)),clamped(v("saturation",default=.5))*2,
                                 clamped(v("luminosity","lightness",default=.5))*2]
                notes.add("Hue adjustment")
            elif key in {"sharpen","contrast_luminosity"} and row["fields"]:
                step = source.grade("Contrast",.5,.25*v("intensity","contrast",default=1.))
                for field in row["fields"]:
                    if act.get("channelTypes",ALL)&CHANNELS[field[0]]:
                        field[3] = dict(field[3],rows=field[3]["rows"]+[step])
                notes.add("Contrast approximation")
            else:
                notes.add("Filter omitted")
        elif kind=="DataActionFilterLevels":
            tone(row,act,notes)
        else:
            notes.add("Action omitted")
    if not folder and not (row["values"] or row["fields"] or row["detail"]):
        if row["adjust"]:
            row["folder"] = True  # empty group can adjust lower layers
        else:
            notes.add("No supported fill")
            row["enabled"] = False
    row["note"] = " • ".join(sorted(notes))
    return row


def translate(group):
    rows = []
    def add(node,depth):
        if len(rows)>=MAX_ROWS or depth>MAX_DEPTH:
            raise ValueError("Too many layers or nested folders")
        if node.get("_class") not in {"DataLayerGroup","DataLayerColor"}:
            raise ValueError("Unknown smart material layer")
        rows.append(layer(node,depth))
        for child in reversed((node.get("subStack") or {}).get("items",())):
            add(child,depth+1)
    if group.get("_class")!="DataLayerGroup":
        raise ValueError("A smart material needs a root folder")
    add(group,0)
    return rows


def check(value):
    if not value:
        raise ValueError("Invalid smart material data")


def valid_mode(key,name):
    if key=="normal":
        return name in {"MIX","RNM"}
    return name in {*modes.LAYER.values(),"ADD","DARKEN","OVERLAY","LIGHTEN"}


def validate(rows):
    """Apply the same limits to newly read records and recipes stored in a .blend."""
    check(type(rows) is list and 2<=len(rows)<=MAX_ROWS)
    count = images = 0
    previous = None
    for row in rows:
        check(type(row) is dict and set(row)=={"name","depth","folder","enabled","mask_on",
             "blend","mask","values","fields","detail","adjust","note"})
        mask_file.label(row["name"])
        check(type(row["note"]) is str and len(row["note"])<=512)
        check(all(type(row[k]) is bool for k in ("folder","enabled","mask_on")))
        depth = row["depth"]
        check(type(depth) is int and 0<=depth<=MAX_DEPTH)
        if previous is None:
            check(depth==0 and row["folder"])
        else:
            check(1<=depth<=previous["depth"]+int(previous["folder"]))
        previous = row
        if row["mask"] is not None:
            check(mask_file.validate(row["mask"])==0)
            count += len(row["mask"]["rows"])
        values = row["values"]
        check(type(values) is dict and type(row["blend"]) is dict)
        check(values.keys()<=CHANNELS.keys() and row["blend"].keys()<=CHANNELS.keys())
        for key,val in values.items():
            if key in RGB:
                check(isinstance(val,(list,tuple)) and len(val)==3)
                for c in val:
                    mask_file.number(c)
            else:
                mask_file.number(val,-1. if key=="height" else 0.)
        for key,(mode,amount) in row["blend"].items():
            check(valid_mode(key,mode))
            mask_file.number(amount)
        check(type(row["fields"]) is list)
        for key,mode,amount,data in row["fields"]:
            check(key in CHANNELS and key!="normal" and valid_mode(key,mode))
            mask_file.number(amount)
            check(mask_file.validate(data)==0)
            count += len(data["rows"])
            images += 1
        check(images<=MAX_FIELDS and count<=MAX_STEPS)
        detail = row["detail"]
        if detail is not None:
            check(type(detail) is dict and detail["kind"] in finishes.FINISHES)
            check(set(detail)=={"kind","accent","dyes","flags","scale","offset","rotation",
                                "amplitude","normal","spread","variation","ao"})
            check(type(detail["flags"]) is int and not detail["flags"]&~(1|128|2|4194304|8388608))
            for k,n,lo,hi in (("scale",2,-2048,2048),("offset",2,-2048,2048),("accent",3,0,1)):
                check(isinstance(detail[k],(list,tuple)) and len(detail[k])==n)
                for x in detail[k]:
                    mask_file.number(x,lo,hi)
            mask_file.number(detail["rotation"],-3600,3600)
            check(type(detail["dyes"]) is list and len(detail["dyes"]) in {0,2})
            for ink in detail["dyes"]:
                check(isinstance(ink,(tuple,list)) and len(ink)==3)
                for c in ink:
                    mask_file.number(c)
            for k in ("amplitude","normal","spread","variation","ao"):
                mask_file.number(detail[k])
        if row["adjust"] is not None:
            check(type(row["adjust"]) is list and len(row["adjust"])==3)
            for x in row["adjust"]:
                mask_file.number(x,0,2)
    if not any(r["values"] or r["fields"] or r["detail"] or r["adjust"] for r in rows):
        raise ValueError("No usable surface channels in this material")
    return rows


def encode(rows):
    validate(rows)
    raw = json.dumps(rows,ensure_ascii=False,allow_nan=False,separators=(",",":"))
    check(len(raw.encode("utf-8"))<=MAX_BYTES)
    return raw


def decode(raw):
    try:
        check(type(raw) is str and len(raw.encode("utf-8"))<=MAX_BYTES)
        return validate(json.loads(raw))
    except (AttributeError,KeyError,IndexError,TypeError,ValueError,OverflowError,RecursionError):
        raise ValueError("Reimport this smart material to restore its settings") from None


def read(path):
    path = Path(path)
    if path.suffix.lower()!=".spsm" or not path.is_file():
        raise ValueError("Choose a local .spsm file")
    with preset_read.open_project(path) as archive:
        doc,token = preset_read.document(archive,archive.group(archive.root),"DataLayersPreset")
    rows = translate(doc["layerGroup"])
    return rows,encode(rows),token
