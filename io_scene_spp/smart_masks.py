"""Save and apply independent, geometry-aware mask stacks."""
from base64 import b64decode, b64encode
from contextlib import contextmanager
import json
from types import SimpleNamespace
import uuid

import bpy
import numpy as np
from bpy.props import StringProperty

from . import (anchors, graph, mask_file, mask_presets as presets, mask_stack,
               mask_tools, patterns, projection)


class SPP_SmartMask(bpy.types.PropertyGroup):
    key: StringProperty(options={"HIDDEN"})
    thumb: StringProperty(options={"HIDDEN"})
    content: StringProperty(options={"HIDDEN"})


def find(scene,key):
    return next((p for p in scene.spp_smart_masks if p.key==key),None)


def read(scene,key):
    if key in presets.STOCK:
        return presets.STOCK[key],b""
    item = find(scene,key)
    if not item:
        raise ValueError("This mask is no longer in the shelf")
    content = item.content
    if len(content)>((mask_file.MAX_FILE+2)//3)*4:
        raise ValueError("This mask exceeds 64 MiB")
    data,planes = mask_file.decode(b64decode(content,validate=True))
    data["name"] = item.name
    return data,planes


def label(scene,name,skip=""):
    name = name.strip()[:64] or "My mask"
    mask_file.label(name)
    used = {p.name.casefold() for p in scene.spp_smart_masks if p.key!=skip}
    used.update(p["name"].casefold() for p in presets.STOCK.values())
    title = name
    n = 1
    while title.casefold() in used:
        n += 1
        title = f"{name} {n}"
    return title


def store(scene,payload,data,planes):
    title = label(scene,data["name"])
    thumb = b64encode(presets.thumb(data,planes)).decode("ascii")
    content = b64encode(payload).decode("ascii")
    items = scene.spp_smart_masks
    p = items.add()
    try:
        p.name = title
        p.key = "user_"+uuid.uuid4().hex
        p.thumb = thumb
        p.content = content
        key = p.key
    except Exception:
        items.remove(len(items)-1)
        raise
    items.move(len(items)-1,0)
    return key


def target(obj,slot):
    co,uv = projection.geometry(obj.data,slot)
    if not len(co):
        raise ValueError("This texture set has no faces")
    co = co[:,:,(0,2,1)].astype(float)
    co[:,:,2] *= -1
    return SimpleNamespace(co=co,uv=uv,mesh=obj.data,slot=slot,mat=obj.data.materials[slot])


def quantize(values):
    # Blender converts non-float image channels with round-half-up in float32.
    return np.floor(np.clip(values,0,1)*np.float32(255)+np.float32(.5)).astype(np.uint8)


def recipe(text):
    if not text:
        return None
    try:
        d = json.loads(text)
        # Some Blender property minima are stored a few ulps below the UI minimum.
        if not isinstance(d,dict):
            return None
        for k,(lo,hi) in mask_file.RANGES.items():
            if k in d and type(d[k]) in (float,int) and lo-1e-7<=d[k]<lo:
                d[k] = lo
        mask_file.recipe(d)
        return d
    except (ValueError,RecursionError,TypeError):
        return None


def capture(obj,layer,name,adapt=True):
    w,h = mask_stack.dimensions(layer)
    if w!=h:
        raise ValueError("Choose a square mask to save a preset")
    if len(layer.masks)>mask_file.MAX_STEPS:
        raise ValueError("Choose a mask with at most 128 steps")
    rows,planes = [],[]
    mesh = None
    used = 0

    def raster(image,text="",alpha=False,link=None):
        nonlocal mesh,used
        if link is not None:
            a = quantize(anchors.value(layer,link,set()))
        else:
            if not image or tuple(image.size)!=(w,h):
                raise ValueError("Make all mask images the same resolution before saving")
            rgba = projection.rgba(image)
            a = quantize(rgba[:,:,:3]@np.array([.2126,.7152,.0722],np.float32))
            if alpha:
                a = np.stack((a,quantize(rgba[:,:,3])),axis=-1)
            del rgba
        d = recipe(text) if adapt and not alpha else None
        if d:
            # A generated image can also be painted on. Never silently discard those strokes.
            try:
                if mesh is None and mask_tools.needs_mesh(d):
                    mesh = target(obj,obj.active_material_index)
                expected = quantize(presets.generate(d,w,mesh))
                if np.array_equal(a,expected):
                    return dict(type="pattern",recipe=d)
            except ValueError:
                pass
        used += a.nbytes
        if used>mask_file.MAX_RAW:
            raise ValueError("Mask images exceed 128 MiB. Save fewer steps or use a smaller mask")
        planes.append(a.tobytes())
        return dict(type="paint",alpha=alpha)

    base = raster(layer.mask,layer.mask_recipe)
    if base["type"]=="paint":
        pixels = np.frombuffer(planes[0],dtype=np.uint8)
        if pixels.min()==pixels.max():
            base = dict(type="solid",value=int(pixels[0])/255)
            used -= len(planes.pop())
    rows.append(dict(name="Base mask",**base))
    for step in layer.masks:
        if step.live:
            entry = dict(type="levels",**{k:getattr(step,k) for k in mask_file.LEVELS})
            entry["gamma"] = max(.01,entry["gamma"])
        elif step.solid:
            entry = dict(type="solid",value=step.value)
        else:
            entry = raster(step.image,step.recipe,step.use_alpha and not step.anchor,
                           step if step.anchor else None)
        rows.append(dict(name=step.name.strip() or "Effect",blend=step.blend,
                         opacity=step.opacity,visible=step.visible,invert=step.invert,**entry))
    data = dict(name=name,side=w,invert=layer.invert,rows=rows)
    return data,planes


def save(obj,layer,scene,name,adapt=True):
    data,planes = capture(obj,layer,label(scene,name),adapt)
    payload = mask_file.encode(data,planes)
    return store(scene,payload,data,b"".join(planes))


def size_for(layer,mat):
    if layer and layer.mask:
        w,h = mask_stack.dimensions(layer)
        if w!=h:
            raise ValueError("Choose a square mask")
        return w
    return int(mat.spp_size)


def image_row(step,ink,src,side,mesh,name):
    if step["type"]=="pattern":
        d = presets.scaled(step["recipe"],src,side)
        values = presets.generate(d,side,mesh)
        image = graph.packed(name,patterns.mask_pixels(values))
        from . import pattern_edit
        record = json.dumps(d)
        image["_spp_tuned"] = pattern_edit.stamp(image,record)
        return dict(image=image,recipe=record)
    if step["type"]=="solid":
        return dict(image=graph.make_image(name,side,step["value"]))
    pixels = presets.resize(ink,side)/np.float32(255)
    rgba = patterns.mask_pixels(pixels[:,:,0])
    if step["alpha"]:
        rgba[:,:,3] = pixels[:,:,1]
    image = graph.packed(name,rgba,alpha=step["alpha"])
    return dict(image=image,use_alpha=step["alpha"])


def prepare(obj,slot,mat,layer,data,planes,replace,created,*,mesh=None,side=None):
    """Prepare all images before editing the target material or changing selection."""
    side = size_for(layer,mat) if side is None else side
    if not 1<=side<=mask_file.MAX_SIDE:
        raise ValueError("Choose a mask up to 4096 px")
    rows = data["rows"]
    fresh = replace or not (layer and layer.mask)
    n = sum(step["type"] in {"paint","pattern"} for step in rows)
    if (n+int(fresh and rows[0]["type"]=="solid"))*side*side>mask_file.MAX_RAW:
        raise ValueError("This mask would create over 128 million pixels. Try a lower resolution")
    if mesh is None and any(s["type"]=="pattern" and mask_tools.needs_mesh(s["recipe"]) for s in rows):
        mesh = target(obj,slot)
    prefix = (layer.name if layer else data["name"])+" • "
    steps = []
    base = None
    empty = fresh or (not layer.masks and not projection.rgba(layer.mask)[:,:,:3].any())
    for i,(step,ink) in enumerate(presets.inputs(data,planes)):
        if not i and fresh:
            base = image_row(step,ink,data["side"],side,mesh,prefix+"Mask")
            created.append(base["image"])
            continue
        if i:
            args = {k:step[k] for k in ("name","visible","opacity","blend","invert")}
            if (i==1 and not empty and step["type"]=="pattern" and step["blend"]=="ADD"
                    and rows[0]["type"]=="solid" and rows[0]["value"]==0):
                args["blend"] = "MULTIPLY"
        else:
            if step["type"]=="solid" and len(rows)>1 and (
                    step["value"]==0 or (not empty and step["value"]==1)):
                continue
            args = dict(name=data["name"],blend="ADD" if empty else "MULTIPLY")
        if step["type"]=="levels":
            args.update(live=True,**{k:step[k] for k in mask_file.LEVELS})
        elif step["type"]=="solid":
            args.update(solid=True,value=step["value"])
        else:
            args.update(image_row(step,ink,data["side"],side,mesh,prefix+step["name"]))
            created.append(args["image"])
        steps.append(args)
    if not fresh and data["invert"]:
        steps.append(dict(name="Invert",live=True,invert=True,blend="MIX"))
    return base,steps,data["invert"] if fresh else layer.invert


@contextmanager
def prepared(ctx,dest,key):
    data,planes = read(ctx.scene,key)
    layer = dest.mat.spp_layers[dest.row] if dest.row>=0 else graph.selected(dest.mat)
    created = []
    try:
        plan = prepare(dest.obj,dest.slot,dest.mat,layer,data,planes,dest.mode=="MASK_REPLACE",created)
        yield data["name"],plan
    except Exception:
        for image in created:
            if not image.users:
                bpy.data.images.remove(image)
        raise


def props(item):
    return {p.identifier:getattr(item,p.identifier) for p in item.bl_rna.properties
            if not p.is_readonly and p.type!="COLLECTION"}


def append(layer,rows):
    for values in rows:
        item = layer.masks.add()
        for name,value in values.items():
            setattr(item,name,value)


def commit(layer,key,plan):
    """Rebuild only this mask. Keep prior image references intact for undo and links."""
    mat = layer.id_data
    old = (layer.mask,layer.mask_recipe,layer.use_mask,layer.invert,layer.mask_index,
           layer.unpacked,[props(item) for item in layer.masks])
    base,steps,invert = plan
    try:
        with mask_stack.editing(layer):
            if base:
                layer.masks.clear()
                if layer.mask and layer.original_index>=0:
                    layer.unpacked = True
                layer.mask = base["image"]
                layer.mask_recipe = base.get("recipe","")
            layer.invert = invert
            layer.use_mask = True
            append(layer,steps)
            layer.mask_index = max(0,len(layer.masks)-1)
    except Exception:
        with mask_stack.editing(layer):
            layer.masks.clear()
            layer.mask,layer.mask_recipe,layer.use_mask,layer.invert,index,layer.unpacked,previous = old
            append(layer,previous)
            layer.mask_index = index
        raise
    layer["_spp_smart"] = key
    return next((i for i in reversed(range(len(layer.masks))) if layer.masks[i].visible),-1)
