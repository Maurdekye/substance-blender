"""Small GPU drawing kit for Painter workspace regions.

All positions are logical pixels from the top left. Batches use the same
positions as the hit map. Keep cached values independent of Blender data.
"""
from collections import OrderedDict
from functools import lru_cache
from math import cos, sin, pi
from typing import NamedTuple
import base64
import numpy as np


@lru_cache(maxsize=80)
def rgb(value):
    return tuple(n / 255 for n in bytes.fromhex(value)) + (1.,)


BG, PANEL, RAISED, FIELD = map(rgb, ("181b20", "20242a", "2a3037", "181c22"))
LINE, SUBTLE, MUTED, INK = map(rgb, ("363d46", "818e9c", "b1bdca", "edf3f8"))
ACCENT, ACTIVE, HOVER, ALERT = map(rgb, ("77e5c5", "264842", "353d46", "ffac84"))
DARK = rgb("112822")


def fade(c, alpha):
    return (*c[:3], alpha)


def srgb(col):
    return tuple(min(1., 12.92 * c if c <= .0031308 else 1.055 * c ** (1 / 2.4) - .055)
                 for c in (max(0., d) for d in col[:3])) + (1.,)


class Hit(NamedTuple):
    box: tuple
    action: tuple
    tip: str

    def contains(self, x, y):
        l, t, w, h = self.box
        return l <= x < l + w and t <= y < t + h


def pick(hits, x, y):
    return next((hit for hit in reversed(hits) if hit.contains(x, y)), None)


def oval(cx, cy, rx, ry=None, steps=20):
    ry = rx if ry is None else ry
    return tuple(x for j in range(steps + 1)
                 for x in (cx + rx * cos(j * 2 * pi / steps), cy + ry * sin(j * 2 * pi / steps)))


