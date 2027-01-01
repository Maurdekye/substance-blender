"""Flat decals on the first UV tile. Coordinates are independent of editor zoom."""
import math

import bpy
import numpy as np
from bpy.props import BoolProperty

from . import deck, graph, projection, stamp_preview, studio, workspace


def frame(region,xy,size,width,angle):
    center = region.view2d.region_to_view(*xy)
    if not all(0 <= t <= 1 for t in center):
        raise ValueError("Point inside the UV tile")
    if width <= 0 or min(size) <= 0:
        raise ValueError("Choose a readable image")
    return projection.frame_at((*center,0.),(0.,0.,1.),(0.,1.,0.),width,width*size[1]/size[0],1.,angle)


def bounds(box):
    center,axes = box
    dx,dy = np.linalg.inv(axes[:2,:2]).T*.5
    half = abs(dx)+abs(dy)
    return np.clip(center[:2]-half,0,1), np.clip(center[:2]+half,0,1)


def rasterize(source,size,box):
    if not 1 <= size <= 4096:
        raise ValueError("Choose a canvas up to 4096 px")
    center,axes = box
    lo,hi = bounds(box)
    x0,y0 = np.floor(lo*size).astype(int)
    x1,y1 = np.ceil(hi*size).astype(int)
    out = np.zeros((size,size,4),np.float32)
    x = (np.arange(x0,x1)[None,:]+.5)/size-center[0]
    for start in range(y0,y1,64):
        y = (np.arange(start,min(start+64,y1))[:,None]+.5)/size-center[1]
        s,t = (a[0]*x+a[1]*y+.5 for a in axes[:2])
        j,i = np.nonzero((s>=0)&(t>=0)&(s<=1)&(t<=1))
        if len(i):
            uv = np.column_stack((s[j,i],t[j,i]))
            out[j+start,i+x0] = projection.sample(source,uv,alpha=True)
    if not out[:,:,3].any():
        raise ValueError("No decal pixels here. Try a larger decal inside the UV tile")
    return out


def shader():
    import gpu
    io = gpu.types.GPUStageInterfaceInfo("spp_flat_stamp")
    io.smooth("VEC2","uv")
    info = gpu.types.GPUShaderCreateInfo()
    info.vertex_in(0,"VEC2","pos")
    info.vertex_in(1,"VEC2","texCoord")
    info.vertex_out(io)
    info.sampler(0,"FLOAT_2D","source")
    info.fragment_out(0,"VEC4","outputColor")
    info.vertex_source("""
        void main() {
            uv = texCoord;
            gl_Position = vec4(pos,0.0,1.0);
        }
    """)
    info.fragment_source("""
        void main() {
            if (any(greaterThan(abs(uv - vec2(0.5)),vec2(0.5)))) discard;
            outputColor = texture(source,uv);
        }
    """)
    return gpu.shader.create_from_info(info)


class Preview:
    def __init__(self):
        self.shader = self.texture = None
        self.disabled = False

    def draw(self,region,image,box):
        from gpu_extras.batch import batch_for_shader
        import gpu
        if self.disabled or box is None:
            return
        old = gpu.state.blend_get(),gpu.state.depth_test_get(),gpu.state.depth_mask_get()
        try:
            if self.shader is None:
                self.shader,self.texture = shader(),stamp_preview.texture(image)
            start = np.array(region.view2d.region_to_view(0,0))
            end = np.array(region.view2d.region_to_view(region.width,region.height))
            if np.any(end<=start):
                return
            lo,hi = bounds(box)
            coords = np.asarray([lo,(hi[0],lo[1]),hi,(lo[0],hi[1])])
            center,axes = box
            uv = (coords-center[:2])@axes[:2,:2].T+.5
            ndc = 2*(coords-start)/(end-start)-1
            sh = self.shader
            batch = batch_for_shader(sh,"TRIS",{"pos":ndc.astype(np.float32),"texCoord":uv.astype(np.float32)},indices=((0,1,2),(0,2,3)))
            gpu.state.blend_set("ALPHA")
            gpu.state.depth_test_set("NONE")
            gpu.state.depth_mask_set(False)
            sh.bind()
            sh.uniform_sampler("source",self.texture)
            batch.draw(sh)
        except Exception as exc:
            self.disabled = True
            print("Painter UV decal preview:",exc)
        finally:
            gpu.state.blend_set(old[0])
            gpu.state.depth_test_set(old[1])
            gpu.state.depth_mask_set(old[2])


def area(ctx):
    if ctx.area and ctx.area.type=="IMAGE_EDITOR":
        return ctx.area
    return next((a for a in ctx.screen.areas if a.type=="IMAGE_EDITOR"),None)


def reposition(mat,index,box,data):
    from . import projectors,channels
    mat.spp_index = index
    channels.duplicate(mat,replace_projection=data)
    layer,old = mat.spp_layers[index],mat.spp_layers[index+1]
    old.visible = False
    layer.visible = True
    projectors.remember(layer,old.stamp,box)
    mat.spp_target = "CONTENT"
    mat.spp_layer_channel = "color"
    mat.spp_preview = False


