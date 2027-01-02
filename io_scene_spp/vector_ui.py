"""One preview and scope picker for shelf art, painted fills and brush shapes."""
import json

import bpy
from bpy.props import (BoolProperty, CollectionProperty, EnumProperty, FloatVectorProperty,
                       IntProperty, IntVectorProperty, StringProperty)
import numpy as np

from . import vector_assets as art
from . import vector_shapes as draw

ICON = "spp_vector_preview"
ERRORS = (ValueError,KeyError,TypeError,OSError,RuntimeError,ArithmeticError,IndexError)


def selected(context):
    from . import graph, studio
    mat = studio.material(context)
    layer = graph.selected(mat) if mat else None
    return layer if layer and art.vector(layer.fill_image) else None


def _icon(values):
    from . import thumbs
    pool = thumbs._icons
    if pool is None:
        return
    size = 192
    canvas = np.zeros((size,size,4),np.float32)
    h,w = values.shape[:2]
    x,y = (size-w)//2,(size-h)//2
    tile = canvas[y:y+h,x:x+w]
    tile[:] = values
    tile[:,:,:3] *= tile[:,:,3:4]
    preview = pool[ICON] if ICON in pool else pool.new(ICON)
    preview.image_size = (size,size)
    preview.image_pixels_float = canvas.ravel()


def _source(op,context):
    if op.edit:
        layer = selected(context)
        if not layer:
            raise ValueError("Select a vector fill")
        return art.packed(layer.fill_image)
    if op.source:
        return art.packed(bpy.data.images.get((op.source,None)))
    if not op.filepath:
        raise ValueError("Choose an SVG or AI file")
    return art.disk(bpy.path.abspath(op.filepath)),dict(art.DEFAULTS)


def _fill(ctx,mat,op,image):
    from . import fills, studio, ui
    settings = {"channel":"mask" if op.use=="MASK" else "color"}
    if op.edit:
        layer = selected(ctx)
        saved = json.loads(layer.fill_settings)
        settings = {k:saved[k] for k in fills.KEYS}
    if settings["channel"]=="mask":
        settings["component"] = op.read
    if ctx.mode=="PAINT_TEXTURE":
        ui.end_paint(ctx)
    mat.spp_stamp = image
    if bpy.ops.spp.image_fill(edit=op.edit,use_stamp=True,**settings)!={"FINISHED"}:
        raise ValueError("Unable to create the vector fill")
    studio.focus(ctx,"LAYER")


def _use(ctx,mat,op,image,brush):
    from . import deck, interaction, palette, workspace
    if op.use in {"FILL","MASK"}:
        _fill(ctx,mat,op,image)
        deck.refresh(ctx)
        return
    if ctx.window and ctx.screen:
        state = interaction.state(ctx)
        state["tab"] = op.use
        state["shelf_"+op.use] = 0
    if op.use!="BRUSH":
        mat.spp_stamp = image
    try:
        if op.use=="BRUSH":
            wm = ctx.window_manager
            wm.spp_brush_category = "ALL"
            wm.spp_brush_search = ""
            if ctx.window and ctx.screen:
                items = palette.entries(ctx,{},"BRUSH")
                state["shelf_BRUSH"] = next((i for i,row in enumerate(items)
                                            if row[2]==("ASSET","LOCAL",brush.name)),0)
            if not bpy.app.background:
                palette.select_brush(ctx,mat,"LOCAL",brush.name)
        elif not bpy.app.background:
            if op.use=="STENCIL":
                palette.select_brush(ctx,mat,"STENCIL_FILE",str(image.session_uid))
            elif op.place:
                if workspace.viewport(ctx):
                    bpy.ops.spp.project("INVOKE_DEFAULT",True,mode="DECAL")
                else:
                    bpy.ops.spp.uv_stamp("INVOKE_DEFAULT",True)
    except ERRORS as exc:
        op.report({"WARNING"},"Artwork saved on shelf • "+str(exc)[:120])
    deck.refresh(ctx)


class SPP_VectorItem(bpy.types.PropertyGroup):
    enabled: BoolProperty(default=True,name="Include")
    index: IntProperty()