# Center-line paths on a 20 by 20 grid. The same pictograms identify tools and actions.
ICONS = {
    "particles": [oval(5,15,1.7),oval(11,10,1.65),oval(16,4,1.3),oval(6,4,1.1),
                  oval(17,14,1.15),[1,8,3,7,5,8,6,10],[11,18,12,16,15,16]],
    "particle_ring": [[1,8,2,6,4,4],[6,2,8,1,11,1],[14,2,16,3,18,6],[19,9,19,11],
                      [18,14,16,17,13,18],[10,19,7,18,5,17],[3,15,1,12]],
    "reroll": [[3,10,4,7,7,4,12,3,16,5,18,8],[13,7,18,8,18,3],
               [17,12,15,15,12,17,8,17,4,15,2,12],[2,17,2,12,7,13]],
    "path": [oval(3,15,1.85),oval(17,5,1.85),oval(10,10,1.55),
             (3,13,3.5,10,4.6,8.7,6,8.1,7.6,8.2,8.9,9),
             (11.1,11,12.4,11.8,14,11.9,15.4,11.3,16.5,10,17,7)],
    "follow": [(2,14,5,9,8,8,12,12,15,11,18,5),(12.5,7,18,5,18,11)],
    "grip": [(7,4,7,6),(7,9,7,11),(7,14,7,16),(13,4,13,6),(13,9,13,11),(13,14,13,16)],
    "smooth": [(2,13,4,8,6,5,8,5,10,8,12,13,14,15,16,14,18,8)],
    "pin": [(9,3,17,11),(10,4,5,10,3,11,9,17,10,15,16,10),(6,14,2,18)],
    "move": [(2,10,18,10),(10,2,10,18),(5,7,2,10,5,13),(15,7,18,10,15,13),
             (7,5,10,2,13,5),(7,15,10,18,13,15)],
    "turn": [(4,10,4.8,7,7,4.8,10,4,13,4.8,15.2,7,16,10,15.2,13,13,15.2,10,16,7,15.2),
             (2,6,4,10,8,8)],
    "levels": [(2,17,18,17),(3,14,3,11,5,11,5,14),(7,14,7,6,9,6,9,14),
               (11,14,11,3,13,3,13,14),(15,14,15,9,17,9,17,14)],
    "magic": [(9,3,10.8,8,16,10,10.8,12,9,17,7.2,12,2,10,7.2,8,9,3),
              (15,1,15,6),(12.5,3.5,17.5,3.5),(16,14,16,18),(14,16,18,16)],
    "link": [(7,10,11.8,5.2,14,4,16.2,4.4,17,6,16.6,8,13,11.5),
             (13,10,8.2,14.8,6,16,3.8,15.6,3,14,3.4,12,7,8.5)],
    "brush": [(7, 11, 15.8, 2.4, 17.5, 2, 18, 4, 10, 13), (7, 11, 5, 11.5, 4, 13, 3.7, 16, 1.8, 17.4,
              5.5, 17.7, 8.5, 16.7, 10, 15, 10, 13, 7, 11), (9, 9, 12, 11.4)],
    "erase": [(2, 12, 11.5, 2.5, 18, 9, 10, 17, 7, 17, 2, 12), (6, 8, 12.5, 14.5), (10, 17, 18, 17)],
    "project": [(2.5, 4, 17.5, 4, 17.5, 12, 12, 17, 2.5, 17, 2.5, 4),
                (12, 17, 12, 12, 17, 12), (3, 13, 7, 9, 10.5, 12), oval(12.6, 8, 1.3)],
    "polygon": [(3, 5, 15, 2, 18, 15, 6, 18, 3, 5), (3, 5, 18, 15), (9, 9, 15, 2)],
    "smear": [(3, 13, 11, 4, 13, 3, 15, 3, 17, 5, 17, 7, 16, 9, 10, 15),
              (3, 17, 6, 14), (8, 18, 10, 16), (10, 6, 14, 10)],
    "clone": [(4, 16, 4, 12, 7, 11, 8, 9, 6.9, 6, 7, 4, 8, 2.5, 10, 2, 12, 2.5, 13, 4, 13.1, 6,
               12, 9, 13, 11, 16, 12, 16, 16, 4, 16), (3, 18, 17, 18)],
    "blur": [(10, 2, 5, 9, 4, 12, 4.6, 14.8, 7, 17.1, 10, 18, 13, 17.1, 15.4, 14.8, 16, 12, 15, 9, 10, 2),
             (7, 12, 7.6, 14, 9, 15)],
    "fill": [(2, 10.5, 9, 3.5, 16, 10.5, 9, 17.5, 2, 10.5), (2, 10.5, 16, 10.5), (5, 1.8, 11, 8),
             (17, 13, 15.5, 16, 16, 17.5, 18, 17.5, 18.5, 16, 17, 13)],
    "sample": [(3, 14, 11, 6, 14, 9, 6, 17, 3, 17, 3, 14), (9, 4, 16, 11),
               (11, 6, 14, 3, 16, 2, 18, 4, 17, 6, 14, 9)],
    "mask": [(2, 3, 18, 3, 18, 17, 2, 17, 2, 3), oval(10, 10, 4.2)],
    "stencil": [(2.5, 3, 17.5, 3, 17.5, 17, 2.5, 17, 2.5, 3), (4, 10, 10, 4), (4, 15, 15, 4), (10, 16, 16, 10)],
    "mirror": [(2, 16, 7, 4, 7, 16, 2, 16), (18, 16, 13, 4, 13, 16, 18, 16), (10, 2, 10, 18)],
    "layers": [(2, 6, 10, 2, 18, 6, 10, 10, 2, 6), (2, 10, 10, 14, 18, 10), (2, 14, 10, 18, 18, 14)],
    "box": [(2.8, 6, 10, 2, 17.2, 6, 17.2, 14, 10, 18, 2.8, 14, 2.8, 6, 10, 10, 17.2, 6), (10, 10, 10, 18)],
    "new": [(3, 3, 13, 3, 17, 7, 17, 17, 3, 17, 3, 3), (12, 3, 12, 8, 17, 8),
            (6, 12, 12, 12), (9, 9, 9, 15)],
    "folder": [(2, 16, 2, 4, 8, 4, 10, 6, 18, 6, 18, 16, 2, 16), (2, 8, 18, 8)],
    "open": [(2, 16, 2, 4, 8, 4, 10, 6, 16, 6, 16, 9), (2, 16, 5, 9, 19, 9, 16, 16, 2, 16)],
    "save": [(3, 3, 14, 3, 17, 6, 17, 17, 3, 17, 3, 3), (6, 3, 6, 8, 13, 8, 13, 3),
             (6, 17, 6, 12, 14, 12, 14, 17)],
    "export": [(3, 12, 3, 17, 17, 17, 17, 12), (10, 13, 10, 2), (6, 6, 10, 2, 14, 6)],
    "duplicate": [(7, 7, 17, 7, 17, 17, 7, 17, 7, 7), (4, 13, 2.5, 13, 2.5, 2.5, 13, 2.5, 13, 4.5)],
    "trash": [(3, 5, 17, 5), (5, 5, 6, 18, 14, 18, 15, 5), (7, 4, 8, 2, 12, 2, 13, 4),
              (8.5, 8, 8.8, 15), (11.5, 8, 11.2, 15)],
    "eye": [(1.5, 10, 4, 7, 7, 5, 10, 4.5, 13, 5, 16, 7, 18.5, 10, 16, 13,
             13, 15, 10, 15.5, 7, 15, 4, 13, 1.5, 10), oval(10, 10, 2.7)],
    "hidden": [(2, 8, 4, 11, 7, 13, 10, 13.5, 13, 13, 16, 11, 18, 8), (6, 12, 4, 14),
               (14, 12, 16, 14), (10, 13.5, 10, 16)],
    "solo": [oval(10, 10, 7.3), oval(10, 10, 3.2)],
    "type": [(3,6,3,3,17,3,17,6),(10,3,10,17),(6,17,14,17)],
    "search": [oval(8.3, 8.3, 5.8), (12.5, 12.5, 18, 18)],
    "adjust": [(2, 5, 5, 5), oval(7, 5, 2), (9, 5, 18, 5), (2, 15, 11, 15), oval(13, 15, 2), (15, 15, 18, 15)],
    "fit": [(3, 8, 3, 3, 8, 3), (12, 3, 17, 3, 17, 8), (17, 12, 17, 17, 12, 17), (8, 17, 3, 17, 3, 12)],
    "left": [(12.5, 5, 7.5, 10, 12.5, 15)], "right": [(7.5, 5, 12.5, 10, 7.5, 15)],
    "up": [(5, 12, 10, 7, 15, 12)], "down": [(5, 8, 10, 13, 15, 8)],
    "check": [(3, 10, 8, 15, 17, 5)], "plus": [(3, 10, 17, 10), (10, 3, 10, 17)],
    "close": [(5, 5, 15, 15), (5, 15, 15, 5)],
    "split": [(2, 3, 18, 3, 18, 17, 2, 17, 2, 3), (10, 3, 10, 17)],
    "bookmark": [(5,18,5,3,15,3,15,18,10,14,5,18)],
    "favorite": [(10,1,12.7,6.7,19,7.5,14.3,12,15.5,18.5,10,15.5,4.5,18.5,5.7,12,1,7.5,7.3,6.7,10,1)],
    "recent": [oval(10,10,8),(10,4.8,10,10,14,12.5)],
    "grid": [(x, y, x+5, y, x+5, y+5, x, y+5, x, y) for x in (3, 12) for y in (3, 12)],
    "sphere": [oval(10, 10, 7.5), (5, 10, 6, 7, 8, 5.8, 10, 5)],
    "swap": [(3, 7, 16, 7, 13, 4), (17, 13, 4, 13, 7, 16)],
    "undo": [(7, 4, 2.5, 8.5, 7, 13), (2.5, 8.5, 12, 8.5, 15, 9.5, 17, 12, 17.5, 16)],
    "redo": [(13, 4, 17.5, 8.5, 13, 13), (17.5, 8.5, 8, 8.5, 5, 9.5, 3, 12, 2.5, 16)],
    "image": [(2, 3, 18, 3, 18, 17, 2, 17, 2, 3), (2, 14, 7, 9, 11, 13, 14, 10, 18, 14), oval(12, 7, 1.5)],
    "pen": [(2, 18, 3, 13, 14, 2, 18, 6, 7, 17, 2, 18), (12, 4, 16, 8), (3, 13, 7, 17)],
}