class SPP_OT_uv_stamp(bpy.types.Operator):
    bl_idname = "spp.uv_stamp"
    bl_label = "Place on UV Tile"
    bl_description = "Click in the UV view. Wheel resizes, Shift-wheel rotates, Esc cancels"
    bl_options = {"UNDO","BLOCKING"}
    edit: BoolProperty(name="Reposition as a copy",options={"SKIP_SAVE"})

    @classmethod
    def poll(cls,ctx):
        return bool(studio.material(ctx) and ctx.mode in {"PAINT_TEXTURE","OBJECT"})

    def model(self):
        ctx = bpy.context
        if self.box and ctx.screen==self.screen and ctx.active_object==self.obj:
            self.split.draw(ctx,self.obj,self.image,self.box,"UV_DECAL","BOTH")

    def overlay(self):
        ctx = bpy.context
        if ctx.area!=self.area:
            return
        self.preview.draw(ctx.region,self.image,self.box)
        from . import drawkit
        r = ctx.region
        p = drawkit.Page(r.width,r.height,ctx.preferences.system.ui_scale)
        msg = "Click to place   •   Wheel size   •   Shift wheel turn   •   Esc cancel"
        width = min(461,p.w-16)
        p.rect((p.w-width)*.5,p.h-76,width,30,drawkit.FIELD,7)
        p.text(p.w*.5,p.h-61,msg,drawkit.INK,12,width-12,"CENTER")
        p.paint(drawkit.Cache(),r.as_pointer())

    def invoke(self,ctx,event):
        from . import interface,projectors
        self.area = area(ctx)
        if not self.area or self.area.spaces.active.use_image_pin:
            self.report({"WARNING"},"Open an unpinned Split or 2D view to place a UV decal")
            return {"CANCELLED"}
        self.region = next(r for r in self.area.regions if r.type=="WINDOW")
        self.mat = studio.material(ctx)
        self.subject = interface.subject(ctx)
        layer = graph.selected(self.mat)
        self.image = self.mat.spp_stamp
        self.width,self.angle = self.mat.spp_width,self.mat.spp_angle
        if self.edit:
            if not layer or layer.source!="UV_DECAL" or not layer.paint:
                return {"CANCELLED"}
            self.image = layer.stamp
            _,axes = projectors.stored(layer)
            self.width = 1./max(1e-6,np.linalg.norm(axes[0]))
            self.angle = math.atan2(axes[0,1],axes[0,0])
        if not self.image or not min(self.image.size):
            self.report({"WARNING"},"Select a decal image first")
            return {"CANCELLED"}
        self.factor = 1.
        self.box = None
        self.preview,self.split = Preview(),stamp_preview.Preview()
        self.screen,self.obj = ctx.screen,ctx.active_object
        self.model_handler = bpy.types.SpaceView3D.draw_handler_add(self.model,(),"WINDOW","POST_VIEW")
        self.handler = bpy.types.SpaceImageEditor.draw_handler_add(self.overlay,(),"WINDOW","POST_PIXEL")
        ctx.window.cursor_modal_set("CROSSHAIR")
        self.area.tag_redraw()
        ctx.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def cancel(self,ctx):
        if self.handler is not None:
            bpy.types.SpaceImageEditor.draw_handler_remove(self.handler,"WINDOW")
            bpy.types.SpaceView3D.draw_handler_remove(self.model_handler,"WINDOW")
            self.handler = self.model_handler = None
            ctx.window.cursor_modal_restore()
        self.preview = self.split = None
        deck.refresh(ctx)

    def modal(self,ctx,event):
        from . import interaction,interface,ui
        if (event.type in {"ESC","RIGHTMOUSE","WINDOW_DEACTIVATE"} or
                interface.subject(ctx)!=self.subject):
            self.cancel(ctx)
            return {"CANCELLED"}
        if event.type not in {"MOUSEMOVE","WHEELUPMOUSE","WHEELDOWNMOUSE","LEFTMOUSE"}:
            return {"RUNNING_MODAL"}
        try:
            self.box = None
            deck.refresh(ctx)
            if event.type.startswith("WHEEL"):
                self.factor,_,self.angle = projection.wheel(event,self.factor,1.,self.angle)
            r = self.region
            xy = event.mouse_x-r.x,event.mouse_y-r.y
            if (not (0<=xy[0]<r.width and 0<=xy[1]<r.height)
                    or interaction.blocked(ctx,r,*xy)
                    or not all(0<=t<=1 for t in r.view2d.region_to_view(*xy))):
                return {"RUNNING_MODAL"}
            self.box = frame(r,xy,self.image.size,self.width*self.factor,self.angle)
            if event.type=="LEFTMOUSE" and event.value=="PRESS":
                mat = self.mat
                size = graph.selected(mat).paint.size[0] if self.edit else int(mat.spp_size)
                data = rasterize(projection.rgba(self.image),size,self.box)
                ui.end_paint(ctx)
                if self.edit:
                    reposition(mat,mat.spp_index,self.box,data)
                else:
                    projection.commit(mat,self.image,data,self.box,"UV_DECAL")
                workspace.sync(ctx)
                studio.focus(ctx,"LAYER")
                self.cancel(ctx)
                return {"FINISHED"}
        except Exception as exc:
            self.cancel(ctx)
            self.report({"WARNING"},str(exc)[:170])
            return {"CANCELLED"}
        return {"RUNNING_MODAL"}
