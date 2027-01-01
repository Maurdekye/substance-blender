"""Surface path sources, editable recipes and safe layer commits."""
from hashlib import sha256

import bpy
from bpy.props import (BoolProperty, EnumProperty, FloatProperty, FloatVectorProperty,
                       IntProperty, StringProperty)
import numpy as np

from . import graph, letters, mask_stack, path_curve, path_raster, path_render, patterns, projection, shapes

PATTERNS = [
    ("SOLID","Line","Continuous, tintable paint"),
    ("STITCH","Stitch","Running thread with rounded ends"),
    ("DOUBLE","Twin stitch","Two parallel rows of stitches"),
    ("ZIPPER","Zipper","Joined rows of alternating teeth"),
    ("BRAID","Braid","Three interwoven strands"),
    ("SCALLOP","Scallop","Lace trim"),
    ("TEXT","Text","Fit lettering to the curve"),
    ("DECAL","Decal","Use the current graphic in full color, or its alpha on a mask"),
    ("BRUSH","Brush","Repeat the current drawing tip along the curve"),
]
LABELS = {k:label for k,label,_ in PATTERNS}
STYLES = tuple(path_raster.settings())
PREFS = ("source","closed","text","reveal","color","stock","symmetry")+STYLES


def repaint(self,context):
    # Slider changes inside a native popup may not reach the modal operator
    # until the popup is dismissed. Invalidate both canvases as they change.
    if context and context.screen:
        for area in context.screen.areas:
            if area.type in {"IMAGE_EDITOR","VIEW_3D","PROPERTIES","DOPESHEET_EDITOR"}:
                area.tag_redraw()


def change_source(self,context):
    # Provide useful defaults on the first click. Full saved settings follow
    # source when loading a curve, so reopening a path keeps manual values.
    self.stock = ""
    self.stroke = "DABS" if self.source=="BRUSH" else "RIBBON"
    self.fit = "STRETCH" if self.source=="TEXT" else "AUTO"
    self.align = "CENTER" if self.source=="TEXT" else "START"
    if self.source=="BRUSH":
        brush = drawing_brush(context)
        if brush:
            self.spacing = max(.02,min(float(brush.spacing)/100,5.))
            if brush.get("spp_preset_kind")=="Ribbon stamp":
                self.stroke = "RIBBON"


class SPP_PathOptions(bpy.types.PropertyGroup):
    source: EnumProperty(name="Style",items=PATTERNS,default="SOLID",update=change_source)
    stock: StringProperty(options={"HIDDEN"},maxlen=64)
    closed: BoolProperty(update=repaint,name="Closed",description="Loop from the last point to the first")
    text: StringProperty(update=repaint,name="Text",maxlen=256,default="SUMMIT",options={"TEXTEDIT_UPDATE"})
    reveal: BoolProperty(update=repaint,name="Reveal",default=True,description="Reveal with white or hide with black")
    color: FloatVectorProperty(update=repaint,name="Ink",size=3,subtype="COLOR",min=0,max=1,default=(.94,.72,.37))
    width: FloatProperty(update=repaint,name="Width",description="Fraction of the longest side of this texture set",
                          default=.036,min=.0001,max=1.,soft_max=.15,precision=4,step=.1)
    depth: FloatProperty(update=repaint,name="Projection depth",description="How far to reach from the path, in widths",
                          default=.45,min=.01,max=4.,soft_max=1.)
    feather: FloatProperty(update=repaint,name="Softness",min=0,max=.5,default=0.)
    fit: EnumProperty(update=repaint,name="Fit",items=[
        ("AUTO","Auto","Fit a whole number of repeats"),
        ("COUNT","Count","Set a number of repeats"),
        ("NATURAL","Tile","Repeat at the original proportions, trimming the ends"),
        ("STRETCH","Stretch","Fit once to the full length"),
        ("ONCE","Once","Place one copy with no stretch")])
    repeat: IntProperty(update=repaint,name="Repeats",min=1,max=512,soft_max=32,default=1)
    aspect: FloatProperty(update=repaint,name="Length scale",min=.02,max=32.,soft_min=.25,soft_max=4.,default=1.)
    align: EnumProperty(update=repaint,name="Anchor",items=[("START","Start",""),("CENTER","Center",""),("END","End","")])
    symmetry: BoolProperty(update=repaint,name="Mirror X",description="Reflect the path across this object's local X axis")
    mirror: BoolProperty(update=repaint,name="Mirror tiles",description="Reverse every second tile")
    flip: BoolProperty(update=repaint,name="Flip across path")
    offset: FloatProperty(update=repaint,name="Offset",description="Slide the pattern along the path in repeats",
                          default=0,min=-10,max=10,soft_min=-1,soft_max=1)
    stroke: EnumProperty(update=repaint,name="Stroke",items=[("RIBBON","Ribbon","Bend the image along the path"),
        ("DABS","Stamps","Place individual tips along the curve")])
    spacing: FloatProperty(update=repaint,name="Spacing",default=.6,min=.02,max=5.,soft_max=2.)
    pressure_width: BoolProperty(update=repaint,name="Affect width",default=True)
    pressure_flow: BoolProperty(update=repaint,name="Affect flow",default=False)
    opacity: FloatProperty(update=repaint,name="Flow",subtype="FACTOR",min=0,max=1,default=1.)


