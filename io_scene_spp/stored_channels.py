"""Recover a paintable copy when one unsupported input owns an entire saved channel."""

from . import project


def isolated(data):
    """Find sole contributors. Never put a composite on a layer in a mixed stack."""
    if len(data["stacks"])!=1 or len(data.get("uvTiles",()))>1:
        return {}
    contributors = {}
    candidates = {}
    stack = data["stacks"][0]["stack"]
    parents = []
    for depth,layer in project.walk(stack["items"]):
        del parents[depth:]
        parents.append(layer)
        if any(not p.get("enabled",True) for p in parents):
            continue
        uid = str(layer.get("uid",""))
        if not uid:
            return {}
        safe = all(not r.get("maskActions") and not r.get("enabledMeshList")
                   and r.get("enabledMeshDefault",True) and not r.get("enabledUVTileList")
                   and r.get("enabledUVTileDefault",True) and not r.get("perChannelBlending")
                   for r in parents)
        kind = {}
        blocks = 0
        for _,action in project.walk(project.direct_actions(layer)):
            if not action.get("enabled",True):
                continue
            name = action["_class"]
            if name in {"DataActionGroup","DataActionAnchor"}:
                continue
            bits = action.get("channelTypes",-1)
            if name=="DataActionFill":
                for source in action.get("sources",()):
                    flags = bits & source.get("channelTypes",-1)
                    label = {"DataSourceVectorial":"vector","DataSourceProcedural":"material"}.get(source["_class"])
                    contributors[uid] = contributors.get(uid,0)|flags
                    if label:
                        kind[label] = kind.get(label,0)|flags
                    else:
                        blocks |= flags
            elif name=="DataActionPaint":
                brush = action.get("brush") or {}
                emitter = brush.get("stampsEmitter") or {}
                flags = 0
                for source in action.get("sourceColor",()):
                    flags |= bits & source.get("channelTypes",-1)
                contributors[uid] = contributors.get(uid,0)|flags
                if emitter.get("_class")=="DataEmitterPhysics":
                    kind["particle"] = kind.get("particle",0)|flags
                else:
                    blocks |= flags
            else:
                # A levels operation on a single layer can be part of that
                # layer's saved output. A folder filter affects all its inputs.
                if name=="DataActionFilterLevels" and "subStack" not in layer:
                    continue
                contributors[uid] = contributors.get(uid,0)|bits
                blocks |= bits
        if safe and len(kind)==1 and "subStack" not in layer:
            label,flags = next(iter(kind.items()))
            candidates[uid] = label,flags & ~blocks
    # Only eight channels enter the mixer. Work on those bits even when the
    # source action stores "all channels" in a 128-bit integer.
    supported = 1|2|8|16|128|8192|4194304|8388608
    multiple = any_input = 0
    for flags in contributors.values():
        multiple |= any_input & flags
        any_input |= flags
    return {key:(label,flags & supported & ~multiple) for key,(label,flags) in candidates.items()
            if flags & supported & ~multiple}


def mark(rows,data):
    candidates = isolated(data)
    for row in rows:
        if entry:=candidates.get(row.get("source_uid")):
            row["saved_kind"],row["saved_flags"] = entry


def apply(mat,row,layer,size,notes):
    """Only fill missing procedural inputs. A physics path is not a particle simulation."""
    if ("saved_flags" not in row or layer.folder or layer.mask or layer.geometry or layer.adjust
            or layer.finish_tile or layer.coverage or layer.opacity!=1):
        return
    from . import graph, projection
    label = row["saved_kind"]
    if label!="particle" and layer.paint:
        return
    saved = []
    for key,name,flag,*_ in graph.CHANNEL_INFO:
        if not row["saved_flags"] & flag:
            continue
        if label!="particle" and getattr(layer,"use_"+key):
            continue
        image = graph.get_image(mat,flag)
        if not image:
            continue
        # A separate image gives the brush a writable target and preserves
        # the original channel for comparison. Never upscale a small cache.
        width,height = image.size
        if max(width,height)>size:
            import numpy as np
            w,h = max(1,round(width*size/max(width,height))),max(1,round(height*size/max(width,height)))
            pixels = projection.rgba(image)
            values = np.empty((h,w,4),np.float32)
            x = (np.arange(w,dtype=np.float32)+.5)/w
            for y in range(0,h,64):
                top = min(h,y+64)
                v = (np.arange(y,top,dtype=np.float32)+.5)/h
                coords = np.stack(np.meshgrid(x,v),axis=2).reshape(-1,2)
                values[y:top] = projection.sample(pixels,coords).reshape(top-y,w,4)
            del pixels
        else:
            values = projection.rgba(image)
        values[:,:,3] = 1.
        canvas = graph.packed(layer.name+" • Saved "+name,values,color=key in {"color","glow"},
                              alpha=key=="color",floating=image.is_float)
        canvas["spp_saved_source"] = label
        if key=="color":
            layer.paint = canvas
        else:
            setattr(layer,"map_"+key,canvas)
            setattr(layer,"cover_"+key,None)
            if key=="normal":
                layer.blend_normal = "MIX"
        setattr(layer,"use_"+key,True)
        saved.append(name)
    if saved:
        layer.visible = row.enabled
        notes[:] = [s for s in notes if s not in {"No supported source","No paint hits","Color effects omitted"}]
        notes.insert(0,"Saved "+label+" pixels • "+", ".join(saved))