class SPP_OT_vector(bpy.types.Operator):
    bl_idname = "spp.vector_art"
    bl_label = "Vector Artwork"
    bl_description = "Choose an artboard, crop and visible paths. Keep the original curves in this blend"
    bl_options = {"UNDO"}

    filepath: StringProperty(subtype="FILE_PATH",options={"HIDDEN","SKIP_SAVE"})
    filter_glob: StringProperty(default="*.svg;*.ai",options={"HIDDEN"})
    source: StringProperty(options={"HIDDEN","SKIP_SAVE"})
    edit: BoolProperty(default=False,options={"HIDDEN","SKIP_SAVE"})
    use: EnumProperty(name="Use as",items=[
        ("FILL","Fill","New color fill"),("MASK","Mask","Mask on a new fill"),
        ("IMAGE","Decal","Place colored artwork"),("STENCIL","Stencil","Paint through artwork"),
        ("BRUSH","Brush","Create a paint stamp")],default="FILL",options={"SKIP_SAVE"})
    place: BoolProperty(name="Start placing now",default=True,options={"SKIP_SAVE"})
    board: IntProperty(name="Artboard",min=1,max=128,default=1,options={"SKIP_SAVE"})
    resolution: EnumProperty(name="Resolution",items=[
        ("AUTO","Auto","Match the texture set or use 512 pixels for a brush"),
        ("ASSET","Asset","Use the document size"),("CUSTOM","Custom","Choose pixel dimensions")],
        options={"SKIP_SAVE"})
    custom: IntVectorProperty(name="Pixels",size=2,min=1,max=4096,default=(1024,1024),options={"SKIP_SAVE"})
    square: BoolProperty(name="Square aspect ratio",default=True,options={"SKIP_SAVE"})
    area: EnumProperty(name="Crop to",items=[("ASSET","Asset bounds",""),("CUSTOM","Custom area","")],
                       options={"SKIP_SAVE"})
    start: FloatVectorProperty(name="Top left",size=2,options={"SKIP_SAVE"})
    end: FloatVectorProperty(name="Bottom right",size=2,default=(512,512),options={"SKIP_SAVE"})
    read: EnumProperty(name="Read",items=[("A","Alpha","Use transparency as the brush shape"),
        ("LUMA","Brightness","Read brightness multiplied by alpha")],options={"SKIP_SAVE"})
    scope: BoolProperty(name="Choose paths",options={"SKIP_SAVE"})
    show_hidden: BoolProperty(name="Include hidden",options={"SKIP_SAVE"})
    page: IntProperty(name="Page",min=1,max=1024,options={"SKIP_SAVE"})
    search: StringProperty(name="Search",maxlen=80,options={"SKIP_SAVE","TEXTEDIT_UPDATE"})
    items: CollectionProperty(type=SPP_VectorItem,options={"HIDDEN","SKIP_SAVE"})

    @classmethod
    def poll(cls,context):
        from . import studio
        return bool(studio.material(context) and context.mode in {"OBJECT","PAINT_TEXTURE"})

    def _select(self,options):
        self.board = min(self.board,len(self._doc.boards))
        self._page = self._doc.boards[self.board-1]
        self._last = self.board
        self.start = (0.,0.)
        self.end = self._page.width,self._page.height
        if options.get("crop") is not None:
            self.start,self.end = options["crop"][:2],options["crop"][2:]
        self.items.clear()
        skip = set(options.get("exclude",()))
        for i,shape in enumerate(self._page.shapes):
            item = self.items.add()
            item.name = shape.label
            item.index = i
            item.enabled = i not in skip
        self.page = 1
        self.search = ""

    def _values(self):
        return dict(board=self.board,resolution=self.resolution,custom=tuple(self.custom),
                    square=self.square,crop=(*self.start,*self.end) if self.area=="CUSTOM" else None,
                    exclude=tuple(item.index for item in self.items if not item.enabled),
                    show_hidden=self.show_hidden,read=self.read)

    def _size(self,ctx):
        from . import studio
        return 512 if self.use in {"BRUSH","STENCIL"} else int(studio.material(ctx).spp_size)

    def _prepare(self,ctx,restore):
        self._art,values = _source(self,ctx)
        data,ext,label,names = self._art
        self._doc = art.document(data,ext,names)
        if restore:
            if self.edit:
                self.use = "MASK" if json.loads(selected(ctx).fill_settings)["channel"]=="mask" else "FILL"
            for key in ("board","resolution","custom","square","read","show_hidden"):
                setattr(self,key,values[key])
            self.area = "CUSTOM" if values["crop"] is not None else "ASSET"
            self._select(values)
        self._preview_key = None

    def invoke(self,context,event):
        if not (self.filepath or self.source or self.edit):
            self._browsing = True
            context.window_manager.fileselect_add(self)
            return {"RUNNING_MODAL"}
        try:
            self._prepare(context,bool(self.source or self.edit))
            if not hasattr(self,"_page"):
                self._select({})
            self.check(context)
        except ERRORS as exc:
            self.report({"ERROR"},str(exc)[:180])
            return {"CANCELLED"}
        return context.window_manager.invoke_props_dialog(self,width=418,confirm_text="Apply")

    def check(self,context):
        if not hasattr(self,"_doc"):
            return False
        if self.board!=self._last:
            self._select({})
        values = self._values()
        key = (values,self.use)
        refresh = key!=self._preview_key
        if refresh:
            self._preview_key = key
            self._warning = ""
            try:
                px = art.render(self._art,values,self._size(context),preview=192)
                if self.use in {"BRUSH","MASK","STENCIL"}:
                    alpha = art.coverage(px,values)
                    px[:,:,:3] = 1.
                    px[:,:,3] = alpha
                if not px[:,:,3].any():
                    self._warning = "No visible artwork in crop"
                _icon(px)
            except ERRORS as exc:
                self._warning = str(exc)[:84]
        return True

    def draw(self,context):
        from . import thumbs
        if not hasattr(self,"_doc"):
            return
        layout = self.layout
        if self.edit:
            layout.label(text="Apply as a copy. Previous layer stays hidden.",icon="DUPLICATE")
        else:
            layout.row(align=True).prop(self,"use",expand=True)
        row = layout.row()
        left = row.column()
        if thumbs._icons and ICON in thumbs._icons and not self._warning:
            left.template_icon(icon_value=thumbs._icons[ICON].icon_id,scale=6.)
        else:
            left.label(text="No preview",icon="IMAGE_DATA")
        right = row.column(align=True)
        right.label(text=self._art[2],icon="CURVE_DATA")
        if len(self._doc.boards)>1:
            right.prop(self,"board",text="Artboard of "+str(len(self._doc.boards)))
            right.label(text=self._page.name)
        right.prop(self,"resolution",text="")
        if self.resolution=="CUSTOM":
            right.row(align=True).prop(self,"custom",text="")
        w,h = draw.dimensions(self._page,self.resolution,self._size(context),self.custom)
        if self.use in {"BRUSH","STENCIL"} and max(w,h)>2048:
            right.label(text="Brush size limited to 2048 px")
        else:
            right.label(text=f"{w} × {h} px")
        if self.use=="IMAGE":
            right.prop(self,"place")
        elif self.use in {"BRUSH","MASK","STENCIL"}:
            right.row(align=True).prop(self,"read",expand=True)
        row = layout.row(align=True)
        row.prop(self,"area",text="")
        if self.area=="ASSET":
            row.prop(self,"square")
        else:
            layout.row(align=True).prop(self,"start")
            layout.row(align=True).prop(self,"end")
        total = len(self.items)
        used = sum(item.enabled for item in self.items)
        row = layout.row()
        row.prop(self,"scope",text=f"Scope   ·   {used} of {total} paths",
                 icon="TRIA_DOWN" if self.scope else "TRIA_RIGHT",emboss=False)
        if any(s.hidden for s in self._page.shapes):
            row.prop(self,"show_hidden")
        if self.scope:
            box = layout.box()
            items = [item for item in self.items if self.search.casefold() in item.name.casefold()]
            pages = max(1,(len(items)+7)//8)
            if total>8:
                row = box.row(align=True)
                row.prop(self,"search",text="",icon="VIEWZOOM",placeholder="Find path")
                if pages>1:
                    row.prop(self,"page",text="Page of "+str(pages))
            start = (min(self.page,pages)-1)*8
            for item in items[start:start+8]:
                row = box.row()
                row.enabled = self.show_hidden or not self._page.shapes[item.index].hidden
                row.prop(item,"enabled",text=item.name)
            if not items:
                box.label(text="No matching paths")
        if self._warning:
            layout.label(text=self._warning,icon="ERROR")
        for warning in self._doc.warnings[:2]:
            layout.label(text=warning,icon="INFO")

    def execute(self,context):
        if getattr(self,"_browsing",False) and not bpy.app.background:
            result = bpy.ops.spp.vector_art("INVOKE_DEFAULT",True,filepath=self.filepath,use=self.use)
            return {"FINISHED"} if "RUNNING_MODAL" in result else result
        from . import studio
        mat = studio.material(context)
        image = brush = None
        previous = mat.spp_stamp
        try:
            if not hasattr(self,"_doc"):
                self._prepare(context,False)
            values = self._values()
            limit = 2048 if self.use in {"BRUSH","STENCIL"} else 4096
            pixels = art.render(self._art,values,self._size(context),limit)
            if not pixels[:,:,3].any():
                raise ValueError("No visible paths in crop")
            if self.use in {"BRUSH","MASK","STENCIL"} and not art.coverage(pixels,values).any():
                raise ValueError("Empty coverage. Try Alpha or a different crop")
            image = art.make(self._art,values,pixels,shelf=True)
            if self.use=="BRUSH":
                brush = art.brush(self._art,values,pixels,image)
            _use(context,mat,self,image,brush)
            if self._doc.warnings:
                self.report({"WARNING"},self._doc.warnings[0])
            return {"FINISHED"}
        except ERRORS as exc:
            mat.spp_stamp = previous
            if image is not None and image.users<=int(image.use_fake_user):
                bpy.data.images.remove(image)
            self.report({"WARNING"},str(exc)[:180])
            return {"CANCELLED"}


class SPP_FH_vector(bpy.types.FileHandler):
    bl_idname = "SPP_FH_vector"
    bl_label = "Painter Vector Artwork"
    bl_import_operator = "spp.vector_art"
    bl_file_extensions = ".svg;.ai"

    @classmethod
    def poll_drop(cls,context):
        return bool(context.area and context.area.type in {"VIEW_3D","IMAGE_EDITOR"} and
                    SPP_OT_vector.poll(context))


CLASSES = (SPP_VectorItem,SPP_OT_vector,SPP_FH_vector)
