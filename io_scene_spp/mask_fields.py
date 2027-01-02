"""Recover inputs to common world-space mask generators without executing graphs."""
import re
import struct

import numpy as np

from . import graph, images, mask_projection, patterns


GENERATORS = {"3d_linear_gradient":"position","mg_curvature":"curvature",
              "mg_ambient_occlusion":"ambient_occlusion"}


INPUTS = {"ambient_occlusion":1,"curvature":2,"world_space_normals":3,"position":4,"thickness":5}
COMPOSITE = {"mg_mask_editor","mg_mask_builder","mg_dirt","mg_metal_edge_wear","mg_dripping_rust"}


def collect(library,row,act):
    """Pack only a generator's explicitly referenced project-local bitmap."""
    for src in act.get("sources",[]):
        proc = src.get("procedural") or {}
        name = proc.get("urlToSbsRes","").split("?")[0].split("/")[-1]
        if name in COMPOSITE:
            slots = set(INPUTS)
        elif name in GENERATORS:
            slots = {GENERATORS[name]}
        else:
            continue
        for entry in proc.get("sourcesInputs",()):
            inputs = entry.get("inputs") or [entry.get("input") or {}]
            slot = next((item.get("identifier") for item in inputs if item.get("identifier") in slots),None)
            if not slot:
                continue
            bitmap = (entry.get("source") or {}).get("bitmap") or {}
            match = re.search(r"[?&]version=([a-f0-9]{40}(?:\.image)?)(?:&|$)",bitmap.get("urlToBitmapRes",""))
            if not match:
                continue
            key = match[1]
            tag = ("generator",key)
            if tag not in library.loaded:
                library.loaded[tag] = None
                try:
                    blob = images.read(library.archive,library.resources,key)
                    meta,_ = images.properties(blob)
                    cap = library.cap
                    library.cost += min(cap,meta["width"])*min(cap,meta["height"])
                    if library.cost>160_000_000:
                        raise ValueError("Bitmap import budget reached")
                    rgba = images.decode(blob,cap)
                    library.loaded[tag] = graph.packed("Source • "+slot.replace("_"," ").title(),rgba)
                    del rgba
                except (ValueError,KeyError,struct.error,RuntimeError,IndexError,ImportError) as exc:
                    library.report.write(f"\nSkipped {slot} input: {str(exc)[:120]}")
            if library.loaded[tag]:
                item = row.inputs.add()
                item.role = "Generator"
                item.name = slot
                item.action_uid = str(act.get("uid"))
                item.image = library.loaded[tag]
                item.projection = 6
                slots.remove(slot)
            if not slots:
                break


def recipe(row,act,src):
    from . import effects
    if src.get("_class")!="DataSourceProcedural":
        return
    name,v = effects.settings(src["procedural"])
    if name not in GENERATORS:
        return
    index = next((i for i,ref in enumerate(row.inputs) if ref.role=="Generator"
                  and ref.name==GENERATORS[name] and ref.action_uid==str(act.get("uid"))),-1)
    if name=="3d_linear_gradient":
        if "point_1_world" not in v or "point_2_world" not in v:
            return
        return dict(kind="WORLD",index=index,first=v["point_1_world"],second=v["point_2_world"],
                    invert=bool(v.get("invert",0)),balance=v.get("Position",.5),contrast=v.get("contrast",0))
    if index<0:
        return
    result = dict(index=index,invert=bool(v.get("global_invert",0)),balance=v.get("global_balance",.5),
                  contrast=v.get("global_contrast",0),blur=v.get("global_blur",0)/256)
    if name=="mg_ambient_occlusion":
        return dict(result,kind="OCCLUSION",reverse=bool(v.get("ao_invert",0)),
                    local_blur=v.get("ao_blur",0)/256,local_balance=v.get("ao_balance",.5),
                    local_contrast=v.get("ao_contrast",0))
    names = ("sharp","fine","soft","medium","large","big","huge")
    return dict(result,kind="CURVATURE",reverse=bool(v.get("curvature_invert",0)),
                mode=v.get("curvature_mode",1),weights=[v.get("curvature_"+n,0) for n in names],
                local_balance=.5+v.get("curvature_brightness",0),local_contrast=v.get("curvature_contrast",0))