@lru_cache(maxsize=512)
def corners(w, h, r, steps=4):
    return tuple((x + r * cos(t), y + r * sin(t))
                 for quadrant, (x, y) in enumerate(((w-r, r), (w-r, h-r), (r, h-r), (r, r)))
                 for j in range(steps + 1)
                 for t in ((quadrant - 1 + j / steps) * pi / 2,))


@lru_cache(maxsize=2048)
def measure(label, size):
    import blf
    blf.size(0, size)
    return blf.dimensions(0, label)[0]


@lru_cache(maxsize=1024)
def ellipsis(label, size, limit):
    if limit <= 0:
        return "", 0
    width = measure(label, size)
    if width <= limit:
        return label, width
    if measure("…", size) > limit:
        return "", 0
    lo, hi = 0, len(label)
    while hi > lo + 1:
        mid = (hi + lo) // 2
        if measure(label[:mid] + "…", size) > limit:
            hi = mid
        else:
            lo = mid
    short = label[:lo].rstrip() + "…"
    return short, measure(short, size)


def raw_chip(image):
    value = image.get("_spp_thumbnail") if image else None
    if isinstance(value, str) and len(value) <= 1500:
        try:
            data = base64.b64decode(value, validate=True)
            if len(data) == 16 * 16 * 4:
                return ("thumb", data)
        except ValueError:
            pass


