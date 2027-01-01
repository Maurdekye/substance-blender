"""Project an image into UV space, preserving the target's topology and rig."""
import math
import bpy
import numpy as np
from bpy.props import BoolProperty, EnumProperty, StringProperty
from bpy_extras.io_utils import ImportHelper
from bpy_extras import view3d_utils as views
from mathutils import Vector

from .workspace import viewport
from . import graph


def rgba(image):
    width,height=image.size
    if min(width,height)<=0 or max(width,height)>8192:
        raise ValueError("Choose an image up to 8192 px per side")
    result=np.empty((height,width,4),np.float32)
    image.pixels.foreach_get(result.ravel())
    return result


def sample(src, uv):
    """Bilinear samples in Blender's bottom-up pixel order."""
    shape=np.array((src.shape[1],src.shape[0]))
    xy=(uv*shape-0.5).clip(0,shape-1)
    x,y=xy.astype(np.int32).T
    dx,dy=(xy-np.stack((x,y),axis=1)).T[:,:,None]
    x2,y2=np.minimum(x+1,shape[0]-1),np.minimum(y+1,shape[1]-1)
    return ((1-dy)*((1-dx)*src[y,x]+dx*src[y,x2])+
            dy*((1-dx)*src[y2,x]+dx*src[y2,x2]))


def geometry(mesh,index,selected=False):
    if not mesh.uv_layers.active:
        raise ValueError("Target has no active UV map")
    mesh.calc_loop_triangles()
    ts=mesh.loop_triangles
    loops=np.empty((len(ts),3),np.int32)
    ts.foreach_get("loops",loops.ravel())
    faces=np.empty(len(ts),np.int32)
    ts.foreach_get("polygon_index",faces)
    slots=np.empty(len(mesh.polygons),np.int32)
    mesh.polygons.foreach_get("material_index",slots)
    include=slots[faces]==index
    if selected:
        choice=np.empty(len(mesh.polygons),bool)
        mesh.polygons.foreach_get("select",choice)
        include &= choice[faces]
    loops=loops[include]
    uv=np.empty((len(mesh.loops),2),np.float32)
    mesh.uv_layers.active.uv.foreach_get("vector",uv.ravel())
    vertex=np.empty(len(mesh.loops),np.int32)
    mesh.loops.foreach_get("vertex_index",vertex)
    co=np.empty((len(mesh.vertices),3),np.float32)
    mesh.vertices.foreach_get("co",co.ravel())
    return co[vertex[loops]],uv[loops].astype(np.float64)


def fragments(uv,size):
    """Yield pixel coordinates and barycentric weights in memory-bounded strips."""
    tri=uv*size-0.5
    lo=np.ceil(tri.min(0)).clip(0,size).astype(int)
    hi=np.floor(tri.max(0)).clip(-1,size-1).astype(int)
    if np.any(hi<lo):
        return
    (x0,y0),(x1,y1),(x2,y2)=tri
    det=(y1-y2)*(x0-x2)+(x2-x1)*(y0-y2)
    if abs(det)<1e-10:
        return
    x=np.arange(lo[0],hi[0]+1)[None,:]
    for start in range(lo[1],hi[1]+1,64):
        y=np.arange(start,min(hi[1]+1,start+64))[:,None]
        a=((y1-y2)*(x-x2)+(x2-x1)*(y-y2))/det
        b=((y2-y0)*(x-x2)+(x0-x2)*(y-y2))/det
        c=1-a-b
        j,i=np.nonzero((a>=-1e-7)&(b>=-1e-7)&(c>=-1e-7))
        if len(i):
            yield j+start,i+lo[0],np.stack((a[j,i],b[j,i],c[j,i]),axis=1)


