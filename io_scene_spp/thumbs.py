"""Small preview chips for the layer stack. Never fetch a huge image during draw."""
import base64
from functools import lru_cache
import numpy as np
import bpy
from bpy.utils import previews

_icons = None
SIDE = 16
_store = "_spp_thumbnail"
_y, _x = np.mgrid[:SIDE, :SIDE]
_checker = np.where(((_x // 4 + _y // 4) & 1) != 0, .42, .29).astype(np.float32)


def register():
    global _icons
    if not bpy.app.background and _icons is None:
        _icons = previews.new()


def unregister():
    global _icons
    _combined.cache_clear()
    if _icons is not None:
        previews.remove(_icons)
        _icons = None


def sample(rgba, height=False, mask=None):
    """Box-sample a bounded grid, including alpha on a checkerboard."""
    h, w = rgba.shape[:2]
    n = SIDE * 4
    y = np.minimum(h - 1, ((np.arange(n) + .5) * h / n).astype(int))
    x = np.minimum(w - 1, ((np.arange(n) + .5) * w / n).astype(int))
    grid = np.nan_to_num(rgba[y[:, None], x], nan=0, neginf=0, posinf=1).astype(np.float32)
    if height:
        grid[:, :, :3] = .5 * grid[:, :, :3] + .5
    np.clip(grid, 0, 1, out=grid)
    if mask is not None and grid[:,:,3].min()<1.:
        # Preserve the contribution of a transparent brush dab separately.
        alpha = grid[:,:,3]
        values = np.stack((grid[:,:,:3]@np.array([.2126,.7152,.0722],np.float32)*alpha,alpha),axis=2)
        mask.append(np.rint(values.reshape(SIDE,4,SIDE,4,2).mean(axis=(1,3))*255).astype("u1").tobytes())
    grid[:, :, :3] *= grid[:, :, 3:4]
    out = grid.reshape(SIDE, 4, SIDE, 4, 4).mean(axis=(1, 3))
    out[:, :, :3] += (1 - out[:, :, 3:4]) * _checker[:, :, None]
    out[:, :, 3] = 1
    return (out * 255 + .5).astype(np.uint8).tobytes()


def record(image, pixels):
    if not image.library and min(pixels.shape[:2]):
        for key in ("_spp_empty_black","_spp_empty_paint"):
            if key in image:
                del image[key]
        height = (image.is_float and image.colorspace_settings.name == "Non-Color" and
                  np.min(pixels[::64, ::64, 0]) < 0)
        mask = [] if not height and image.colorspace_settings.name=="Non-Color" else None
        image[_store] = base64.b64encode(sample(pixels, height, mask)).decode("ascii")
        if mask:
            image["_spp_chip_alpha"] = base64.b64encode(mask[0]).decode("ascii")
        elif "_spp_chip_alpha" in image:
            del image["_spp_chip_alpha"]


def refresh(image):
    if not image or not image.has_data or image.library or not image.is_dirty:
        return
    w, h = image.size
    if min(w, h) > 0 and w * h <= 4096 ** 2 and len(image.pixels) == w * h * 4:
        rgba = np.empty((h, w, 4), np.float32)
        image.pixels.foreach_get(rgba.ravel())
        record(image, rgba)


def _icon(raw):
    if _icons is None or len(raw) != SIDE * SIDE * 4:
        return 0
    key_id = str(hash(raw))
    if key_id not in _icons:
        if len(_icons) >= 1024:
            # Don't free an icon referenced by the active draw pass.
            return 0
        key = _icons.new(key_id)
        key.image_size = (SIDE, SIDE)
        key.image_pixels_float = np.frombuffer(raw, np.uint8).astype(np.float32) / 255
        key.icon_size = (SIDE, SIDE)
        key.icon_pixels_float = key.image_pixels_float[:]
    return _icons[key_id].icon_id


def chip(image):
    data = image.get(_store) if image else None
    if not isinstance(data, str) or len(data) > 1500:
        return 0
    try:
        return _icon(base64.b64decode(data, validate=True))
    except ValueError:
        return 0


def material_chip(kind):
    if _icons is None:
        return 0
    from .finishes import preview
    name = "material:" + kind
    if name not in _icons:
        if kind.startswith("smart:"):
            from . import mat_ui
            a = mat_ui.preview(kind,96)
        elif kind.startswith("fill:"):
            from .material_preset import preview as local_preview
            a = local_preview(kind,96)
        else:
            a = preview(kind, 96)
        key = _icons.new(name)
        key.image_size = (96, 96)
        key.image_pixels_float = a.ravel()
        key.icon_size = (16, 16)
        key.icon_pixels_float = a.reshape(16, 6, 16, 6, 4).mean(axis=(1, 3)).ravel()
    return _icons[name].icon_id


def layer_chip(layer, key):
    if _icons is None or layer.folder:
        return 0
    if key == "color" and layer.coverage and not layer.paint:
        return chip(layer.coverage)
    if not getattr(layer, "use_" + key):
        return 0
    image = layer.paint if key == "color" else getattr(layer, "map_" + key)
    if image:
        return chip(image)
    if key != "color" and getattr(layer, "cover_" + key):
        return chip(getattr(layer, "cover_" + key))
    if key == "color" and layer.finish_detail and layer.finish_tile:
        from .finishes import FINISHES
        if layer.finish in FINISHES:
            return material_chip(layer.finish)
    v = getattr(layer, key)
    if key == "height":
        v = .5 * (v + 1)
    color = np.clip(np.broadcast_to(np.asarray(v, dtype=np.float32), (3,)), 0, 1)
    if key in {"color", "glow"}:
        color = np.where(color <= .0031308, 12.92 * color, 1.055 * color ** (1 / 2.4) - .055)
    swatch = np.empty((SIDE, SIDE, 4), np.uint8)
    swatch[:, :, :3] = np.rint(color * 255)
    swatch[:, :, 3] = 255
    swatch[[0, -1], :, :3] = 85
    swatch[:, [0, -1], :3] = 85
    return _icon(swatch.tobytes())


SHELF = 112
_CARD = "_spp_shelf_image"


def fit(rgba,side=SHELF):
    """Preserve aspect, premultiply before filtering and keep the margin transparent."""
    h,w = rgba.shape[:2]
    scale = (side-6)/max(w,h)
    rows,cols = max(1,round(h*scale)),max(1,round(w*scale))
    n = 4
    y = np.minimum(h-1,((np.arange(rows*n)+.5)*h/(rows*n)).astype(int))
    x = np.minimum(w-1,((np.arange(cols*n)+.5)*w/(cols*n)).astype(int))
    grid = np.nan_to_num(rgba[y[:,None],x],nan=0,neginf=0,posinf=1).astype("f")
    np.clip(grid,0.,1.,out=grid)
    grid[:,:,:3] *= grid[:,:,3:]
    card = np.zeros((side,side,4),"f")
    yy,xx = (side-rows)//2,(side-cols)//2
    card[yy:yy+rows,xx:xx+cols] = grid.reshape(rows,n,cols,n,4).mean(axis=(1,3))
    return card


def record_asset(image,rgba):
    """Store one small shelf preview only for decals and stencils created here."""
    if not image.library and min(rgba.shape[:2]):
        data = np.rint(fit(rgba)*255.).astype("u1").tobytes()
        image[_CARD] = base64.b64encode(data).decode("ascii")


def asset_key(image):
    from . import drawkit
    if not image:
        return
    if _CARD in image:
        return ("graphic",(image.name,image.session_uid))
    return drawkit.raw_chip(image)


def graphic(name,uid):
    image = bpy.data.images.get((name,None))
    if image and image.session_uid==uid:
        raw = image.get(_CARD)
        try:
            if isinstance(raw,str) and len(raw)<=4*((SHELF*SHELF*4+2)//3):
                sample = base64.b64decode(raw,validate=True)
                return np.frombuffer(sample,np.uint8).reshape(SHELF,SHELF,4).astype("f")/255.
        except ValueError:
            pass
    return np.zeros((SHELF,SHELF,4),"f")



def _tile(image,alpha=False):
    from .drawkit import raw_chip
    if alpha and image:
        value = image.get("_spp_chip_alpha")
        if isinstance(value,str) and len(value)<720:
            data = base64.b64decode(value,validate=True)
            if len(data)==SIDE*SIDE*2:
                return data
    entry = raw_chip(image)
    if not entry:
        raise ValueError("Missing preview")
    return entry[1]


def _read(data):
    if len(data)==SIDE*SIDE*2:
        values = np.frombuffer(data,"u1").reshape(SIDE,SIDE,2).astype("f")/255.
        a = values[:,:,1]
        return values[:,:,0]/np.maximum(a,1.e-7),a
    rgb = np.frombuffer(data,"u1").reshape(SIDE,SIDE,4)
    return rgb[:,:,:3]@np.array([.2126,.7152,.0722],"f")/255.,1.


@lru_cache(maxsize=256)
def _combined(base,steps,invert):
    """Approximate the composite from tiny snapshots. Never cache a Blender object."""
    from . import modes
    a,_ = _read(base)
    for op,opacity,flip,payload in steps:
        if isinstance(payload,tuple):
            black,white,gamma,low,high = payload
            x = np.clip((a-black)/max(1.e-5,white-black),0.,1.)
            b = low+(high-low)*x**(1./gamma)
        elif isinstance(payload,bytes):
            b,weight = _read(payload)
            opacity = opacity*weight
        else:
            b = np.full_like(a,payload)
        if flip:
            b = 1.-b
        a = np.clip(a+opacity*(modes.values(op,a,b)-a),0.,1.)
    pixels = np.empty((SIDE,SIDE,4),"u1")
    pixels[:,:,:3] = np.rint((1-a if invert else a)*255.)[:,:,None]
    pixels[:,:,3] = 255
    return pixels.tobytes()


def mask_summary(layer,parents=frozenset(),known=None):
    """A stack can have an all-black base even when its active mask is detailed."""
    if not layer.mask or layer.as_pointer() in parents or len(parents)>16 or len(layer.masks)>128:
        return None
    if known is None:
        known = {}
    uid = layer.as_pointer()
    if uid in known:
        return known[uid]
    if len(known)>64:
        return None
    try:
        base = _tile(layer.mask)
        steps = []
        for item in layer.masks:
            if not item.visible or not item.opacity:
                continue
            if item.live:
                payload = (item.black,item.white,item.gamma,item.floor,item.ceiling)
            elif item.solid:
                payload = item.value
            elif item.anchor:
                from . import anchors
                src = anchors.resolve(layer.id_data,item.anchor)[1]
                linked = mask_summary(src,parents|{uid},known)
                if not linked:
                    return None
                payload = linked[1]
            elif item.image:
                payload = _tile(item.image,item.use_alpha)
            else:
                continue
            steps.append((item.blend,item.opacity,item.invert,payload))
        known[uid] = ("thumb",_combined(base,tuple(steps),layer.invert))
        return known[uid]
    except (ValueError,KeyError,ReferenceError,TypeError):
        return None