def texture(key):
    import gpu
    tag, data = key
    if tag=="brush_preview":
        from .brush_pad import texture as stroke
        pixels = stroke(data)
    elif tag == "material":
        from .finishes import preview
        pixels = preview(data, 112)
    elif tag == "thumb":
        pixels = np.frombuffer(data, np.uint8).reshape(16, 16, 4).astype(np.float32) / 255.
    else:
        from .interface import swatch
        pixels = swatch(tag, data)
    h, w = pixels.shape[:2]
    values = np.ascontiguousarray(pixels, dtype=np.float32)
    buf = gpu.types.Buffer("FLOAT", values.size, values.ravel())
    return gpu.types.GPUTexture((w, h), format="RGBA8", data=buf)


class Cache:
    """Bounded GPU resources for one application window. No RNA references."""
    def __init__(self):
        self.textures = OrderedDict()
        self.batches = OrderedDict()
        self.shaders = {}
        self.preview = None
        self.mask_view = None
        self.mask_error = ""

    def shader(self, name):
        import gpu
        if name not in self.shaders:
            self.shaders[name] = gpu.shader.from_builtin(name)
        return self.shaders[name]

    def image(self, key):
        if key not in self.textures:
            self.textures[key] = texture(key)
            if len(self.textures) > 192:
                self.textures.popitem(last=False)
        else:
            self.textures.move_to_end(key)
        return self.textures[key]

    def batch(self, name, items, factory):
        old = self.batches.get(name)
        if old and old[0] == items:
            self.batches.move_to_end(name)
            return old[1]
        data = factory(items)
        self.batches[name] = (items, data)
        if len(self.batches) > 24:
            self.batches.popitem(last=False)
        return data


def boxes(shader, cmds):
    from gpu_extras.batch import batch_for_shader
    coords, colors, tri = [], [], []
    for x, y, w, h, r, color in cmds:
        i = len(coords)
        if r < .8:
            coords.extend(((x,y,0), (x+w,y,0), (x+w,y-h,0), (x,y-h,0)))
            colors.extend([color]*4)
            tri.extend(((i,i+1,i+2), (i,i+2,i+3)))
            continue
        steps = min(16, max(3, round(r*.65)))
        ring = corners(w-1, h-1, r-.5, steps)
        n = len(ring)
        coords.extend((x+.5+a, y-.5-b, 0) for a, b in ring)
        coords.extend((x-.5+a, y+.5-b, 0) for a, b in corners(w+1, h+1, r+.5, steps))
        colors.extend([color]*n + [fade(color, 0.)]*n)
        tri.extend((i,i+j,i+j+1) for j in range(1,n-1))
        for j in range(n):
            a, b = i+j, i+(j+1) % n
            tri.extend(((a,a+n,b), (a+n,b+n,b)))
    return batch_for_shader(shader, "TRIS", {"pos":coords, "color":colors}, indices=tri)