class Occlusion:
    """Visibility along the projector axis within its slab, across all slots."""
    def __init__(self,mesh,axes):
        from mathutils.bvhtree import BVHTree
        mesh.calc_loop_triangles()
        xyz=np.empty((len(mesh.vertices),3),np.float32)
        mesh.vertices.foreach_get("co",xyz.ravel())
        indices=np.empty((len(mesh.loop_triangles),3),np.int32)
        mesh.loop_triangles.foreach_get("vertices",indices.ravel())
        self.tree=BVHTree.FromPolygons(xyz.tolist(),indices.tolist(),all_triangles=True)
        forward=Vector(np.linalg.inv(axes)[:,2])
        self.depth=forward.length
        self.axis=forward.normalized()
        self.bias=max(self.depth*1e-5,1e-7,float(np.max(np.abs(xyz)))*5e-7)
        self.offset=self.axis*self.bias

    def visible(self,points,z):
        distances=(.5-z)*self.depth-self.bias
        result=np.ones(len(points),bool)
        cast=self.tree.ray_cast
        for i,(p,d) in enumerate(zip(points,distances)):
            if d>0 and cast(Vector(p)+self.offset,self.axis,float(d))[2] is not None:
                result[i]=False
        return result


def rasterize(mesh, index, size, src=None, frame=None, mode="SELECTION",faces="FRONT",gain=1.):
    """Frame maps object coordinates to projector u, v, signed depth.
    Limit projection to a depth slab with optional front-surface occlusion.
    """
    positions,uv=geometry(mesh,index,mode=="SELECTION")
    if not len(uv):
        raise ValueError("No eligible faces on the active material")
    if mode!="SELECTION":
        center,axes=frame
        proj=(positions-center)@axes.T
        proj[:,:,:2]+=0.5
        face_normals=np.cross(positions[:,1]-positions[:,0],positions[:,2]-positions[:,0])
        visible=(np.ones(len(uv),bool) if faces=="BOTH" else (face_normals@axes[2])>0)
        visible &= np.all(proj.max(1)>[0,0,-.5],axis=1)
        visible &= np.all(proj.min(1)<[1,1,.5],axis=1)
        uv,proj=uv[visible],proj[visible]
        positions=positions[visible]
        guard=Occlusion(mesh,axes) if faces=="VISIBLE" else None
    output=np.zeros((size,size,4),np.float32)
    if mode!="DECAL":
        output[:,:,3]=1
    hits=0
    for k,tri in enumerate(uv):
        for y,x,weights in fragments(tri,size):
            if mode=="SELECTION":
                output[y,x,:3]=1
                hits+=len(y)
                continue
            local=weights@proj[k]
            ok=(np.abs(local[:,2])<=.5)&(local[:,:2]>=0).all(1)&(local[:,:2]<=1).all(1)
            if not ok.any():
                continue
            if guard:
                ok[ok]=guard.visible(weights[ok]@positions[k],local[ok,2])
                if not ok.any():
                    continue
            sampled=sample(src,local[ok,:2])
            sampled[:,3]*=gain
            y,x=y[ok],x[ok]
            if mode=="DECAL":
                output[y,x]=sampled
                hits+=np.count_nonzero(sampled[:,3])
            else:
                value=sampled[:,3:4]
                if mode=="LUMA":
                    value=value*(sampled[:,:3]@np.array([.2126,.7152,.0722]))[:,None]
                output[y,x,:3]=value
                hits+=np.count_nonzero(value)
    if not hits:
        raise ValueError("Nothing projected. Check the active material, UVs, size and stencil channel.")
    return output


def frame_at(center,normal,up,width,height,depth,angle):
    z=Vector(normal).normalized()
    x=Vector(up).cross(z)
    if x.length<1e-6:
        x=z.orthogonal()
    x.normalize()
    y=z.cross(x)
    c,s=math.cos(angle),math.sin(angle)
    u=(c*x+s*y)/width
    v=(c*y-s*x)/height
    return np.array(center),np.array((u,v,z/depth))


