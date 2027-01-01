"""Typeset user text with Blender's own font, without a renderer or external editor."""
from pathlib import Path
from tempfile import TemporaryDirectory

import json

import blf
import bpy
import imbuf
import numpy as np
from bpy.props import BoolProperty, EnumProperty, FloatProperty, FloatVectorProperty, StringProperty


def plain(value):
    if not isinstance(value,str) or len(value)>256:
        raise ValueError("Use up to 256 characters")
    lines = value.replace("\\n","\n").expandtabs(4).splitlines()
    if not lines or not any(line.strip() for line in lines):
        raise ValueError("Enter text to paint")
    if len(lines)>8:
        raise ValueError("Use up to eight lines")
    return "\n".join(lines)


def buffer_alpha(buffer):
    if hasattr(buffer,"with_buffer"):
        with buffer.with_buffer() as view:
            return np.asarray(view)[:,:,3].astype("f")/255.
    # 5.1 exposes draw_buffer but has no Python buffer access.
    from . import projection
    with TemporaryDirectory(dir=bpy.app.tempdir) as td:
        path = str(Path(td)/"lettering.png")
        imbuf.write(buffer,filepath=path)
        image = bpy.data.images.load(path,check_existing=False)
        try:
            return projection.rgba(image)[:,:,3].copy()
        finally:
            bpy.data.images.remove(image)


def raster(value,side,align="CENTER",spacing=1.2,font=0):
    lines = plain(value).splitlines()
    if not 64<=side<=4096 or align not in {"LEFT","CENTER","RIGHT"}:
        raise ValueError("Unknown lettering size or alignment")
    spacing = min(2.,max(.9,spacing))
    # Render at a bounded working size with room for ascenders and descenders.
    blf.size(font,100)
    width = max(blf.dimensions(font,line)[0] for line in lines)
    height = (len(lines)-1)*spacing*100+106
    target = int(side*.92)
    size = min(1536,max(3,int(100.*target/max(width,height,1.))))
    for _ in range(7):
        blf.size(font,size)
        widths = [blf.dimensions(font,line)[0] for line in lines]
        longest = max(widths)
        if longest<=target:
            break
        size = min(size-1,int(size*target/longest))
        if size<3:
            raise ValueError("Try shorter text or a larger image")
    if longest>side:
        raise ValueError("Text is too long for this image")
    pad = max(4,round(size*.28))
    step = size*spacing
    rows = int(np.ceil(1.48*size+step*(len(lines)-1)))+4
    w = int(np.ceil(longest))+pad*2
    buf = imbuf.new((w,rows))
    try:
        with blf.bind_imbuf(font,buf):
            blf.color(font,1.,1.,1.,1.)
            for i,(line,length) in enumerate(zip(lines,widths)):
                x = pad+round((longest-length)*{"LEFT":0.,"CENTER":.5,"RIGHT":1.}[align])
                y = 2+round(.36*size+(len(lines)-i-1)*step)
                blf.position(font,x,y,0.)
                blf.draw_buffer(font,line)
        coverage = buffer_alpha(buf)
    finally:
        buf.free()
    ys,xs = np.nonzero(coverage>.002)
    if not len(xs):
        raise ValueError("No visible letters in this font")
    cut = coverage[ys.min():ys.max()+1,xs.min():xs.max()+1]
    if max(cut.shape)>side-4:
        scale = (side-4)/max(cut.shape)
        y,x = [((np.arange(max(1,round(n*scale)))+.5)*n/max(1,round(n*scale))).astype(int)
               for n in cut.shape]
        cut = cut[y[:,None],x]
    return np.pad(cut,2)


def square(coverage,side):
    """Preserve the letter shapes in a round brush at any rotation."""
    h,w = coverage.shape
    if max(w,h)>side:
        raise ValueError("Text wider than the brush")
    mask = np.zeros((side,side),"f")
    x,y = (side-w)//2,(side-h)//2
    mask[y:y+h,x:x+w] = coverage
    return mask


def values(item):
    data = item.get("spp_lettering") if item else None
    if isinstance(data,str) and len(data)<4096:
        try:
            saved = json.loads(data)
            if isinstance(saved,dict) and isinstance(saved.get("value"),str):
                return saved
        except ValueError:
            pass
    return {}


def text_brush(value,align,spacing,side):
    from . import preset_import, preset_read
    cfg = dict(width=.24,spacing=1.05,opacity=1.,flow=1.,pressure_size=False,
               pressure_flow=False,scatter=0.,rotation=0.,angle_jitter=0.,follow=False)
    spec = preset_read.Brush(value.splitlines()[0],"","STAMP","DRAW","DataSourceText",
                             dict(value=value,align=align,spacing=spacing),cfg)
    return preset_import.create(spec,side,None)


def decal(value,align,spacing,side,color):
    from . import graph, thumbs
    mask = raster(value,side,align,spacing)
    pixels = np.empty((*mask.shape,4),"f")
    pixels[:,:,:3] = color
    pixels[:,:,3] = mask
    image = graph.packed("Text • "+value.splitlines()[0][:40],pixels,color=True,alpha=True)
    image["_spp_user_stamp"] = True
    thumbs.record_asset(image,pixels)
    image["spp_lettering"] = json.dumps(dict(value=value,align=align,spacing=spacing,
        color=tuple(color)),ensure_ascii=False)
    image.use_fake_user = True
    return image


def use_source(op,item):
    saved = values(item)
    if not saved:
        return
    op.value = saved["value"].replace("\n","\\n")
    if saved.get("align") in ("LEFT","CENTER","RIGHT"):
        op.align = saved["align"]
    if isinstance(saved.get("spacing"),(int,float)):
        op.spacing = saved["spacing"]
    rgb = saved.get("color")
    if isinstance(rgb,list) and len(rgb)==3 and all(isinstance(c,(int,float)) for c in rgb):
        op.color = tuple(rgb)


