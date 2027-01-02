"""Shader graph for a Painter snapshot plus non-destructive Blender layers."""
import re
import bpy
import numpy as np
from bpy.props import (BoolProperty, FloatProperty, FloatVectorProperty,
                       StringProperty, EnumProperty, PointerProperty, IntProperty, CollectionProperty)

from .textures import CHANNELS
from . import folders, blending, thumbs, modes as mixing

# property, UI label, cache flag, default, Principled BSDF socket
CHANNEL_INFO = (
    ("color", "Base Color", 1, (0.8, 0.8, 0.8), "Base Color"),
    ("rough", "Roughness", 128, 0.5, "Roughness"),
    ("metal", "Metallic", 8192, 0.0, "Metallic"),
    ("height", "Height", 2, 0.0, None),
    ("glow", "Emission", 16, (0.0, 0.0, 0.0), "Emission Color"),
    ("alpha", "Opacity", 8, 1.0, "Alpha"),
    ("normal", "Normal", 4194304, (.5,.5,1.), None),
    ("ao", "Ambient Occlusion", 8388608, 1.0, None),
)
MODES = [(v,k,"") for v,k in (("MIX","Normal"),("MULTIPLY","Multiply"),
          ("ADD","Add"),("SUBTRACT","Subtract"),("SCREEN","Screen"),("OVERLAY","Overlay"),
          ("DARKEN","Darken"),("LIGHTEN","Lighten"),("DIFFERENCE","Difference"),
          ("DIVIDE","Divide"),("DODGE","Dodge"),("BURN","Burn"),("SOFT_LIGHT","Soft Light"),
          ("HUE","Hue"),("SATURATION","Saturation"),("COLOR","Color"),("VALUE","Value"))]


def selected(mat):
    if 0 <= mat.spp_index < len(mat.spp_layers):
        return mat.spp_layers[mat.spp_index]


def refresh(layer, context):
    mat = layer.id_data
    if mat.spp_ready:
        # Avoid writing every node of a large stack for a single slider drag.
        path=layer.path_from_id()
        match=re.fullmatch(r"spp_layers\[(\d+)\](?:\.masks\[(\d+)\])?",path)
        if not match:
            update(mat)
        elif match[2] is not None:
            update_step(mat.node_tree.nodes,f"SPP {match[1]} item {match[2]} ",layer)
        else:
            update(mat,int(match[1]),include_steps=False)


def rebuild(layer, context):
    mat = layer.id_data
    if mat.spp_ready:
        build(mat)


MASK_MODES=[(k,n,"") for k,n in (("MIX","Replace"),("MULTIPLY","Multiply"),
            ("ADD","Add"),("SUBTRACT","Subtract"),("SCREEN","Screen"),
            ("DARKEN","Darken"),("LIGHTEN","Lighten"),("DIFFERENCE","Difference"))]


def rewire(item,context):
    """Changing a mask blend must not recreate the other layers or their paint nodes."""
    mat = item.id_data
    if not mat.spp_ready:
        return
    match = re.fullmatch(r"spp_layers\[(\d+)\]\.masks\[\d+\]",item.path_from_id())
    if match:
        rebuild_mask(mat.spp_layers[int(match[1])])
    else:
        build(mat)
    if context and getattr(context,"scene",None):
        from . import targets
        if targets.session(context,mat) and mat.spp_target=="EFFECT":
            targets.connect(context,mat)


def update_selection(item,context):
    from .id_select import update
    update(item,context)


class SPP_Mask(bpy.types.PropertyGroup):
    id_image: PointerProperty(type=bpy.types.Image)
    id_colors: StringProperty(name="Colors",options={"HIDDEN"},update=update_selection)
    id_tolerance: FloatProperty(name="Tolerance",min=0,max=1,default=.01,subtype="FACTOR",update=update_selection)
    id_hardness: FloatProperty(name="Hardness",min=0,max=1,default=.85,subtype="FACTOR",update=update_selection)
    id_value: FloatProperty(name="Output value",min=0,max=1,default=1.,subtype="FACTOR",update=update_selection)
    id_background: EnumProperty(name="Background",items=[
        ("BLACK","Black","Unselected pixels are black"), ("GRAY","Gray","Unselected pixels are 50% gray"),
        ("WHITE","White","Unselected pixels are white"),
        ("TRANSPARENT","Transparent","Keep the mask underneath where no ID matches")],
        default="BLACK",update=update_selection)
    path_recipe: StringProperty(options={"HIDDEN"})
    path_input: PointerProperty(type=bpy.types.Image)
    solid: BoolProperty(name="Grayscale fill",update=rewire)
    value: FloatProperty(name="Grayscale",min=0,max=1,default=.5,subtype="FACTOR",update=refresh)
    live: BoolProperty(name="Live levels",update=rewire)
    use_alpha: BoolProperty(name="Use image alpha",update=rewire)
    black: FloatProperty(name="Input black",min=0,max=1,default=0,update=refresh)
    white: FloatProperty(name="Input white",min=0,max=1,default=1,update=refresh)
    gamma: FloatProperty(name="Gamma",min=.01,max=20,soft_min=.1,soft_max=4,default=1,update=refresh)
    floor: FloatProperty(name="Output black",min=0,max=1,default=0,update=refresh)
    ceiling: FloatProperty(name="Output white",min=0,max=1,default=1,update=refresh)
    recipe: StringProperty(options={"HIDDEN"})
    anchor: StringProperty()
    image: PointerProperty(type=bpy.types.Image,update=rebuild)
    visible: BoolProperty(name="Visible",default=True,update=refresh)
    opacity: FloatProperty(name="Strength",min=0,max=1,default=1,subtype="FACTOR",update=refresh)
    blend: EnumProperty(name="Combine",items=MASK_MODES+mixing.MASK_EXTRA,default="MULTIPLY",update=rewire)
    invert: BoolProperty(name="Invert",update=refresh)