def drawing_brush(context):
    from . import tip_stack
    return tip_stack.plain(context.tool_settings.image_paint.brush)


def source_image(context,kind):
    if kind=="DECAL":
        return context.active_object.active_material.spp_stamp
    if kind=="BRUSH":
        brush = drawing_brush(context)
        if brush and brush.mask_texture and brush.mask_texture.type=="IMAGE":
            return brush.mask_texture.image


def values(options):
    result = {k:getattr(options,k) for k in PREFS}
    result["color"] = tuple(result["color"])
    return result


def checked(data):
    defaults = dict(source="SOLID",stock="",text="SUMMIT",closed=False,symmetry=False,color=(.94,.72,.37),reveal=True)
    defaults.update(path_raster.settings())
    for key in defaults.keys() & data.keys():
        val = data[key]
        if (isinstance(defaults[key],str) and not isinstance(val,str)
                or isinstance(defaults[key],bool) and type(val) is not bool
                or isinstance(defaults[key],(int,float)) and not isinstance(val,(int,float))):
            raise ValueError("Invalid path option")
        defaults[key] = val
    opts = path_raster.settings(**{k:defaults[k] for k in STYLES})
    color = defaults["color"]
    if not (isinstance(color,(list,tuple)) and len(color)==3 and
            all(isinstance(c,(int,float)) and 0.<=c<=1. for c in color)):
        raise ValueError("Invalid path color")
    source = defaults["source"]
    if source not in LABELS or len(defaults["text"])>256:
        raise ValueError("Unknown path source")
    if source!="BRUSH":
        opts["stroke"] = "RIBBON"
    stock = defaults["stock"]
    if stock and not ((source=="BRUSH" and stock in shapes.TIPS) or
                      (source=="DECAL" and stock in shapes.PATCHES)):
        raise ValueError("Invalid path asset")
    opts.update(source=source,stock=stock,symmetry=defaults["symmetry"],text=defaults["text"],color=tuple(color),closed=defaults["closed"],
                reveal=defaults["reveal"])
    return opts


def restore(options,data):
    prefs = checked(data)
    for k in PREFS:
        setattr(options,k,prefs[k])


def thread(twin):
    y,x = np.mgrid[-1:1:128j,-1:1:256j]
    if twin:
        y = (abs(y)-.53)*2.32
    r = np.hypot(np.maximum(0.,abs(x)-.46)*2.,y)
    a = np.clip(.5+(.47-r)*38.,0.,1.)
    return (.965*a+.035*a*np.sin(x*32.+y*5.)).astype("f")


def braid():
    y,x = np.mgrid[-1:1:192j,0:1:384j]
    alpha = np.zeros_like(x)
    for i in range(3):
        t = x*np.pi*2.+i*(np.pi*2./3.)
        d = abs(y-.56*np.sin(t))
        part = np.clip(.5+(.265-d)*43.,0.,1.)*(.73+.22*np.cos(t)-d*.41)
        alpha = np.maximum(alpha,part)
    return alpha.astype("f")


def texture(data,image=None,mask=False):
    from . import preset_shapes, tips
    kind = data["source"]
    if kind=="SOLID":
        return None
    if kind in {"STITCH","DOUBLE"}:
        return thread(kind=="DOUBLE")
    if kind=="ZIPPER":
        return preset_shapes.generate("zipper",{},384)
    if kind=="BRAID":
        return braid()
    if kind=="SCALLOP":
        return preset_shapes.generate("scallop",{},384).T.copy()
    if kind=="TEXT":
        return letters.raster(data["text"],2048)
    if data.get("stock"):
        if kind=="BRUSH":
            return shapes.tip(data["stock"],*shapes.grid(512))
        shape = shapes.patch(data["stock"])
        return shape[:,:,3].copy() if mask else shape
    if not image or not min(image.size) or max(image.size)>4096:
        if kind=="BRUSH":
            raise ValueError("Pick a drawing brush on the shelf first")
        raise ValueError("Pick a decal up to 4096 px on the shelf first")
    if kind=="BRUSH":
        return tips.channel(image)
    return tips.channel(image,alpha=True) if mask else projection.rgba(image)


def on_mask(mat):
    return bool(mat.spp_target in {"MASK","EFFECT"} and graph.selected(mat) and graph.selected(mat).mask)


def selected(mat):
    """Return the current editable path, distinguishing a mask step from its parent."""
    layer = graph.selected(mat)
    if not layer:
        return
    if on_mask(mat):
        layer = mask_stack.active(layer) if mat.spp_target=="EFFECT" else None
    if layer and layer.path_recipe:
        return layer


