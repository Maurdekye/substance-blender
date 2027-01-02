"""Read a small, unlit sample from the same pass graph as the UV editor."""
from hashlib import sha256
from math import isfinite

import numpy as np

from . import graph, sheet, sheet_render, studio, targets, tools, unified

KEYS = tuple(sheet.CHANNELS)
VECTORS = {"color","glow","normal"}
GRAY = "MASK"


def defaults(mat):
    layer = graph.selected(mat)
    if layer and not layer.folder:
        return {k for k in KEYS if getattr(layer,"use_"+k)} or {"color"}
    return {k for k,(flag,_) in sheet.CHANNELS.items() if graph.get_image(mat,flag)} or {"color"}


def gray_source(ctx,mat):
    if ctx.scene.spp_paint.quick:
        return mat.spp_quick_mask
    if mat.spp_target in {"MASK","EFFECT","CHANNEL"}:
        image = targets.current(mat)[0]
        if not image:
            raise ValueError("Choose a paintable mask or effect")
        if mat.spp_target=="MASK" and mat.spp_preview:
            return sheet.Stack(mat).build("MASK")
        return image


def point(uv):
    u,v = map(float,uv)
    if not (0.<=u<=1. and 0.<=v<=1.):
        raise ValueError("Point inside the UV square")
    return u,v


def normalize(key,rgb):
    if key not in KEYS and key!=GRAY or len(rgb)!=3 or not all(map(isfinite,rgb)):
        raise ValueError("Invalid channel sample")
    if key in VECTORS:
        return tuple(max(0.,min(1.,float(c))) for c in rgb)
    value = sum(float(c)*w for c,w in zip(rgb,(.2126,.7152,.0722)))
    return max(-1. if key=="height" else 0.,min(1.,value))


def collector():
    """Gather direct image hits and composed passes into one short GPU read."""
    import gpu
    info = gpu.types.GPUShaderCreateInfo()
    info.vertex_in(0,"VEC2","corner")
    info.push_constant("VEC2","locationUV")
    info.sampler(0,"FLOAT_2D","sampleMap")
    info.fragment_out(0,"VEC4","result")
    info.vertex_source("void main(){ gl_Position = vec4(2.0*corner-1.0,0.0,1.0); }")
    info.fragment_source("void main(){ result = textureLod(sampleMap,locationUV,0.0); }")
    return gpu.shader.create_from_info(info)


class Probe(sheet_render.Canvas):
    """One pixel per intermediate. Never download an entire 4K paint image."""
    def __init__(self):
        import gpu
        super().__init__()
        self.gather = collector()
        self.packet = sheet_render.corners(self.gather)
        self.row = gpu.types.GPUTexture((len(KEYS),1),format="RGBA32F")
        self.buffer = gpu.types.GPUFrameBuffer(color_slots=(self.row,))
        self.subject = None
        self.fields = {}

    def allocate(self,w,h,count):
        # Keep intermediate attachments when switching to a simpler channel.
        super().allocate(1,1,max(len(self.buffers),count))

    def sample(self,mat,uv,keys=KEYS,*,gray=None):
        import gpu
        uv = point(uv)
        if gray is not None:
            fields = {GRAY:gray}
        else:
            if not keys or not set(keys).issubset(KEYS):
                raise ValueError("Select one or more material channels")
            if mat.session_uid!=self.subject:
                self.subject = mat.session_uid
                self.stack = sheet.Stack(mat)
                self.fields = {}
            for key in keys:
                if key not in self.fields:
                    self.fields[key] = self.stack.build(key)
            fields = {key:self.fields[key] for key in KEYS if key in keys}
        old = gpu.state.blend_get(),gpu.state.depth_test_get(),gpu.state.depth_mask_get()
        try:
            gpu.state.blend_set("NONE")
            gpu.state.depth_test_set("NONE")
            gpu.state.depth_mask_set(False)
            for i,field in enumerate(fields.values()):
                texture = self.compose(field,(1,1),(*uv,0.,0.))
                with self.buffer.bind():
                    self.buffer.viewport_set(i,0,1,1)
                    self.gather.bind()
                    self.gather.uniform_sampler("sampleMap",texture)
                    self.gather.uniform_float("locationUV",(.5,.5) if isinstance(field,sheet.Pass) else uv)
                    self.packet.draw(self.gather)
            data = np.asarray(self.row.read()).ravel(order="K").reshape(len(KEYS),4)
            return {k:normalize(k,v[:3]) for k,v in zip(fields,data)}
        finally:
            # The probe may be discarded before Blender's next redraw.
            if hasattr(gpu.shader,"unbind"):
                gpu.shader.unbind()
            gpu.state.depth_mask_set(old[2])
            gpu.state.depth_test_set(old[1])
            gpu.state.blend_set(old[0])


