"""Apply a fill to one editable content, material coverage or mask image."""
from dataclasses import dataclass

import bpy
import numpy as np

from . import graph, modes, projection, region_gpu, region_raster, targets, workspace


@dataclass
class Target:
    owner: object
    prop: str
    node: str
    image: object
    label: str
    gray: bool
    alpha: bool

    def size(self,mat):
        w,h = self.image.size if self.image else (int(mat.spp_size),)*2
        if not 1<=w<=4096 or not 1<=h<=4096:
            raise ValueError("Use a fill target up to 4096 px per side")
        return w,h


def resolve(ctx,mat):
    """A uniform material or folder gets a paintable mask on the first successful fill."""
    paint = ctx.scene.spp_paint
    if paint.quick and paint.material==mat and mat.spp_quick_mask:
        return Target(mat,"spp_quick_mask","SPP quick mask",mat.spp_quick_mask,"Quick mask",True,False)
    layer = graph.selected(mat)
    if not layer:
        return Target(None,"paint","",None,"New paint layer",False,True)
    image,suffix,gray = targets.current(mat)
    part = mat.spp_target
    owner = layer
    key = mat.spp_layer_channel
    title = dict((k,title) for k,title,*_ in graph.CHANNEL_INFO)[key]
    if part=="EFFECT":
        if not image:
            raise ValueError("Select the base mask or a paint effect")
        owner = layer.masks[layer.mask_index]
        prop,label = "image","Mask paint"
    elif part=="MASK" or not image:
        prop,suffix,gray,image = "mask","mask",True,layer.mask
        label = "Mask" if image else "New mask"
    elif part=="STROKES":
        prop,label = "coverage","Material strokes"
    elif part=="CHANNEL":
        prop,label = "cover_"+key,title+" strokes"
    else:
        prop,label = ("paint" if key=="color" else "map_"+key),title
    alpha = prop=="paint" or (prop=="image" and owner.use_alpha)
    return Target(owner,prop,f"SPP {mat.spp_index} "+suffix,image,label,gray,alpha)


def brush(ctx):
    from .interface import brush_prop
    return brush_prop(ctx,"color") or ctx.tool_settings.image_paint.unified_paint_settings


def ink(ctx,settings,target,reverse):
    if target.gray:
        shade = 1.-settings.value if reverse else settings.value
        return (shade,)*3,False
    owner = brush(ctx)
    return tuple(owner.secondary_color if reverse and not target.alpha else owner.color),reverse and target.alpha


def tint(mode,a,b):
    """HSV substitutions without a per-pixel Python loop. The ink is a constant RGB."""
    from colorsys import rgb_to_hsv
    h,s,v = rgb_to_hsv(*b)
    high = np.max(a,axis=1,keepdims=True)
    low = np.min(a,axis=1,keepdims=True)
    if mode=="VALUE":
        return np.where(high>0,a*(v/np.maximum(high,1e-8)),v)
    if mode=="SATURATION":
        unit = (a-low)/np.maximum(high-low,1e-8)
        return np.where(high>low,high*(1.-s+s*unit),a)
    if s<=0.:
        return a
    unit = (b-np.min(b))/(v-np.min(b))
    if mode=="COLOR":
        return high*(1.-s+s*unit)
    return low+(high-low)*unit


def composite(pixels,coverage,rgb,opacity,mode,alpha,erase):
    """Straight alpha source-over or grayscale mix. Leave every unselected texel alone."""
    b = np.asarray(rgb,np.float32)
    flat = pixels.reshape(-1,4)
    weights = coverage.ravel()
    changed = False
    for start in range(0,len(flat),262144):
        dst = flat[start:start+262144]
        weight = weights[start:start+len(dst)]
        ids = np.flatnonzero(weight>0.)
        if not len(ids):
            continue
        w = np.minimum(weight[ids,None]*opacity,1.)
        batch = dst[ids]
        a = batch[:,:3]
        if erase:
            batch[:,3:] *= 1.-w
        else:
            if mode in {"HUE","SATURATION","VALUE","COLOR"}:
                mixed = tint(mode,a,b)
            elif mode=="DODGE":
                mixed = np.minimum(1.,a/np.maximum(1.-b,1e-8))
            elif mode=="BURN":
                mixed = np.maximum(0.,1.-(1.-a)/np.maximum(b,1e-8))
            else:
                mixed = modes.values(mode,a,b)
            if alpha:
                old = batch[:,3:]
                total = w+old*(1.-w)
                # Transparent source areas take the original ink, even in Multiply.
                a[:] = (a*old*(1.-w)+w*(mixed*old+b*(1.-old)))/np.maximum(total,1e-10)
                old[:] = total
            else:
                a[:] = (1.-w)*a+w*mixed
        if not np.array_equal(dst[ids],batch):
            changed = True
            dst[ids] = batch
    return changed


