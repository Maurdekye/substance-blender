"""Editable selection by one or more swatches in a packed color ID map."""
import numpy as np

from . import graph, mask_stack, mask_tools, projection, thumbs


LIMIT = 32
_CACHE = {}


def swatches(value):
    """A short string of RGB hex codes makes the selection portable across .blend saves."""
    if len(value)>LIMIT*7:
        raise ValueError("Choose up to 32 colors")
    result = []
    for code in value.split():
        if len(code)!=6 or len(result)>=LIMIT:
            raise ValueError("Invalid ID swatch")
        try:
            rgb = tuple(bytes.fromhex(code))
        except ValueError as exc:
            raise ValueError("Invalid ID swatch") from exc
        if len(rgb)!=3:
            raise ValueError("Invalid ID swatch")
        if rgb not in result:
            result.append(rgb)
    return result


def encode(colors):
    if len(colors)>LIMIT:
        raise ValueError("Choose up to 32 colors")
    return " ".join(bytes(rgb).hex().upper() for rgb in colors)


def sample(values,uv):
    uv = np.asarray(uv,np.float64)
    if uv.shape!=(2,) or not np.isfinite(uv).all() or (uv<0).any() or (uv>1).any():
        raise ValueError("Click inside the ID map")
    h,w = values.shape[:2]
    x,y = np.minimum((uv*[w,h]).astype(int),(w-1,h-1))
    px = values[y,x]
    if px[3]<.001 or not np.isfinite(px).all():
        raise ValueError("Pick a color on a visible part of the map")
    return tuple(int(v) for v in np.rint(np.clip(px[:3],0,1)*255))


def distances(image,codes,refresh=False):
    """Reuse the nearest-distance field while scrubbing, limiting the cache to a single map."""
    w,h = image.size
    if min(w,h)<1 or max(w,h)>4096:
        raise ValueError("Choose a Color ID map up to 4096 px per side")
    signature = (image.session_uid,w,h,codes)
    if not refresh and not image.is_dirty and signature in _CACHE:
        return _CACHE[signature]
    _CACHE.clear()
    colors = np.asarray(swatches(codes),np.float32)/255
    data = projection.rgba(image)
    distance = np.empty((h,w),np.float32)
    for row in range(0,h,96):
        block = data[row:row+96,:,:3]
        out = distance[row:row+96]
        out.fill(4.)
        for rgb in colors:
            delta = block-rgb
            np.minimum(out,np.einsum("ijk,ijk->ij",delta,delta),out=out)
    # Normalize RGB Euclidean distance so the entire cube fits into the 0..1 control.
    np.sqrt(distance/3,out=distance)
    alpha = np.rint(np.clip(data[:,:,3]*255,0,255)).astype(np.uint8)
    if not image.is_dirty:
        _CACHE[signature] = distance,alpha
    return distance,alpha


def render(image,codes,size,tolerance=.01,hardness=.85,value=1.,background="BLACK",*,refresh=False):
    w,h = size
    if min(w,h)<1 or max(w,h)>4096:
        raise ValueError("Choose a mask up to 4096 px per side")
    d,valid = distances(image,codes,refresh)
    edge = tolerance*(1-hardness)
    if edge>1e-6:
        amount = np.clip((tolerance-d)/edge,0,1)
        amount *= amount*(3-2*amount)
    else:
        amount = (d<=tolerance+1e-6).astype(np.float32)
    amount *= valid
    amount *= 1/255
    # Match at source size, then downsample the selection, never the ID colors.
    sh,sw = amount.shape
    if (sw,sh)!=(w,h):
        if not (sh%h or sw%w):
            amount = amount.reshape(h,sh//h,w,sw//w).mean(axis=(1,3))
        else:
            x = ((np.arange(w)+.5)*sw/w).astype(int)
            y = ((np.arange(h)+.5)*sh/h).astype(int)
            amount = amount[y[:,None],x]
    out = np.empty((h,w,4),np.float32)
    if background=="TRANSPARENT":
        out[:,:,:3] = value
        out[:,:,3] = amount
    else:
        bg = {"BLACK":0.,"WHITE":1.,"GRAY":.5}[background]
        out[:,:,:3] = (bg+amount*(value-bg))[:,:,None]
        out[:,:,3] = 1
    return out


def update(item,context=None):
    """Change the pixel input in place. The color ID source stays untouched."""
    if not item.id_data.spp_ready or not item.id_image or not item.image or item.image==item.id_image:
        return
    pixels = render(item.id_image,item.id_colors,tuple(item.image.size),
                    item.id_tolerance,item.id_hardness,item.id_value,item.id_background)
    item.image.pixels.foreach_set(pixels.ravel())
    item.image.update()
    thumbs.record(item.image,pixels)
    if context and context.screen:
        for area in context.screen.areas:
            if area.type in {"NODE_EDITOR","IMAGE_EDITOR","VIEW_3D"}:
                area.tag_redraw()


def apply(layer,source,codes,*,edit=False):
    """Apply once on confirmation. Canceling the picker never appends a mask or an effect."""
    mat = layer.id_data
    codes = encode(swatches(codes))
    if edit:
        item = mask_stack.active(layer)
        if not item or item.id_image!=source or not item.image:
            raise ValueError("Select a Color Selection effect")
        _CACHE.clear()
        if item.id_colors!=codes:
            item.id_colors = codes
        else:
            update(item)
        return layer.mask_index
    if not codes:
        raise ValueError("Pick at least one color")
    size = mask_stack.dimensions(layer) if layer.mask else (int(mat.spp_size),)*2
    pixels = render(source,codes,size,refresh=True)
    image = graph.packed(layer.name+" • Color selection",pixels,alpha=True)
    if not layer.mask:
        pixels[:,:,:3] = 0
        pixels[:,:,3] = 1
        base = graph.packed(layer.name+" • Black mask",pixels)
        base["_spp_empty_black"] = True
        layer.mask = base
        layer.use_mask = True
        mode = "MIX"
    else:
        mode = mask_tools.first_blend(layer)
    position = layer.mask_index+1 if mat.spp_target=="EFFECT" else len(layer.masks)
    return mask_stack.insert(layer,dict(name="Color selection",image=image,id_image=source,
                                        id_colors=codes,use_alpha=True,blend=mode),position)