def validate(values):
    if not values or not set(values).issubset(KEYS):
        raise ValueError("Choose material channels")
    for key,value in values.items():
        rgb = value if key in VECTORS else (value,)*3
        if len(rgb)!=3 or not all(isfinite(c) and (-1. if key=="height" else 0.)<=c<=1. for c in rgb):
            raise ValueError("Sample out of range")


def blank(layer):
    im = layer.coverage
    return (not im.is_dirty and im.packed_file and im.get("_spp_empty_black")
            and sha256(im.packed_file.data).hexdigest()==layer.get("_spp_pick_blank"))


def reusable(mat,values):
    """A new pick must never recolor an earlier dab, even after a save."""
    layer = graph.selected(mat)
    if (not layer or not layer.get("_spp_pick") or mat.spp_target!="STROKES"
            or not layer.coverage or not layer.use_coverage or not layer.visible
            or layer.mask or layer.geometry or layer.paint or layer.finish or layer.adjust
            or layer.opacity!=1. or layer.blend!="MIX"):
        return False
    for key in KEYS:
        if (getattr(layer,"opacity_"+key)!=1. or
                key!="color" and (getattr(layer,"map_"+key) or getattr(layer,"cover_"+key)
                                  or getattr(layer,"blend_"+key)!="MIX")):
            return False
    return (blank(layer) or defaults(mat)==set(values) and all(
        np.array_equal(np.float32(getattr(layer,key)),np.float32(value)) for key,value in values.items()))


def layer_for(mat,values,*,remember=None,name="Sample"):
    """A shared coverage canvas paints the chosen channels in a single dab."""
    validate(values)
    if remember:
        validate(remember)
    rebuild = True
    if reusable(mat,values):
        layer = graph.selected(mat)
        if not blank(layer):
            return layer
        rebuild = defaults(mat)!=set(values)
    else:
        layer = studio.insert(mat,name,"MATERIAL",build=False)
        if layer.coverage.packed_file:
            layer["_spp_pick_blank"] = sha256(layer.coverage.packed_file.data).hexdigest()
    mat.spp_ready = False
    try:
        for key in KEYS:
            setattr(layer,"use_"+key,key in values)
            if key in values:
                setattr(layer,key,values[key])
            elif remember and key in remember:
                setattr(layer,key,remember[key])
        # A sample is an absolute surface value, including signed height.
        layer.blend_height = "MIX"
        layer.blend_normal = "MIX"
        layer["_spp_pick"] = True
    finally:
        mat.spp_ready = True
    if rebuild:
        graph.build(mat)
    else:
        graph.update(mat,mat.spp_index,include_steps=False)
    return layer


def ink(ctx,color):
    paint = ctx.tool_settings.image_paint
    owner = unified.owner(paint,"color")
    if not owner or getattr(owner,"is_editable",True) is False:
        raise ValueError("Select an editable paint brush")
    owner.color = color


def apply(ctx,mat,values,*,force_strokes=False,remember=None,name="Sample"):
    """Change the ink on a paint canvas, or isolate new material strokes."""
    from . import deck
    if not ctx.active_object.data.uv_layers.active:
        raise ValueError("The active mesh needs UVs")
    if len(ctx.active_object.material_slots)>1 and ctx.active_object.data.users>1:
        raise ValueError("Use a single-user mesh to paint multiple material slots")
    if GRAY in values:
        if gray_source(ctx,mat) is None:
            raise ValueError("Select a mask to paint")
        tools.ensure_canvas(ctx,mat)
        ink(ctx,(values[GRAY],)*3)
    else:
        validate(values)
        target = targets.current(mat)[0]
        if (not force_strokes and set(values)=={"color"} and mat.spp_target=="CONTENT"
                and mat.spp_layer_channel=="color" and target):
            tools.ensure_canvas(ctx,mat)
            ink(ctx,values["color"])
        else:
            erase = tools.mode(ctx)=="ERASE"
            layer_for(mat,values,remember=remember,name=name)
            targets.select(ctx,mat,mat.spp_index,"STROKES",paint=True)
            if erase:
                tools.brush_mode(ctx,mat,"ERASE")
            studio.focus(ctx,"LAYER")
    deck.refresh(ctx)