def place(obj, mesh, frame, mode):
    mat=obj.active_material
    image=mat.spp_stamp
    if image is None:
        raise ValueError("Load a decal or stencil first")
    size=int(mat.spp_size)
    data=rasterize(mesh,obj.active_material_index,size,rgba(image),frame,mode,mat.spp_project_faces)
    if mode=="DECAL":
        out=graph.packed("Decal • "+image.name,data,color=True,alpha=True)
        layer=graph.add_layer(mat,"Decal • "+image.name,paint=out)
    else:
        mask=graph.packed("Stencil • "+image.name,data)
        out=graph.make_image("Stencil paint",size)
        layer=graph.add_layer(mat,"Stencil • "+image.name,paint=out,mask=mask)
    layer.source=mode
    layer.project_faces=mat.spp_project_faces
    from .projectors import remember
    remember(layer,image,frame)
    return layer


class SPP_OT_image(bpy.types.Operator,ImportHelper):
    bl_idname="spp.load_image"
    bl_label="Load Decal or Stencil"
    bl_options={"UNDO"}
    filter_glob: StringProperty(default="*.png;*.tga;*.jpg;*.jpeg;*.tif;*.tiff;*.bmp;*.webp",options={"HIDDEN"})

    def execute(self,context):
        mat=context.active_object.active_material
        image=None
        try:
            image=bpy.data.images.load(self.filepath,check_existing=False)
            if not min(image.size) or max(image.size)>8192:
                raise ValueError("Choose a readable image, maximum size 8192 px")
            image.pack()
            image["_spp_user_stamp"]=True
            if image.size[0]*image.size[1]<=2048**2:
                from . import thumbs
                thumbs.record(image,rgba(image))
            mat.spp_stamp=image
            return {"FINISHED"}
        except Exception as exc:
            if image:
                bpy.data.images.remove(image)
            self.report({"ERROR"},str(exc))
            return {"CANCELLED"}