PROJECT_FACES=[("VISIBLE","First surface","Block hidden pixels using all faces of this mesh in the projector box"),
               ("FRONT","Front-facing","All front-facing surfaces in the box"),
               ("BOTH","Both sides","Include back-facing and overlapping surfaces")]


def step_changed(layer, context):
    from .targets import step_changed as changed
    changed(layer, context)


def color_changed(layer,context):
    from . import color_links
    color_links.changed(layer,context)


def filter_changed(layer,context):
    from . import color_links
    color_links.filter_changed(layer,context)


class SPP_Layer(bpy.types.PropertyGroup):
    path_recipe: StringProperty(options={"HIDDEN"})
    path_input: PointerProperty(type=bpy.types.Image)
    anchor_id: StringProperty()
    color_link: StringProperty(options={"HIDDEN"})
    color_perceptive: BoolProperty(options={"HIDDEN"},update=filter_changed)
    marked: BoolProperty(name="Selected",options={"SKIP_SAVE"})
    original_index: IntProperty(default=-1)
    unpacked: BoolProperty(default=False)
    original_uid: StringProperty()
    mask_recipe: StringProperty(options={"HIDDEN"})
    show_links: BoolProperty(name="Link another mask")
    masks: CollectionProperty(type=SPP_Mask)
    mask_index: IntProperty(min=0, update=step_changed)
    visible: BoolProperty(name="Visible",default=True,update=refresh)
    opacity: FloatProperty(name="Opacity",min=0,max=1,default=1,subtype="FACTOR",update=refresh)
    blend: EnumProperty(name="Color blend",items=MODES+mixing.EXTRA,update=rebuild)
    coverage: PointerProperty(type=bpy.types.Image,update=rebuild)
    use_coverage: BoolProperty(name="Use strokes",default=True,update=refresh)
    paint: PointerProperty(type=bpy.types.Image,update=rebuild)
    mask: PointerProperty(type=bpy.types.Image,update=rebuild)
    invert: BoolProperty(name="Invert mask",update=refresh)
    use_mask: BoolProperty(name="Use mask",default=True,update=refresh)
    geometry_rule: StringProperty(options={"HIDDEN"})
    geometry_count: IntProperty(min=0,options={"HIDDEN"})
    geometry_total: IntProperty(min=0,options={"HIDDEN"})
    geometry: PointerProperty(type=bpy.types.Image,update=rebuild)
    use_geometry: BoolProperty(name="Use geometry mask",default=True,update=refresh)
    finish: StringProperty()
    finish_tile: PointerProperty(type=bpy.types.Image)
    finish_normal: PointerProperty(type=bpy.types.Image)
    finish_flags: IntProperty()
    finish_detail: BoolProperty(name="Material detail",default=True,update=rebuild,
        description="Enable generated detail on channels without a painted image")
    finish_tint: FloatVectorProperty(name="Accent",size=3,subtype="COLOR",min=0,max=1,
                                     default=(.5,.5,.5),update=refresh)
    print_a: FloatVectorProperty(name="Second dye",size=3,subtype="COLOR",min=0,max=1,update=refresh)
    print_b: FloatVectorProperty(name="Third dye",size=3,subtype="COLOR",min=0,max=1,update=refresh)
    finish_scale: FloatVectorProperty(name="Tiles",size=2,min=.001,max=8192,soft_max=32,
                                      default=(1.,1.),update=refresh)
    finish_offset: FloatVectorProperty(name="Offset",size=2,default=(0.,0.),update=refresh)
    finish_density: FloatProperty(name="Pattern scale",min=.01,max=128,soft_max=12,default=1.,update=refresh)
    finish_rotation: FloatProperty(name="Rotation",default=0,subtype="ANGLE",update=refresh)
    finish_mix: FloatProperty(name="Accent",default=1,min=0,max=1,update=refresh)
    finish_variation: FloatProperty(name="Color variation",default=.22,min=0,max=1,update=refresh)
    finish_amplitude: FloatProperty(name="Height range",default=.1,min=0,max=1,precision=3,update=refresh)
    finish_spread: FloatProperty(name="Roughness variation",default=.2,min=0,max=1,update=refresh)
    finish_normal_mix: FloatProperty(name="Normal strength",default=.5,min=0,max=1,update=refresh)
    finish_ao: FloatProperty(name="Occlusion depth",default=.3,min=0,max=1,update=refresh)
    source: StringProperty()
    folder: BoolProperty()
    light_normals: PointerProperty(type=bpy.types.Image,update=rebuild)
    light_ao: PointerProperty(type=bpy.types.Image,update=rebuild)
    light_enable: BoolProperty(name="Baked lighting",default=True,update=refresh)
    light_amount: FloatProperty(name="Strength",default=1,min=0,max=1,update=refresh)
    light_occlusion: FloatProperty(name="Occlusion",default=1,min=0,max=1,update=refresh)
    light_exposure: FloatProperty(name="Exposure",default=0,min=-8,max=8,update=refresh)
    light_reflection: FloatProperty(name="Reflection",default=.022,min=0,max=.15,precision=3,update=refresh)
    light_yaw: FloatProperty(name="Rotation",default=0,subtype="ANGLE",update=refresh)
    light_tilt: FloatProperty(name="Tilt",default=0,subtype="ANGLE",update=refresh)
    folded: BoolProperty(name="Collapse folder")
    depth: IntProperty(min=0)
    note: StringProperty()
    reference: PointerProperty(type=bpy.types.Image,update=rebuild)
    follow_edits: BoolProperty(name="Follow edits", default=False, update=rebuild,
        description="Fade the saved correction on changed pixels. Keep it on untouched areas")
    retain_detail: BoolProperty(name="Saved detail", default=True, update=refresh,
        description="Toggle all frozen corrections. Turn off to see the raw reconstruction")
    stamp: PointerProperty(type=bpy.types.Image)
    projector: PointerProperty(type=bpy.types.Object)
    placement: FloatVectorProperty(size=12)
    fill_image: PointerProperty(type=bpy.types.Image)
    fill_settings: StringProperty(options={"HIDDEN"})
    project_faces: EnumProperty(name="Project onto",items=PROJECT_FACES,default="FRONT")
    project_gain: FloatProperty(name="Image opacity",default=1,min=0,max=1)
    match: FloatProperty(name="Saved color correction",default=1,min=0,max=1,update=refresh)
    adjust: BoolProperty(name="Adjust color",default=False,update=rebuild)
    hue: FloatProperty(name="Hue",default=.5,min=0,max=1,update=filter_changed)
    saturation: FloatProperty(name="Saturation",default=1,min=0,max=2,update=filter_changed)
    value: FloatProperty(name="Value",default=1,min=0,max=2,update=filter_changed)
    show_controls: BoolProperty(name="Channel strengths")
    for key, label, flag, default, socket in CHANNEL_INFO:
        if key!="color":
            __annotations__["map_"+key]=PointerProperty(type=bpy.types.Image,update=rebuild)
            __annotations__["cover_"+key]=PointerProperty(type=bpy.types.Image,update=rebuild)
            __annotations__["reference_"+key]=PointerProperty(type=bpy.types.Image,update=rebuild)
            __annotations__["match_"+key]=FloatProperty(name=label+" correction", min=0, max=1,
                                                         default=1, update=refresh, subtype="FACTOR")
            modes=blending.NORMAL_MODES if key=="normal" else MODES if key=="glow" else MODES[:-4]
            if key!="normal":
                modes=modes+mixing.EXTRA
            __annotations__["blend_"+key]=EnumProperty(name=label+" blend",items=modes,default="MIX",
                                                        update=rebuild)
        __annotations__["opacity_"+key]=FloatProperty(name=label+" strength",min=0,max=1,default=1,update=refresh)
        __annotations__["use_"+key] = BoolProperty(name=label,default=key=="color",update=rebuild)
        if isinstance(default,tuple):
            __annotations__[key] = FloatVectorProperty(
                name=label,subtype="COLOR",size=3,min=0,max=1,default=default,
                update=color_changed if key=="color" else refresh)
        else:
            __annotations__[key] = FloatProperty(
                name=label,min=-1 if key=="height" else 0,max=1,default=default,update=refresh)