def fingerprint(image):
    if not image or not min(image.size) or max(image.size)>4096 or image.is_float:
        return ""
    pixels = projection.rgba(image)
    np.clip(pixels,0,1,out=pixels)
    np.rint(pixels*255.,out=pixels)
    return sha256(pixels.astype("u1")).hexdigest()


def unchanged(row,mask):
    """Protect any pixel changes made since the path was generated."""
    import json
    if not row or not row.path_recipe or len(row.path_recipe)>262144:
        return False
    try:
        info = json.loads(row.path_recipe)["style"]
        digest = info["pixels"]
        if not isinstance(digest,str) or len(digest)!=64:
            return False
        if mask:
            image = row.image
        elif info["source"]=="DECAL":
            if row.coverage:
                return False
            image = row.paint
        else:
            if row.paint:
                return False
            image = row.coverage
        return digest==fingerprint(image)
    except (ValueError,TypeError,KeyError,RecursionError):
        return False


def load_path(mat,surface):
    row = selected(mat)
    if not row:
        raise ValueError("Choose a path layer or mask step")
    knots,style = path_curve.read(surface,row.path_recipe)
    opts = checked(style)
    if not on_mask(mat) and style["source"]!="DECAL":
        opts["color"] = tuple(row.color)
    return knots,opts,row.path_input


def prepare(surface,knots,size,data,mask,image=None):
    """Do all validation and rasterization before touching the canvas or layer stack."""
    data = checked(data)
    curve = path_curve.build(surface,knots,data["closed"],max(.002,min(.012,data["width"]*.35)))
    pixels = texture(data,image,mask)
    out = path_render.paint(surface,curve,size,data,pixels)
    if data["symmetry"]:
        reflected = surface.reflect(curve,data["width"])
        other = path_render.paint(surface,reflected,size,dict(data,flip=not data["flip"]),pixels)
        if out.ndim==2:
            np.maximum(out,other,out=out)
        else:
            np.copyto(out,other,where=other[:,:,3:]>out[:,:,3:])
        del other
    a = out[:,:,3] if out.ndim>2 else out
    if a.max()<.5/255.:
        raise ValueError("The path left no visible pixels. Check its width, ink and offset")
    if mask:
        out = np.full((*a.shape,4),float(data["reveal"]),"f")
        out[:,:,3] = a
    elif out.ndim==2:
        out = patterns.mask_pixels(out)
    return out,data


def commit(context,surface,knots,data,image=None,edit=False):
    """Commit once. If a user painted over an existing path, keep that version."""
    from . import studio, ui
    mat = studio.material(context)
    if not mat:
        raise ValueError("Choose a texture set")
    mask = on_mask(mat)
    layer = graph.selected(mat)
    old = selected(mat) if edit else None
    if edit and old is None:
        raise ValueError("Choose the original path again")
    size = mask_stack.dimensions(layer) if mask else int(mat.spp_size)
    pixels,data = prepare(surface,knots,size,data,mask,image)
    separate = bool(edit and not unchanged(old,mask))
    color = data["source"]=="DECAL" and not mask
    source = image if not data.get("stock") and data["source"] in {"DECAL","BRUSH"} else None
    name = "Path • "+(data["text"].replace("\\n"," ").replace("\n"," ")[:28]
                      if data["source"]=="TEXT" else LABELS[data["source"]])
    output = graph.packed(name,pixels,color=color,alpha=mask or color)
    try:
        del pixels
        data["pixels"] = fingerprint(output)
        recipe = path_curve.serialize(surface,knots,data)
        if context.mode=="PAINT_TEXTURE":
            ui.end_paint(context)
        if mask:
            if old and not separate:
                with mask_stack.editing(layer):
                    old.image = output
                    old.path_recipe = recipe
                    old.path_input = source
                idx = layer.mask_index
            else:
                pos = layer.mask_index+1 if mat.spp_target=="EFFECT" else len(layer.masks)
                idx = mask_stack.insert(layer,dict(name=name,image=output,use_alpha=True,
                    blend="MIX",path_recipe=recipe,path_input=source),pos)
            mask_stack.select(context,layer,idx,paint=False)
        else:
            if not old or separate:
                free = not any(row.name==name for row in mat.spp_layers)
                layer = studio.insert(mat,name,"FILL",build=False)
                if free:
                    layer.name = name
            mat.spp_ready = False
            try:
                layer.path_recipe = recipe
                layer.path_input = source
                layer.source = "PATH"
                layer.color = data["color"]
                layer.paint = output if color else None
                layer.coverage = None if color else output
                mat.spp_layer_channel = "color"
                mat.spp_target = "CONTENT" if color else "STROKES"
            finally:
                mat.spp_ready = True
            graph.build(mat)
            studio.focus(context,"LAYER")
        return separate
    except Exception:
        if not output.users:
            bpy.data.images.remove(output)
        raise