class SPP_OT_project(bpy.types.Operator):
    bl_idname="spp.project"
    bl_label="Place on Surface"
    bl_description="Click a face of the active material. Wheel resizes, Shift+wheel rotates. Esc cancels"
    bl_options={"UNDO","BLOCKING"}
    mode: EnumProperty(items=[("DECAL","Decal",""),("LUMA","Brightness stencil",""),
                              ("ALPHA","Alpha stencil","")])

    edit: BoolProperty(name="Reposition as a copy",options={"SKIP_SAVE"})

    @classmethod
    def poll(cls,context):
        o=context.active_object
        return bool(o and o.type=="MESH" and o.active_material and o.active_material.spp_ready
                    and context.mode in {"OBJECT","PAINT_TEXTURE"} and viewport(context) is not None)

    def invoke(self,context,event):
        from . import stamp_preview, targets
        self.area=viewport(context)
        self.region=next(r for r in self.area.regions if r.type=='WINDOW')
        self.view=self.area.spaces.active.region_3d
        self.obj=context.active_object
        self.mat=self.obj.active_material
        layer=graph.selected(self.mat)
        self.image=layer.stamp if self.edit and layer else self.mat.spp_stamp
        if not self.image or not min(self.image.size):
            self.report({"WARNING"},"Select a decal image")
            return {"CANCELLED"}
        self.slot=self.obj.active_material_index
        self.index=self.mat.spp_index
        self.resume=targets.session(context,self.mat) and context.mode=="PAINT_TEXTURE"
        self.target=self.mat.spp_target
        self.preview_mask=self.mat.spp_preview
        self.faces=self.mat.spp_project_faces
        self.gain=1.
        self.angle=self.mat.spp_angle
        self.width=self.mat.spp_width
        self.depth=self.mat.spp_depth
        if self.edit:
            if not layer or not layer.stamp or layer.source not in {"DECAL","LUMA","ALPHA"}:
                self.report({"WARNING"},"Select a placed decal or projected stencil")
                return {"CANCELLED"}
            self.mode=layer.source
            self.faces=layer.project_faces
            self.gain=layer.project_gain
            self.angle=0.
            axes=np.asarray(layer.placement[3:]).reshape(3,3)
            extent=np.ptp(np.asarray(self.obj.bound_box),axis=0).max()
            if extent>1e-9 and np.linalg.norm(axes[0])>1e-9 and np.linalg.norm(axes[2])>1e-9:
                self.width=1./(extent*np.linalg.norm(axes[0]))
                self.depth=np.linalg.norm(axes[0])/np.linalg.norm(axes[2])
        if context.mode=="PAINT_TEXTURE":
            from .ui import end_paint
            end_paint(context)
        self.mat.spp_preview=False
        self.factor=1.
        self.outline=[]
        self.frame=None
        self.preview=stamp_preview.Preview()
        self.feedback="Move onto "+self.mat.spp_set
        self.handler=bpy.types.SpaceView3D.draw_handler_add(self.draw_outline,(), "WINDOW","POST_PIXEL")
        self.overlay=bpy.types.SpaceView3D.draw_handler_add(self.draw_model,(), "WINDOW","POST_VIEW")
        context.window.cursor_modal_set("CROSSHAIR")
        self.area.header_text_set("Click to project on "+self.mat.spp_set+
                                  "   •   Wheel size   •   Shift + wheel rotate   •   Esc cancel")
        self.area.tag_redraw()
        context.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def draw_model(self):
        if bpy.context.area==self.area and self.frame is not None:
            self.preview.draw(bpy.context,self.obj,self.image,self.frame,self.mode,self.faces,self.gain)

    def draw_outline(self):
        if bpy.context.area!=self.area:
            return
        import gpu
        from gpu_extras.batch import batch_for_shader
        from . import drawkit,deck
        if self.outline:
            shader=gpu.shader.from_builtin("UNIFORM_COLOR")
            batch=batch_for_shader(shader,'LINE_STRIP',{"pos":self.outline})
            old=gpu.state.blend_get()
            try:
                gpu.state.blend_set("ALPHA")
                shader.bind()
                shader.uniform_float("color",(.54,.97,.83,.78))
                batch.draw(shader)
            finally:
                gpu.state.blend_set(old)
        ctx=bpy.context
        if deck.active(ctx):
            r=ctx.region
            s=ctx.preferences.system.ui_scale
            page=drawkit.Page(r.width,r.height,s)
            w=min(575,page.w-26)
            x=(page.w-w)/2
            y=page.h-51
            page.rect(x,y,w,35,drawkit.FIELD,8)
            text=self.feedback+"    •    Wheel size    •    Shift wheel turn    •    Esc cancel"
            page.text(page.w/2,y+17,text,drawkit.INK,13,w-22,"CENTER")
            page.paint(drawkit.Cache(),r.as_pointer())

    def finish(self,context,restore=False):
        for key in ("handler","overlay"):
            value=getattr(self,key,None)
            if value is not None:
                bpy.types.SpaceView3D.draw_handler_remove(value,"WINDOW")
                setattr(self,key,None)
        self.preview=None
        context.window.cursor_modal_restore()
        try:
            self.area.header_text_set(None)
            self.area.tag_redraw()
            if restore and self.obj==context.active_object and self.mat==self.obj.active_material:
                self.mat.spp_preview=self.preview_mask
                if self.resume and self.index<len(self.mat.spp_layers):
                    from . import targets
                    targets.select(context,self.mat,self.index,self.target,True)
            from . import workspace
            workspace.sync(context)
        except (ValueError,RuntimeError,ReferenceError):
            pass

    def cancel(self,context):
        self.finish(context,True)

    def modal(self,context,event):
        if event.type in {"RIGHTMOUSE","ESC","WINDOW_DEACTIVATE"}:
            self.cancel(context)
            return {"CANCELLED"}
        if event.type not in {"MOUSEMOVE","LEFTMOUSE","WHEELUPMOUSE","WHEELDOWNMOUSE"}:
            return {"RUNNING_MODAL"}
        try:
            if (context.active_object!=self.obj or self.obj.active_material_index!=self.slot or
                    self.obj.active_material!=self.mat or self.mat.spp_index!=self.index):
                raise ValueError("The current texture set changed")
            if event.type.startswith("WHEEL"):
                direction=1 if event.type=="WHEELUPMOUSE" else -1
                if event.shift:
                    self.angle+=math.radians(5)*direction
                elif event.ctrl:
                    self.depth=min(4.,max(.001,self.depth*1.12**direction))
                else:
                    self.factor=min(20,max(.02,self.factor*1.12**direction))
            click=event.type=="LEFTMOUSE" and event.value=="PRESS"
            mouse=(event.mouse_x-self.region.x,event.mouse_y-self.region.y)
            self.outline=[]
            self.frame=None
            self.feedback="Move onto "+self.mat.spp_set
            self.area.tag_redraw()
            from . import interaction
            if (not (0<=mouse[0]<self.region.width and 0<=mouse[1]<self.region.height) or
                    interaction.blocked(context,self.region,*mouse)):
                return {"RUNNING_MODAL"}
            start=views.region_2d_to_origin_3d(self.region,self.view,mouse)
            ray=views.region_2d_to_vector_3d(self.region,self.view,mouse)
            evaluated=self.obj.evaluated_get(context.evaluated_depsgraph_get())
            matrix=evaluated.matrix_world
            inv=matrix.inverted()
            hit,pos,n,face=evaluated.ray_cast(inv@start,inv.to_3x3()@ray)
            if not hit or face<0 or evaluated.data.polygons[face].material_index!=self.slot:
                if click:
                    self.report({"WARNING"},"Click a face of "+self.mat.spp_set)
                return {"RUNNING_MODAL"}
            up=inv.to_3x3()@(self.view.view_rotation@Vector((0,1,0)))
            bounds=np.asarray(evaluated.bound_box)
            span=np.ptp(bounds,axis=0).max()*self.width*self.factor
            w,h=self.image.size
            frame=frame_at(pos,n,up,span,span*h/w,span*self.depth,self.angle)
            self.frame=frame
            self.feedback=("Click to move" if self.edit else "Click to place")+f"    {round(math.degrees(self.angle))}°"
            _,axes=frame
            dx,dy=[Vector(axis)/(2*float(axis@axis)) for axis in axes[:2]]
            for a,b in [(-1,-1),(1,-1),(1,1),(-1,1),(-1,-1)]:
                v=views.location_3d_to_region_2d(self.region,self.view,matrix@(pos+a*dx+b*dy))
                if v is not None:
                    self.outline.append(tuple(v))
            if not click:
                return {"RUNNING_MODAL"}
            if self.edit:
                from . import projectors
                projectors.reposition(self.mat,self.slot,self.index,evaluated.data,frame)
            else:
                place(self.obj,evaluated.data,frame,self.mode)
            self.area.spaces.active.shading.type="MATERIAL"
            self.finish(context)
            self.report({"INFO"},"Placed as a copy" if self.edit else "Decal placed" if self.mode=="DECAL"
                        else "Stencil mask ready. Click Paint to brush through it.")
            return {"FINISHED"}
        except Exception as exc:
            self.cancel(context)
            self.report({"ERROR"},str(exc))
            return {"CANCELLED"}


class SPP_OT_selection(bpy.types.Operator):
    bl_idname="spp.mask_selection"
    bl_label="Mask From Selected Faces"
    bl_description="Create a white-on-black mask for the selected faces in the active material"
    bl_options={"UNDO"}

    @classmethod
    def poll(cls,context):
        o=context.active_object
        return bool(o and o.type=='MESH' and o.active_material and o.active_material.spp_ready
                    and context.mode in {"EDIT_MESH","OBJECT"})

    def execute(self,context):
        obj=context.active_object
        mat=obj.active_material
        layer=graph.selected(mat)
        if not layer or layer.mask:
            self.report({"ERROR"},"Choose a new layer without a mask")
            return {"CANCELLED"}
        if obj.mode=="EDIT":
            obj.update_from_editmode()
        try:
            values=rasterize(obj.data,obj.active_material_index,int(mat.spp_size))
            layer.mask=graph.packed(layer.name+" • Selection",values)
            return {"FINISHED"}
        except ValueError as exc:
            self.report({"ERROR"},str(exc))
            return {"CANCELLED"}