def gradient(settings,positions):
    first = np.asarray(settings["first"],np.float32)
    delta = np.asarray(settings["second"],np.float32)-first
    length = max(float(delta@delta),1.e-8)
    field = np.empty(positions.shape[:2],np.float32)
    for start in range(0,len(field),128):
        chunk = positions[start:start+128]-first
        field[start:start+128] = (chunk@delta)/length
    np.nan_to_num(field,copy=False)
    return field


def curvature(data,values,size):
    # A multiscale approximation of convex/concave coverage.
    mode = data["mode"]
    field = np.zeros_like(values)
    radii = (0.,.5,1.,2.,4.,8.,16.)
    for weight,radius in zip(data["weights"],radii):
        if weight:
            edge = patterns.blur(values,min(96.,radius*size/256))-.5
            layer = np.abs(edge) if mode==0 else edge if mode==1 else -edge
            field += np.clip(2.*layer,0.,1.)*weight
    return field


def evaluate(row,target,size,data):
    from . import mesh_maps
    i = data["index"]
    image = row.inputs[i].image if 0<=i<len(row.inputs) else None
    pixels = mesh_maps.resized(image,size) if image else None
    if data["kind"]=="WORLD":
        positions = (pixels[:,:,:3] if pixels is not None else
                     mask_projection.position_field(target,size)*.5+.5)
        field = gradient(data,positions)
    else:
        if pixels is None:
            raise ValueError("Missing generator input")
        raw = pixels[:,:,0]
        if data["kind"]=="CURVATURE":
            field = curvature(data,raw,size)
        else:
            field = patterns.blur(raw,min(96.,max(0.,data["local_blur"]*size)))
        field = patterns.levels(field,data["local_balance"],data["local_contrast"])
        if data["reverse"]:
            field = 1-field
        field = patterns.blur(field,min(96.,max(0.,data["blur"]*size)))
    field = patterns.levels(field,data["balance"],data["contrast"])
    return 1-field if data["invert"] else field


def bevel(base,distance,smoothing):
    """Estimate a signed distance along the normal to a half-gray contour."""
    if not distance or min(base.shape)<2 or base.min()==base.max():
        return base.copy()
    size = len(base)
    radius = min(128.,max(0.,smoothing*size/256.))
    soft = patterns.blur(base,radius)
    width = np.clip(distance*size*.1,-128.,128.)
    reach = max(1.,abs(width))
    # A local distance estimate keeps thin details without allocating a
    # second full position field or evaluating a graph at runtime.
    result = np.empty_like(soft)
    for start in range(0,size,192):
        stop = min(size,start+192)
        lo,hi = max(0,start-1),min(size,stop+1)
        dy,dx = np.gradient(soft[lo:hi])
        step = np.maximum(np.hypot(dx,dy),min(.015,.45/reach))
        edge = (soft[lo:hi]-.5)/step
        part = np.clip(.5+(edge+width*.5)/max(.8,abs(width)),0.,1.)
        result[start:stop] = part[start-lo:stop-lo]
    return result



def composite(row,act):
    """Record a portable stack and indices into this layer's packed input list."""
    from . import smart_recipe
    try:
        parts = smart_recipe.components(act)
    except (AttributeError,KeyError,ValueError,TypeError,IndexError,OverflowError):
        return
    if not parts:
        return
    parts[0]["blend"] = "MIX"
    uid = str(act.get("uid"))
    sources = {ref.name:i for i,ref in enumerate(row.inputs)
               if ref.role=="Generator" and ref.action_uid==uid and ref.name in INPUTS and ref.image}
    return {"steps":parts,"sources":sources}


def generated(row,target,size,data,collect=None):
    """Keep each action's map bindings separate, even when a set has several bakes."""
    from copy import copy
    from . import mask_presets, mask_file
    local = copy(target)
    local.smart_maps = {}
    local.smart_sources = {INPUTS[k]:row.inputs[i].image for k,i in data["sources"].items()
                           if k in INPUTS and 0<=i<len(row.inputs)}
    layers = mask_presets.preset("Generator",*data["steps"])
    mask_file.validate(layers)
    return mask_presets.evaluate(layers,b"",size,local,collect=collect)
