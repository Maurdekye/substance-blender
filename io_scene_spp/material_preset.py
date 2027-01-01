"""Carry editable fill parameters from local Painter tool presets to the shelf."""
from dataclasses import dataclass
import json
import math

import bpy

from . import effects, finishes, graph, surface


@dataclass
class Fill:
    name: str
    token: str
    config: dict


class Values(dict):
    """A light counterpart of the imported-source property group."""
    fill = False


def number(x,low=0.,high=1.):
    if type(x) not in {float,int} or not math.isfinite(x):
        raise ValueError("Invalid material value")
    return max(low,min(high,float(x)))


def vector(x,size,low=0.,high=1.):
    if not isinstance(x,(list,tuple)) or len(x)<size:
        raise ValueError("Invalid material vector")
    return tuple(number(v,low,high) for v in x[:size])


def validate(record):
    if not isinstance(record,dict):
        raise ValueError("Invalid material")
    channels = record.get("channels")
    if not isinstance(channels,dict):
        raise ValueError("Invalid material channels")
    data = {}
    for key,_,_,default,_ in graph.CHANNEL_INFO:
        if key in channels:
            value = channels[key]
            if isinstance(default,tuple):
                data[key] = vector(value,3)
            else:
                data[key] = number(value,-1. if key=="height" else 0.)
    detail = record.get("detail")
    recipe = None
    if isinstance(detail,dict):
        kind = detail.get("kind")
        if kind not in finishes.FINISHES:
            raise ValueError("Unknown material texture")
        recipe = dict(kind=kind,flags=int(detail["flags"])&sum(surface.FIELDS.values()),
                      accent=vector(detail["accent"],3),scale=vector(detail["scale"],2,-256.,256.),
                      offset=vector(detail["offset"],2,-1024.,1024.),
                      rotation=number(detail["rotation"],-360.,360.))
        for k in ("amplitude","variation","spread","normal","ao","accent_mix"):
            if k in detail:
                recipe[k] = number(detail[k])
        if "center" in detail:
            recipe["center"] = number(detail["center"],-1.)
    if not data and not recipe:
        raise ValueError("No supported material channels")
    return dict(channels=data,detail=recipe)


def read(path,token,action):
    if action.get("projection",0)!=0:
        raise ValueError("Material needs a different projection")
    row = Values()
    enabled = int(action.get("channelTypes",0))
    for src in action.get("sources") or []:
        flags = int(src.get("channelTypes",0))&enabled
        if not flags:
            continue
        if src["_class"]=="DataSourceUniform":
            for key,_,flag,default,_ in graph.CHANNEL_INFO:
                if flags&flag:
                    row[key] = src["color"] if isinstance(default,tuple) else src["color"][0]
        elif src["_class"]=="DataSourceProcedural":
            name,params = effects.settings(src["procedural"])
            if name not in finishes.SOURCE or "surface_recipe" in row:
                raise ValueError("Unsupported material generator")
            effects.fill_values(row,src,enabled)
            surface.record(row,action,src,name,params)
        else:
            raise ValueError("Unsupported material source")
    detail = json.loads(row.pop("surface_recipe","null"))
    return Fill(path.stem,token,validate(dict(channels=row,detail=detail)))


def create(spec):
    """Store only validated constants and the recipe. Never retain source file paths."""
    from .preset_import import name_for
    config = validate(spec.config)
    channels = config["channels"]
    mat = bpy.data.materials.new(name_for(spec.name))
    try:
        mat["spp_fill_id"] = spec.token
        mat["spp_fill_recipe"] = json.dumps(config,separators=(",",":"),allow_nan=False)
        mat.diffuse_color = (*channels.get("color",(.5,.5,.5)),channels.get("alpha",1.))
        mat.roughness = channels.get("rough",.5)
        mat.metallic = channels.get("metal",0.)
        mat.use_fake_user = True
        mat.asset_mark()
        mat.asset_data.description = "Local Painter fill • apply from the Materials shelf"
        return mat
    except Exception:
        bpy.data.materials.remove(mat)
        raise


def assets():
    return (m for m in bpy.data.materials if not m.library and m.asset_data and
            isinstance(m.get("spp_fill_id"),str) and isinstance(m.get("spp_fill_recipe"),str))


def key(mat):
    return "fill:"+str(mat.session_uid)


def lookup(asset):
    for mat in assets():
        if key(mat)==asset:
            return mat
    raise ValueError("Choose the local material again")


def recipe(mat):
    raw = mat.get("spp_fill_recipe")
    if not isinstance(raw,str) or len(raw)>16384:
        raise ValueError("Unexpected local material data")
    try:
        return validate(json.loads(raw))
    except (TypeError,KeyError,ValueError,OverflowError,RecursionError):
        raise ValueError("Import the material again to restore its settings") from None


def entries(query,category,verb):
    if not query and category not in {"ALL","LOCAL"}:
        return []
    cards = []
    for mat in assets():
        label = mat.name.removeprefix("Painter • ")
        if query and query not in (label+" imported material").casefold():
            continue
        asset = key(mat)
        cards.append((label,("fill",asset),("FINISH",asset),False,verb+" "+label+" • local material"))
    return cards


def preview(asset,side=112):
    import numpy as np
    try:
        config = recipe(lookup(asset))
    except ValueError:
        return np.zeros((side,side,4),"f")
    info = config["detail"] or {}
    color = config["channels"]
    return finishes.preview(info.get("kind","POLISH"),side,
        dict(color,accent=info.get("accent",color.get("color",(.5,.5,.5)))))


def configure(layer,config,tiles):
    """Replace the constants and procedural channels. Preserve mask and painted images."""
    channels = config["channels"]
    detail = config["detail"]
    layer.finish = ""
    layer.finish_detail = False
    layer.finish_tile = layer.finish_normal = None
    layer.finish_flags = 0
    for key,_,_,default,_ in graph.CHANNEL_INFO:
        setattr(layer,key,channels.get(key,default))
        keep = getattr(layer,"map_"+key,None) if key!="color" else layer.paint
        setattr(layer,"use_"+key,keep is not None or key in channels)
    if detail:
        surface.set_finish(layer,detail["kind"],detail,tiles)
    if "normal" in channels:
        layer.blend_normal = "RNM"