def preview(op,ctx):
    """One replaceable icon. Never put temporary text images in the active project."""
    from . import thumbs
    if thumbs._icons is None or not op.value.strip():
        return
    # 5.1 needs an intermediate image. Keep that step out of UI callbacks.
    if not hasattr(imbuf.types.ImBuf,"with_buffer"):
        return
    try:
        mask = raster(op.value,192,op.align,op.spacing)
        mask = square(mask,192)
        rgba = np.ones((192,192,4),"f")
        if op.use=="IMAGE":
            rgba[:,:,:3] = op.color
        rgba *= mask[:,:,None]
        key = "spp_lettering_preview"
        pool = thumbs._icons
        icon = pool[key] if key in pool else pool.new(key)
        icon.image_size = (192,192)
        icon.image_pixels_float = rgba.ravel()
    except (ValueError,RuntimeError,TypeError):
        return


class SPP_OT_lettering(bpy.types.Operator):
    bl_idname = "spp.lettering"
    bl_label = "Create Text"
    bl_description = "Type a name, emblem or number. Keep it as a decal, stencil or reusable brush"
    bl_options = {"UNDO"}
    value: StringProperty(name="Text",default="",maxlen=256,options={"SKIP_SAVE","TEXTEDIT_UPDATE"},
                          update=preview)
    use: EnumProperty(name="Use as",items=[("IMAGE","Decal","Place colored lettering"),
        ("STENCIL","Stencil","Paint through letters"),("BRUSH","Brush","Paint text stamps")],
        options={"SKIP_SAVE"},update=preview)
    align: EnumProperty(name="Align",items=[("LEFT","Left",""),("CENTER","Center",""),("RIGHT","Right","")],
                        default="CENTER",update=preview)
    spacing: FloatProperty(name="Line spacing",min=.9,max=2.,default=1.2,update=preview)
    color: FloatVectorProperty(name="Ink",size=3,subtype="COLOR_GAMMA",min=0,max=1,default=(1.,1.,1.),update=preview)
    side: EnumProperty(name="Resolution",items=[(str(n),str(n)+" px","Maximum dimension")
        for n in (256,512,1024,2048)],default="1024")
    place: BoolProperty(name="Start placing now",default=True,options={"SKIP_SAVE"})
    source: StringProperty(options={"HIDDEN","SKIP_SAVE"})

    @classmethod
    def poll(cls,context):
        from . import studio
        return bool(studio.material(context) and context.mode in {"OBJECT","PAINT_TEXTURE"})

    def invoke(self,context,event):
        if self.source:
            data = bpy.data.brushes if self.use=="BRUSH" else bpy.data.images
            use_source(self,data.get((self.source,None)))
        preview(self,context)
        return context.window_manager.invoke_props_dialog(self,width=354,confirm_text="Create")

    def draw(self,context):
        from . import thumbs
        layout = self.layout
        layout.row(align=True).prop(self,"use",expand=True)
        field = layout.row()
        field.activate_init = not bool(self.value)
        field.prop(self,"value",text="",icon="FONT_DATA",placeholder="Name or number")
        if self.value.strip() and thumbs._icons and "spp_lettering_preview" in thumbs._icons:
            row = layout.row()
            row.alignment = "CENTER"
            row.template_icon(icon_value=thumbs._icons["spp_lettering_preview"].icon_id,scale=8.)
        if "\\n" in self.value:
            layout.row(align=True).prop(self,"align",expand=True)
            layout.prop(self,"spacing",slider=True)
        else:
            layout.label(text="Type \\n for a line break")
        if self.use=="IMAGE":
            layout.prop(self,"color")
            layout.prop(self,"place")
        layout.prop(self,"side")
        if self.use=="BRUSH" and int(self.side)>1024:
            layout.label(text="Brush tips use up to 1024 px",icon="INFO")

    def execute(self,context):
        from . import deck, interaction, palette, studio, workspace
        mat = studio.material(context)
        try:
            text = plain(self.value)
            size = int(self.side)
            if self.use=="BRUSH":
                brush = text_brush(text,self.align,self.spacing,min(size,1024))
            else:
                color = self.color if self.use=="IMAGE" else (1.,1.,1.)
                image = decal(text,self.align,self.spacing,size,color)
                mat.spp_stamp = image
        except (ValueError,RuntimeError,TypeError,OSError) as exc:
            self.report({"WARNING"},str(exc)[:160])
            return {"CANCELLED"}
        if context.window and context.screen:
            state = interaction.state(context)
            state["tab"] = self.use
            state["shelf_"+self.use] = 0
        try:
            if self.use=="BRUSH":
                wm = context.window_manager
                wm.spp_brush_category = "ALL"
                wm.spp_brush_search = ""
                cards = palette.entries(context,{},"BRUSH")
                if context.window and context.screen:
                    state["shelf_BRUSH"] = next((i for i,c in enumerate(cards)
                        if c[2]==("ASSET","LOCAL",brush.name)),0)
                palette.select_brush(context,mat,"LOCAL",brush.name)
            elif self.use=="STENCIL":
                palette.select_brush(context,mat,"STENCIL_FILE",str(image.session_uid))
            elif self.place and not bpy.app.background:
                if workspace.viewport(context):
                    bpy.ops.spp.project("INVOKE_DEFAULT",True,mode="DECAL")
                else:
                    bpy.ops.spp.uv_stamp("INVOKE_DEFAULT",True)
        except (ValueError,KeyError,TypeError,RuntimeError,AttributeError) as exc:
            self.report({"WARNING"},"Text saved on the shelf • "+str(exc)[:140])
        deck.refresh(context)
        return {"FINISHED"}