def lines(shader, cmds):
    from gpu_extras.batch import batch_for_shader
    coords, colors = [], []
    for x, y, scale, paths, color in cmds:
        for path in paths:
            prev = None
            for j in range(0, len(path), 2):
                pt = (x+path[j]*scale, y-path[j+1]*scale, 0)
                if prev is not None:
                    coords.extend((prev,pt))
                    colors.extend((color,color))
                prev = pt
    return batch_for_shader(shader, "LINES", {"pos":coords, "color":colors})


def images(shader, cmds):
    from gpu_extras.batch import batch_for_shader
    uv = ((0,0), (1,0), (1,1), (0,1))
    return [(key, batch_for_shader(shader, "TRI_FAN",
             {"pos": ((x,y-h,0), (x+w,y-h,0), (x+w,y,0), (x,y,0)), "texCoord":uv}))
            for x, y, w, h, key in cmds]


class Page:
    """One region. The drawing order is backgrounds, thumbnails, lines, labels."""
    def __init__(self, width, height, scale=1., hover=None):
        self.s = max(.6, scale)
        self.pixels = height
        self.w, self.h = width / self.s, height / self.s
        self.hover = hover
        self.hits = []
        self.scrolls = []
        self.boxes, self.lines, self.images, self.labels = [], [], [], []
        self.live = None
        self.mask_result = None

    def hit(self, box, action=None, tip=""):
        if isinstance(action, str):
            action = (action,)
        hit = Hit(box, action or (), tip)
        self.hits.append(hit)
        return hit == self.hover

    def scroll(self, box, key, first, total, count):
        self.scrolls.append((box, key, first, max(0, total-count)))

    def rect(self, x, y, w, h, color, radius=0):
        if w <= 0 or h <= 0:
            return
        s = self.s
        self.boxes.append((round(x*s), self.pixels-round(y*s),
                           round((x+w)*s)-round(x*s), round((y+h)*s)-round(y*s),
                           min(radius,w*.5,h*.5)*s, color))

    def dot(self, x, y, r, color):
        self.rect(x-r, y-r, 2*r, 2*r, color, r)

    def icon(self, name, x, y, color=MUTED, size=18):
        if name == "more":
            for k in (-.28, 0., .28):
                self.dot(x + k*size, y, size*.077, color)
        elif name:
            self.lines.append(((x-size/2)*self.s, self.pixels-(y-size/2)*self.s,
                               self.s*size/20, ICONS[name], color))

    def image(self, key, x, y, w, h):
        if key and w > 0 and h > 0:
            s = self.s
            self.images.append((round(x*s), self.pixels-round(y*s), round(w*s), round(h*s), key))

    def canvas(self, image, key, x, y, side):
        # This page lives for a single redraw. No Blender image in the cache.
        s = self.s
        self.live = image,key,(round(x*s),self.pixels-round((y+side)*s),round(side*s),round(side*s))

    def mask(self,mat,x,y,side):
        s = self.s
        self.mask_result = mat,(round(x*s),self.pixels-round((y+side)*s),round(side*s),round(side*s))

    def draw_mask(self,cache):
        """Preview the selected mask at thumbnail size. Keep the base chip on failure."""
        import gpu
        from . import sheet, sheet_render
        if cache.mask_view is False:
            return
        mat,rect = self.mask_result
        previous = gpu.state.blend_get(),gpu.state.depth_mask_get()
        try:
            if cache.mask_view is None:
                try:
                    cache.mask_view = sheet_render.Canvas()
                except Exception:
                    cache.mask_view = False
                    raise
            field = sheet.Stack(mat).mask(mat.spp_index)
            gpu.state.depth_mask_set(False)
            gpu.state.blend_set("NONE")
            view = cache.mask_view
            tex = view.compose(field,(64,64))
            sh = view.display_shader
            sh.bind()
            sh.uniform_sampler("lowerMap",tex)
            sh.uniform_float("uvRect",rect)
            sh.uniform_float("islandMode",0.)
            sh.uniform_float("operation",(1.,0.,0.,1.))
            sh.uniform_float("transform",gpu.matrix.get_projection_matrix()@gpu.matrix.get_model_view_matrix())
            view.display_quad.draw(sh)
        except Exception as exc:
            error = str(exc)[:120] or type(exc).__name__
            if cache.mask_error!=error:
                cache.mask_error = error
                print("Painter mask thumbnail unavailable",error,flush=True)
        finally:
            gpu.state.depth_mask_set(previous[1])
            gpu.state.blend_set(previous[0])

    def draw_canvas(self,cache):
        import gpu
        from . import sheet_render, sheet_shader
        image,key,rect = self.live
        if cache.preview is False:
            return
        if cache.preview is None:
            try:
                shader = sheet_shader.shader(True)
                cache.preview = shader,sheet_render.corners(shader)
            except Exception as exc:
                # GPUShader creation raises a bare Exception on some backends.
                print("Painter live thumbnail unavailable",str(exc)[:120])
                cache.preview = False
                return
        shader,quad = cache.preview
        try:
            texture = gpu.texture.from_image(image)
        except (RuntimeError,ValueError):
            return
        shader.bind()
        shader.uniform_sampler("lowerMap",texture)
        shader.uniform_float("uvRect",rect)
        shader.uniform_float("islandMode",0.)
        shader.uniform_float("operation",(2.,float(key=="height"),float(key in {"color","glow"}),
                                          float(key not in {"color","glow","normal"})))
        shader.uniform_float("transform",gpu.matrix.get_projection_matrix()@gpu.matrix.get_model_view_matrix())
        quad.draw(shader)

    def text(self, x, y, label, color=INK, size=13, width=None, align="LEFT"):
        if not label:
            return
        s = self.s
        px = max(8, round(size*s))
        label = str(label).replace("\n"," ").replace("\t"," ")[:256]
        label, w = ellipsis(label, px, round((self.w if width is None else width)*s))
        if label:
            xpos = x*s - (w*.5 if align == "CENTER" else w if align == "RIGHT" else 0)
            self.labels.append((round(xpos), self.pixels-round(y*s + px*.35), label, px, color))

    def button(self, box, action, tip, icon="", label="", active=False, accent=False, bg=None,
               size=17, text_size=12, fg=None):
        hover = self.hit(box, action, tip)
        x, y, w, h = box
        if accent or hover or active or bg is not None:
            self.rect(x, y, w, h, (INK if hover else ACCENT) if accent else
                      HOVER if hover else ACTIVE if active else bg, 5)
        color = fg or (DARK if accent else INK if hover else ACCENT if active else MUTED)
        pad = size+4 if label and icon else 0
        center = x+w*.5
        if icon:
            shift = min(w-pad-4, measure(label, round(text_size*self.s)) / self.s) if label else 0
            self.icon(icon, center-(shift+4)*.5 if label else center, y+h*.5, color, size)
        if label:
            self.text(center+pad*.5, y+h*.5, label, color, text_size, w-pad-5, "CENTER")
        return hover

    def paint(self, cache, region):
        import blf
        import gpu
        previous = gpu.state.blend_get(), gpu.state.depth_test_get()
        try:
            gpu.state.depth_test_set("NONE")
            gpu.state.blend_set("ALPHA")
            if self.boxes:
                sh = cache.shader("SMOOTH_COLOR")
                batch = cache.batch((region, 0), self.boxes, lambda items: boxes(sh, items))
                sh.bind()
                batch.draw(sh)
            if self.images:
                sh = cache.shader("IMAGE")
                batches = cache.batch((region, 1), self.images, lambda items: images(sh, items))
                gpu.state.blend_set("ALPHA_PREMULT")
                for key, batch in batches:
                    tex = cache.image(key)
                    sh.bind()
                    sh.uniform_sampler("image", tex)
                    batch.draw(sh)
                gpu.state.blend_set("ALPHA")
            if self.live:
                self.draw_canvas(cache)
            if self.mask_result:
                self.draw_mask(cache)
            if self.lines:
                sh = cache.shader("POLYLINE_SMOOTH_COLOR")
                batch = cache.batch((region, 2), self.lines, lambda items: lines(sh, items))
                sh.bind()
                sh.uniform_float("viewportSize", gpu.state.viewport_get()[2:])
                sh.uniform_float("lineWidth", max(1., self.s*1.38))
                batch.draw(sh)
            for x, y, label, size, color in self.labels:
                blf.size(0, size)
                blf.position(0, x, y, 0)
                blf.color(0, *color)
                blf.draw(0, label)
        finally:
            gpu.state.blend_set(previous[0])
            gpu.state.depth_test_set(previous[1])