def packed(name, values, color=False, floating=False, alpha=False):
    h,w = values.shape[:2]
    image = bpy.data.images.new(name,width=w,height=h,alpha=alpha,float_buffer=floating)
    try:
        if not color:
            image.colorspace_settings.name = 'Non-Color'
        image.pixels.foreach_set(np.ascontiguousarray(values,dtype=np.float32).ravel())
        image.update()
        image.pack()
        thumbs.record(image, values)
        return image
    except Exception:
        bpy.data.images.remove(image)
        raise


def make_image(name, size, value=None):
    rgba = np.empty((size,size,4),dtype=np.float32)
    rgba[:] = (0,0,0,0) if value is None else (value,value,value,1)
    image = packed(name,rgba,color=value is None,alpha=value is None)
    if value is None:
        image["_spp_empty_paint"] = True
    elif value >= .5:
        image["spp_white_mask"] = True
    elif value==0:
        image["_spp_empty_black"] = True
    return image


def convert(name, flag, data, cap, directx, *, format_id=None):
    h,w,channels = data.shape
    # lib-sampler.glsl adds the unpainted fraction of the channel's
    # background to premultiplied samples. This is linear, so resolve it
    # after filtering and defer quantization until the Blender image.
    background = {8:1.,128:.3,8388608:1.}.get(flag)
    dtype = data.dtype
    step = max(1,(max(w,h)+cap-1)//cap)
    if format_id is not None and flag in (1,16,4194304):
        from . import cache_view
        if w%step or h%step:
            raise ValueError("Unsupported non-divisible preview dimensions")
        if flag==4194304:
            rgba = cache_view.normals(data,step,directx)
            return packed(name,rgba,floating=dtype!=np.uint8)
        srgb = format_id==cache_view.SRGB8_ALPHA8
        rgba = cache_view.color(data,step,srgb=srgb,
                                background=cache_view.NEUTRAL if flag==1 else 0.)
        return packed(name,rgba,color=True,floating=not srgb)
    if step>1:
        # Box filtering in bounded row batches to avoid an additional full float copy.
        if h % step or w % step:
            raise ValueError("Unsupported non-divisible preview dimensions")
        smaller = np.empty((h//step,w//step,channels),dtype=dtype if background is None else np.float32)
        for y in range(0,h,step*64):
            rows = data[y:y+64*step].reshape(-1,step,w//step,step,channels)
            # Add entire stripes in row-major order. NumPy's general multi-axis
            # reduction is costly on these short interleaved RG / RGBA rows.
            block = np.zeros((len(rows),w//step,channels),dtype=np.float32)
            for dy in range(step):
                for dx in range(step):
                    block += rows[:,dy,:,dx,:]
            block /= step*step
            if dtype.kind=='u' and background is None:
                np.rint(block,out=block)
            smaller[y//step:y//step+len(block)] = block
        data = smaller
    rgba = np.ones((*data.shape[:2],4),dtype=np.float32)
    rgba[:,:,:3] = data[:,:,:3] if channels==4 else data[:,:,:1]
    scale = 1.
    if dtype.kind=='u':
        scale = 1/np.iinfo(dtype).max
        rgba[:,:,:3] *= scale
    elif not np.isfinite(data).all():
        raise ValueError("Invalid floating point pixels")
    if background is not None:
        # RG scalar maps use G for coverage. Honor A for RGBA maps.
        for y in range(0,len(data),128):
            strip = rgba[y:y+128,:,:3]
            coverage = data[y:y+128,:,-1:].astype(np.float32)
            strip[:] = strip[:,:,:1] + background * (1. - coverage * scale)
            np.clip(strip,0.,1.,out=strip)
    elif flag==4194304:
        if channels!=4:
            raise ValueError("Expected four components for normal data")
        if directx:
            rgba[:,:,1] = 1 - rgba[:,:,1]
        rgba[data[:,:,3]==0,:3] = (0.5,0.5,1)
    return packed(name,rgba,color=flag in (1,16),floating=dtype!=np.uint8)


def node(tree, kind, name, x, y, label=""):
    n = tree.nodes.new("ShaderNode"+kind)
    n.name = name
    n.label = label
    n.location = (x,y)
    return n


def initialize(mat, images, diffuse):
    mat.use_nodes = True
    tree = mat.node_tree
    tree.nodes.clear()
    bsdf = node(tree,"BsdfPrincipled","SPP Surface",0,0)
    output = node(tree,"OutputMaterial","SPP Output",320,0)
    tree.links.new(bsdf.outputs[0],output.inputs["Surface"])
    mat.spp_diffuse = diffuse
    for i,(flag,image) in enumerate(images.items()):
        tex = node(tree,"TexImage",f"SPP Cache {flag}",-1200,500-i*320,
                   "Saved • "+CHANNELS[flag])
        tex.image = image
        tex.select = False
    mat.spp_ready = True
    build(mat)


def get_image(mat, flag):
    n = mat.node_tree.nodes.get(f"SPP Cache {flag}")
    return n.image if n else None


def as_rgba(value):
    if isinstance(value,(float,int)):
        return (value,value,value,1)
    return (*value,1)


def wire_masks(layer,p,x,mask,add,link,pending):
    result=mask.outputs["Color"]
    for j,item in enumerate(layer.masks):
        if not (item.image or item.anchor or item.live or item.solid):
            continue
        prefix=p+f"item {j} "
        y=1400+420*j
        inv=add("Invert",prefix+"invert",x+210,y)
        if item.live:
            levels=add("MapRange",prefix+"levels",x-520,y)
            levels.clamp=True
            link(result,levels.inputs[0])
            curve=add("Math",prefix+"gamma",x-290,y)
            curve.operation="POWER"
            link(levels.outputs[0],curve.inputs[0])
            ramp=add("Math",prefix+"output",x-65,y)
            ramp.operation="MULTIPLY_ADD"
            link(curve.outputs[0],ramp.inputs[0])
            link(ramp.outputs[0],inv.inputs["Color"])
        elif item.solid:
            fill=add("Value",prefix+"fill",x-60,y,item.name)
            link(fill.outputs[0],inv.inputs["Color"])
        elif item.anchor:
            pending.append((item,inv.inputs["Color"]))
        else:
            raw=add("TexImage",prefix+"image",x-60,y,item.name)
            raw.image=item.image
            link(raw.outputs["Color"],inv.inputs["Color"])
        combine=add("MixRGB",prefix+"mix",x+410,y,item.name)
        combine.use_clamp=True
        if item.image and item.use_alpha and not (item.anchor or item.live or item.solid):
            alpha=add("Math",prefix+"alpha",x+200,y+195)
            alpha.operation="MULTIPLY"
            link(raw.outputs["Alpha"],alpha.inputs[0])
            link(alpha.outputs[0],combine.inputs[0])
        link(result,combine.inputs[1])
        link(inv.outputs[0],combine.inputs[2])
        mixing.connect(add,link,prefix,x-460,y+510,combine,item.blend)
        result=combine.outputs[0]
    return result


def rebuild_mask(layer):
    """Replace one mask branch, retaining other layers and links to its output."""
    mat=layer.id_data
    i=next(i for i,it in enumerate(mat.spp_layers) if it==layer)
    tree=mat.node_tree
    p=f"SPP {i} "
    mask=tree.nodes.get(p+"mask")
    invert=tree.nodes.get(p+"invert")
    if not mask or not invert or not layer.mask:
        build(mat)
        return
    for old in list(tree.nodes):
        if old.name.startswith(p+"item ") and old.get("spp_mixer"):
            tree.nodes.remove(old)

    def add(kind,key,x,y,label=""):
        n=node(tree,kind,key,x,y,label)
        n["spp_mixer"]=True
        n.select=False
        return n

    mask.image=layer.mask
    pending=[]
    source=wire_masks(layer,p,-1000-620*i,mask,add,tree.links.new,pending)
    tree.links.new(source,invert.inputs["Color"])
    if pending:
        from . import anchors
        anchors.sockets(tree,pending,mat)
    update(mat,i)


def mode(layer,key):
    if key=="color":
        return layer.blend
    if key=="normal":
        return "MIX"
    return getattr(layer,"blend_"+key)


def backdrop(root,key,default):
    if key=="rough":
        return .3
    if key=="color":
        if root.get("shader_backdrop"):
            from .cache_view import NEUTRAL
            return (NEUTRAL,)*3
        if root.get("vector_backdrop"):
            return (0.,0.,0.)
    return default


def build(mat):
    """Rebuild the owned mixer only. Source textures and output nodes persist."""
    from . import color_links, detail, lighting, surface
    color_links.sync(mat)
    tree = mat.node_tree
    bsdf = tree.nodes.get("SPP Surface")
    if not bsdf:
        raise ValueError("Missing SPP Surface node")
    link = tree.links.new
    for old in list(tree.nodes):
        if old.get("spp_mixer"):
            tree.nodes.remove(old)

    def add(kind, key, x, y, label=""):
        n = node(tree,kind,key,x,y,label)
        n["spp_mixer"] = True
        n.select = False
        return n

    start = -1000 - 620*len(mat.spp_layers)
    chain = {}
    for i, (key, _, flag, default, socket) in enumerate(CHANNEL_INFO):
        tex = tree.nodes.get(f"SPP Cache {flag}")
        if tex:
            tex.location = (start-380,-350*i)
            chain[key] = tex.outputs[0]
        else:
            fallback = add("RGB","SPP fallback "+key,start-300,-350*i,key.title())
            fallback.outputs[0].default_value = as_rgba(mat.spp_diffuse if key=="color" else default)
            chain[key] = fallback.outputs[0]

    pending=[]
    starts={}
    below={}
    for i,layer in enumerate(mat.spp_layers):
        if layer.folder:
            starts.setdefault(folders.end(mat.spp_layers,i)-1,[]).append(i)
    for i in reversed(range(len(mat.spp_layers))):
        for folder in starts.get(i,()):
            below[folder]=chain.copy()
            if mat.spp_layers[folder].source=="REBUILD":
                # Reconstruct against a neutral base. The folder's visibility
                # controls the comparison against the original cached channels.
                for k,(key,_,_,default,_) in enumerate(CHANNEL_INFO):
                    base=add("RGB",f"SPP {folder} base {key}",-1550-620*i,2200+k*215)
                    value = backdrop(mat.spp_layers[folder],key,default)
                    base.outputs[0].default_value=as_rgba(value)
                    chain[key]=base.outputs[0]
        layer = mat.spp_layers[i]
        x = -1000-620*i
        p = f"SPP {i} "
        factor = add("Math",p+"factor",x+240,370,layer.name)
        factor.operation = 'MULTIPLY'
        factor.inputs[0].default_value = 1
        factor.inputs[1].default_value = 1
        image = None
        generated = surface.shader(layer,p,x,add,link) if layer.finish_tile else {}
        separate = not layer.folder and any(getattr(layer,"cover_"+k) for k,*_ in CHANNEL_INFO[1:])
        if layer.paint:
            image = add("TexImage",p+"paint",x-60,540,layer.name)
            image.image = layer.paint
            if not separate:
                link(image.outputs["Alpha"],factor.inputs[0])
        if layer.mask:
            mask = add("TexImage",p+"mask",x-60,970,"Mask • "+layer.name)
            mask.image = layer.mask
            result=wire_masks(layer,p,x,mask,add,link,pending)
            invert = add("Invert",p+"invert",x+240,970)
            link(result,invert.inputs["Color"])
            use = add("MixRGB",p+"use",x+240,760)
            use.inputs[1].default_value = (1,1,1,1)
            link(invert.outputs[0],use.inputs[2])
            link(use.outputs[0],factor.inputs[1])
        alpha=factor.outputs[0]
        if layer.coverage:
            texture=add("TexImage",p+"coverage",x-60,1910,layer.name+" • Strokes")
            texture.image=layer.coverage
            reveal=add("MixRGB",p+"enable strokes",x+240,1880)
            reveal.inputs[1].default_value=(1,1,1,1)
            link(texture.outputs[0],reveal.inputs[2])
            product=add("Math",p+"stroke product",x+450,660)
            product.operation="MULTIPLY"
            link(alpha,product.inputs[0])
            link(reveal.outputs[0],product.inputs[1])
            alpha=product.outputs[0]
        if layer.geometry:
            parts=add("TexImage",p+"geometry",x-60,2280,layer.name+" • Geometry")
            parts.image=layer.geometry
            gate=add("MixRGB",p+"use geometry",x+240,2270)
            gate.inputs[1].default_value=(1,1,1,1)
            link(parts.outputs[0],gate.inputs[2])
            product=add("Math",p+"geometry product",x+450,2120)
            product.operation="MULTIPLY"
            link(alpha,product.inputs[0])
            link(gate.outputs[0],product.inputs[1])
            alpha=product.outputs[0]
        opacity = add("Math",p+"opacity",x+450,370)
        opacity.operation = 'MULTIPLY'
        link(alpha,opacity.inputs[0])
        for row, (key,label,flag,*_) in enumerate(CHANNEL_INFO):
            if layer.folder:
                if below[i][key]==chain[key] and not (key=="color" and (layer.light_normals or layer.adjust)):
                    continue
            elif not getattr(layer,"use_"+key):
                continue
            mix = add("MixRGB",p+key,x+170,-350*row,layer.name+" • "+label)
            weight=add("Math",p+"weight "+key,x-40,-350*row,label+" strength")
            weight.operation="MULTIPLY"
            amount=opacity.outputs[0]
            if separate:
                # Polygon fills, brush actions and erasures can address
                # different channels. Each still respects the layer mask.
                cover=getattr(layer,"cover_"+key,None)
                if cover:
                    tex=add("TexImage",p+"cover "+key,x-660,-350*row,label+" strokes")
                    tex.image=cover
                    strokes=tex.outputs[0]
                else:
                    strokes=image.outputs["Alpha"] if image else None
                if strokes is not None:
                    gate=add("Math",p+"gate "+key,x-240,-350*row,label+" coverage")
                    gate.operation="MULTIPLY"
                    link(strokes,gate.inputs[0])
                    link(amount,gate.inputs[1])
                    amount=gate.outputs[0]
            link(amount,weight.inputs[0])
            link(weight.outputs[0],mix.inputs[0])
            if layer.folder:
                link(below[i][key],mix.inputs[1])
                raw=chain[key]
                if key=="color":
                    raw=lighting.filter_color(layer,p,x,raw,add,link)
                if layer.source=="REBUILD":
                    raw=detail.socket(tree,layer,p,key,flag,row,raw,x,add,link)
                link(raw,mix.inputs[2])
            else:
                link(chain[key],mix.inputs[1])
                source=generated.get(key) or (image if key=="color" else None)
                if key!="color" and getattr(layer,"map_"+key):
                    source=add("TexImage",p+"map "+key,x-340,-350*row,layer.name+" • "+label)
                    source.image=getattr(layer,"map_"+key)
                if key=="color" and layer.adjust:
                    adjust=add("HueSaturation",p+"adjust",x-280,160,layer.name)
                    if source:
                        link(source.outputs[0],adjust.inputs["Color"])
                    source=adjust
                if key=="height" and not source:
                    # Negative constants are clamped by color socket defaults.
                    source=add("Value",p+"signed height",x-260,-1040,label)
                if key=="normal" and layer.blend_normal!="MIX":
                    if not source:
                        source=add("RGB",p+"detail normal",x-260,-2430,label)
                    combined=blending.combine(add,link,p,x,layer.blend_normal,chain[key],source.outputs[0])
                    link(combined,mix.inputs[2])
                elif source:
                    link(source.outputs[0],mix.inputs[2])
            mixing.connect(add,link,p+key+" ",x-530,-3600-row*650,mix,mode(layer,key))
            chain[key] = mix.outputs[0]

    if pending:
        from . import anchors
        anchors.sockets(tree,pending,mat)
    for row,(key,_,flag,_,socket) in enumerate(CHANNEL_INFO):
        # A stable named tap per channel for texture export, before lighting.
        port=tree.nodes.new("NodeReroute")
        port.name="SPP result "+key
        port.location=(-500,-350*row)
        port["spp_mixer"]=True
        port.select=False
        link(chain[key],port.inputs[0])
        if socket:
            link(port.outputs[0],bsdf.inputs[socket])
    if mat.spp_display_ao:
        ao=add("MixRGB","SPP display AO",-260,220)
        ao.blend_type="MULTIPLY"
        ao.inputs[0].default_value=1
        link(chain["color"],ao.inputs[1])
        link(chain["ao"],ao.inputs[2])
        link(ao.outputs[0],bsdf.inputs["Base Color"])
    bsdf.inputs["Emission Strength"].default_value = 1
    tangent = add("NormalMap","SPP tangent",-300,-2100)
    link(chain["normal"],tangent.inputs["Color"])
    bump = add("Bump","SPP bump",-370,-1090)
    bump.inputs["Distance"].default_value = 0.002
    link(chain["height"],bump.inputs["Height"])
    link(tangent.outputs[0],bump.inputs["Normal"])
    link(bump.outputs[0],bsdf.inputs["Normal"])
    update(mat)
    if mat.spp_preview:
        if selected(mat) and selected(mat).mask:
            mask_preview(mat,None)
        else:
            mat.spp_preview=False
    elif mat.spp_display_channel!="LIT" or mat.spp_edit_quick:
        mask_preview(mat,None)


def mask_preview(mat,context):
    if not mat.spp_ready:
        return
    tree=mat.node_tree
    out=tree.nodes.get("SPP Output")
    surface=tree.nodes.get("SPP Surface")
    if not out or not surface:
        return
    preview=tree.nodes.get("SPP mask preview")
    if preview:
        tree.nodes.remove(preview)
    remap=tree.nodes.get("SPP signed preview")
    if remap:
        tree.nodes.remove(remap)
    mesh=tree.nodes.get("SPP mesh preview")
    if mesh:
        tree.nodes.remove(mesh)
    mask=tree.nodes.get(f"SPP {mat.spp_index} invert")
    if mat.spp_preview and mask:
        preview=node(tree,"Emission","SPP mask preview",0,440)
        preview["spp_mixer"]=True
        tree.links.new(mask.outputs[0],preview.inputs["Color"])
        surface=preview
    elif mat.spp_display_channel!="LIT":
        key=mat.spp_display_channel
        if key=="MESH" and mat.spp_mesh_index<len(mat.spp_mesh_maps):
            src=node(tree,"TexImage","SPP mesh preview",-310,440)
            src["spp_mixer"]=True
            src.select=False
            entry=mat.spp_mesh_maps[mat.spp_mesh_index]
            src.image=entry.image
            if entry.usage==0:
                src.interpolation="Closest"
        elif key=="STROKES":
            prefix=f"SPP {mat.spp_index} "
            src=(tree.nodes.get(prefix+"cover "+mat.spp_layer_channel)
                 or tree.nodes.get(prefix+"coverage") or tree.nodes.get(prefix+"paint"))
        else:
            src=tree.nodes.get("SPP result "+key)
        if src:
            color=src.outputs["Alpha"] if key=="STROKES" and src.name.endswith(" paint") else src.outputs[0]
            if key=="height":
                remap=node(tree,"Math","SPP signed preview",-235,440)
                remap["spp_mixer"]=True
                remap.operation="MULTIPLY_ADD"
                remap.inputs[1].default_value=.5
                remap.inputs[2].default_value=.5
                tree.links.new(color,remap.inputs[0])
                color=remap.outputs[0]
            preview=node(tree,"Emission","SPP mask preview",0,440,key.title())
            preview["spp_mixer"]=True
            tree.links.new(color,preview.inputs["Color"])
            surface=preview
    from .quick import overlay
    surface=overlay(tree,mat,surface)
    tree.links.new(surface.outputs[0],out.inputs["Surface"])


def update_step(nodes,prefix,item):
    mix=nodes.get(prefix+"mix")
    if mix:
        nodes[prefix+"invert"].inputs[0].default_value=float(item.invert)
        if mix.blend_type!=mixing.native(item.blend):
            mix.blend_type=mixing.native(item.blend)
        strength=item.opacity if item.visible else 0.
        if prefix+"alpha" in nodes:
            nodes[prefix+"alpha"].inputs[1].default_value=strength
        else:
            mix.inputs[0].default_value=strength
        if prefix+"fill" in nodes:
            nodes[prefix+"fill"].outputs[0].default_value=item.value
        if prefix+"levels" in nodes:
            levels=nodes[prefix+"levels"]
            levels.inputs[1].default_value=item.black
            levels.inputs[2].default_value=max(item.white,item.black+1e-5)
            nodes[prefix+"gamma"].inputs[1].default_value=1/item.gamma
            ramp=nodes[prefix+"output"]
            ramp.inputs[1].default_value=item.ceiling-item.floor
            ramp.inputs[2].default_value=item.floor


def update(mat,index=None,include_steps=True):
    from . import stack_tools, detail, lighting, surface
    solo=stack_tools.solo_bounds(mat)
    nodes = mat.node_tree.nodes
    for i,layer in enumerate(mat.spp_layers):
        if index is not None and index!=i:
            continue
        p = f"SPP {i} "
        if p+"opacity" not in nodes:
            continue
        nodes[p+"opacity"].inputs[1].default_value = layer.opacity if stack_tools.is_visible(layer,i,solo) else 0
        if p+"use geometry" in nodes:
            nodes[p+"use geometry"].inputs[0].default_value=float(layer.use_geometry)
        if p+"enable strokes" in nodes:
            nodes[p+"enable strokes"].inputs[0].default_value=float(layer.use_coverage)
        if p+"invert" in nodes:
            nodes[p+"invert"].inputs[0].default_value = float(layer.invert)
            nodes[p+"use"].inputs[0].default_value = float(layer.use_mask)
            if include_steps:
                for j,item in enumerate(layer.masks):
                    prefix=p+f"item {j} "
                    update_step(nodes,prefix,item)
        if layer.folder:
            lighting.update(nodes,p,layer)
        elif layer.finish_tile:
            surface.update(nodes,p,layer)
        adjust=nodes.get(p+"adjust")
        if adjust:
            from . import color_links
            use_hsl = color_links.perceptive(layer) and not adjust.inputs["Color"].is_linked
            adjust.inputs["Color"].default_value=as_rgba(color_links.color(layer) if use_hsl else layer.color)
            adjust.inputs["Hue"].default_value=.5 if use_hsl else layer.hue
            adjust.inputs["Saturation"].default_value=1. if use_hsl else layer.saturation
            adjust.inputs["Value"].default_value=1. if use_hsl else layer.value
        for key,*_ in CHANNEL_INFO:
            if layer.source=="REBUILD":
                detail.set_correction(nodes, layer, p, key)
            mix = nodes.get(p+key)
            if mix:
                weight=nodes.get(p+"weight "+key)
                if weight:
                    weight.inputs[1].default_value=getattr(layer,"opacity_"+key)
                mix.blend_type = mixing.native(mode(layer,key))
                value=as_rgba(getattr(layer,key))
                constant=nodes.get(p+key+" uniform")
                if constant:
                    constant.outputs[0].default_value=value
                mix.inputs[2].default_value=value
                if key=="height" and p+"signed height" in nodes:
                    nodes[p+"signed height"].outputs[0].default_value=layer.height
                if key=="normal" and p+"detail normal" in nodes:
                    nodes[p+"detail normal"].outputs[0].default_value=value


def add_layer(mat, name, paint=None, mask=None,folder=False):
    mat.spp_ready = False
    try:
        layer = mat.spp_layers.add()
        layer.name = name
        layer.folder = folder
        layer.paint = paint
        layer.mask = mask
        mat.spp_layers.move(len(mat.spp_layers)-1,0)
        mat.spp_index = 0
        mat.spp_target = "CONTENT"
        mat.spp_layer_channel = "color"
        mat.spp_preview = False
    finally:
        mat.spp_ready = True
    build(mat)
    return mat.spp_layers[0]