def coverage(uv,w,h,aa):
    if not bpy.app.background:
        try:
            # Avoid downloading an entire supersampled tile for a single face.
            points = np.asarray(uv).reshape(-1,2)
            if not len(points):
                return np.zeros((h,w),np.float32)
            size = np.array([w,h])
            lo = np.floor(points.min(0)*size-1).clip(0,size).astype(int)
            hi = np.ceil(points.max(0)*size+1).clip(0,size).astype(int)
            dx,dy = hi-lo
            if dx<1 or dy<1:
                return np.zeros((h,w),np.float32)
            if dx*dy<w*h*.65:
                local = (points*size-lo)/(hi-lo)
                out = np.zeros((h,w),np.float32)
                out[lo[1]:hi[1],lo[0]:hi[0]] = region_gpu.raster(local,int(dx),int(dy),aa)
                return out
            return region_gpu.raster(uv,w,h,aa)
        except (ValueError,RuntimeError,TypeError,AttributeError,MemoryError):
            pass
    return region_raster.masks(uv,w,h,aa)


def restrict(ctx,mat,target,mask):
    """Honor the same frozen stencil or quick mask as a freehand stroke."""
    if target.prop=="spp_quick_mask":
        return
    clip = ctx.scene.spp_clip
    image = (clip.snapshot if clip.active and clip.mesh==ctx.active_object.data
             else mat.spp_quick_mask)
    if image:
        values = projection.rgba(image)[:,:,0]
        if values.shape!=mask.shape:
            h,w = values.shape
            y,x = (np.minimum(int(n)-1,((np.arange(m)+.5)*n/m).astype(int))
                   for n,m in zip((h,w),mask.shape))
            values = values[y[:,None],x]
        mask *= np.clip(values,0.,1.)


def replace(ctx,mat,target,result,title="Polygon paint"):
    """Pointer swap gives each gesture a Blender undo step, even in native paint mode."""
    old = target.image
    if target.owner is None:
        graph.add_layer(mat,title,paint=result)
    else:
        node = mat.node_tree.nodes.get(target.node)
        fast = old and node and node.type=="TEX_IMAGE" and node.image==old
        mat.spp_ready = False
        try:
            setattr(target.owner,target.prop,result)
            if target.prop=="mask":
                mat.spp_target = "MASK"
                target.owner.mask_recipe = ""
            if target.prop=="image":
                target.owner.recipe = ""
            if fast:
                node.image = result
        finally:
            mat.spp_ready = True
        if not fast:
            graph.build(mat)
    if target.prop=="spp_quick_mask":
        ctx.tool_settings.image_paint.canvas = result
    elif targets.session(ctx,mat) and ctx.mode=="PAINT_TEXTURE":
        # Preserve intentionally chosen black / white and the selected brush.
        settings = ctx.tool_settings.image_paint
        if old and settings.canvas==old:
            settings.canvas = result
        targets.connect(ctx,mat)
    workspace.sync(ctx)
    if old and not old.users and old.get("_spp_filled") and not old.library:
        bpy.data.images.remove(old)


def apply(ctx,mat,uv,settings,reverse=False):
    target = resolve(ctx,mat)
    w,h = target.size(mat)
    rgb,erase = ink(ctx,settings,target,reverse)
    if settings.opacity<=0:
        raise ValueError("Raise Fill opacity above zero")
    mask = coverage(uv,w,h,settings.antialias)
    if not np.any(mask):
        raise ValueError("The selected faces cover no pixels in the first UV tile")
    return deposit(ctx,mat,target,mask,rgb,settings.opacity,settings.blend,erase)


def deposit(ctx,mat,target,mask,rgb,opacity,blend,erase,title="Polygon paint"):
    """Commit an image once, sharing the same limits and undo path across tools."""
    w,h = target.size(mat)
    if mask.shape!=(h,w):
        raise ValueError("The paint target size changed")
    restrict(ctx,mat,target,mask)
    if not np.any(mask):
        raise ValueError("This region is protected by your paint limit")
    old = target.image
    white = False
    if old:
        pixels = projection.rgba(old)
        white = old.get("spp_white_mask",False)
    else:
        pixels = np.zeros((h,w,4),np.float32)
        if target.gray:
            white = rgb[0]<.5
            pixels[:] = (float(white),)*3+(1.,)
    if not composite(pixels,mask,rgb,opacity,blend,target.alpha,erase):
        raise ValueError("Region already matches this fill" if title=="Polygon paint" else
                         "These pixels already match the brush")
    name = old.name if old else (title if not target.gray else target.owner.name+" • Mask")
    result = graph.packed(name,pixels,
        color=(old.colorspace_settings.name=="sRGB" if old else not target.gray),
        floating=bool(old and old.is_float),alpha=target.alpha or bool(old and old.depth in {32,64,128}))
    result["_spp_filled"] = True
    if white:
        result["spp_white_mask"] = True
    replace(ctx,mat,target,result,title)
    return result
