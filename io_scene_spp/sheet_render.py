"""A bounded, window-local GPU preview drawn over Blender's live image editor."""
from collections import OrderedDict
from math import sqrt

import bpy
import numpy as np

from . import deck, pattern_edit, sheet, sheet_shader, studio

# A 2048-square pair of RGBA16F buffers uses 64 MiB. Share released
# buffers between branches, downsample the preview for deep stacks.
MAX_PIXELS = 12*1024*1024
_buffers = OrderedDict()
_handles = []
_warned = set()


def rectangle(region):
    x,y = region.view2d.region_to_view(0,0)
    u,v = region.view2d.region_to_view(region.width,region.height)
    if u<=x or v<=y:
        return
    left,bottom = max(0.,x),max(0.,y)
    width,height = min(1.,u)-left,min(1.,v)-bottom
    if width<=0. or height<=0.:
        return
    size = (max(1,round(width*region.width/(u-x))), max(1,round(height*region.height/(v-y))))
    return (left,bottom,width,height),size


def resolution(width,height,count):
    scale = min(1.,2048/max(width,height),sqrt(MAX_PIXELS/max(1,count*width*height)))
    return max(1,int(width*scale)),max(1,int(height*scale))


def corners(shader):
    from gpu_extras.batch import batch_for_shader
    return batch_for_shader(shader,"TRIS",{"corner":((0.,0.),(1.,0.),(1.,1.),(0.,1.))},
                            indices=((0,1,2),(0,2,3)))


class Canvas:
    def __init__(self):
        self.shader = sheet_shader.shader()
        self.quad = corners(self.shader)
        self.display_shader = sheet_shader.shader(True)
        self.display_quad = corners(self.display_shader)
        self.solids = OrderedDict()
        self.buffers = []
        self.size = None
        self.wire = None
        self.wire_key = None
        self.faces = None

    def texture(self,source,assignments):
        import gpu
        if isinstance(source,sheet.Pass):
            return self.buffers[assignments[source]][0]
        if isinstance(source,tuple):
            if source not in self.solids:
                raw = gpu.types.Buffer("FLOAT",4,source)
                self.solids[source] = gpu.types.GPUTexture((1,1),format="RGBA32F",data=raw)
                if len(self.solids)>256:
                    self.solids.popitem(last=False)
            self.solids.move_to_end(source)
            return self.solids[source]
        if not source or source.source not in {"FILE","GENERATED"} or not min(source.size):
            raise ValueError("A layer needs a loaded image")
        return gpu.texture.from_image(source)

    def allocate(self,w,h,count):
        import gpu
        if count>48:
            raise ValueError("Too many nested previews")
        size = resolution(w,h,count)
        if self.size != size:
            self.buffers.clear()
            self.size = size
        if len(self.buffers)>count:
            del self.buffers[count:]
        while len(self.buffers)<count:
            texture = gpu.types.GPUTexture(size,format="RGBA16F")
            buffer = gpu.types.GPUFrameBuffer(color_slots=(texture,))
            self.buffers.append((texture,buffer))

    def compose(self,field,size,rect=(0.,0.,1.,1.)):
        tasks,assignments,count = sheet.schedule(field)
        self.allocate(*size,count)
        sh = self.shader
        blank = (0.,0.,0.,0.)
        for step in tasks:
            inputs = step.inputs+(sheet.WHITE,)*(5-len(step.inputs))
            mask = sum(1<<i for i,value in enumerate(inputs) if isinstance(value,sheet.Pass))
            samplers = [self.texture(value,assignments) for value in inputs]
            with self.buffers[assignments[step]][1].bind():
                sh.bind()
                for name,texture in zip(sheet_shader.TEXTURES,samplers):
                    sh.uniform_sampler(name,texture)
                sh.uniform_float("operation",(sheet.KINDS.index(step.kind),sheet.BLENDS.index(step.mode),
                                               step.amount,mask))
                sh.uniform_float("uvRect",rect)
                for i in range(4):
                    sh.uniform_float("p"+str(i),step.params[i] if i<len(step.params) else blank)
                self.quad.draw(sh)
        return self.texture(field,assignments)

    def show(self,ctx,mat,rect,size,target=None):
        import gpu
        key = "MASK" if target else sheet.channel(mat)
        field = target or sheet.Stack(mat).build(key)
        if field is None:
            raise ValueError("No result for this channel")
        tex = self.compose(field,size,rect)
        space = ctx.space_data
        visible = bool(space.overlay.show_overlays and space.uv_editor.show_uv and
                       space.uv_editor.uv_edge_opacity>0)
        if visible:
            self.geometry(ctx.active_object,"WIRE" if target else ctx.workspace.get("_spp_uv_style","ISLANDS"))
        shade = visible and self.faces is not None
        sh = self.display_shader
        sh.bind()
        sh.uniform_float("islandMode",float(shade))
        sh.uniform_sampler("lowerMap",tex)
        sh.uniform_float("uvRect",rect)
        sh.uniform_float("operation",(float(isinstance(field,sheet.Pass)),float(key=="height"),
                                      float(key in {"color","glow"}),
                                      float(key in {"rough","metal","height","alpha","ao","MASK","STROKES"})))
        sh.uniform_float("transform",gpu.matrix.get_projection_matrix()@gpu.matrix.get_model_view_matrix())
        self.display_quad.draw(sh)
        if shade:
            sh.uniform_float("islandMode",2.)
            self.faces.draw(sh)
        if visible:
            self.overlay(space.uv_editor.uv_edge_opacity)

    def geometry(self,obj,mode):
        """Blender draws the native UV overlay before the combined image."""
        import gpu
        from gpu_extras.batch import batch_for_shader
        mesh = obj.data
        uv = mesh.uv_layers.active
        slot = obj.active_material_index
        if not uv or len(mesh.loops)>4_000_000:
            self.faces = self.wire = self.wire_key = None
            return
        key = (mesh.session_uid,slot,len(mesh.loops),len(mesh.polygons),uv.name,mode)
        if self.wire_key != key:
            self.wire = []
            self.faces = None
            self.wire_key = key
            points,border,inside = lines(mesh,slot)
            if mode=="ISLANDS":
                faces = triangles(mesh,slot)
                if len(faces):
                    self.faces = batch_for_shader(self.display_shader,"TRIS",
                        {"corner":np.ascontiguousarray(points[:,:2])},indices=faces)
            shader = gpu.shader.from_builtin("UNIFORM_COLOR")
            for edges,strength in ((inside,.48),(border,3.4)):
                if len(edges) and (edges is border or mode=="WIRE"):
                    batch = batch_for_shader(shader,"LINES",{"pos":points},indices=edges)
                    self.wire.append((shader,batch,strength))

    def overlay(self,opacity):
        import gpu
        if self.wire:
            gpu.state.blend_set("ALPHA")
            for shader,batch,strength in self.wire:
                shader.bind()
                shader.uniform_float("color",(.88,.97,1.,min(.78,opacity*strength)))
                batch.draw(shader)


def triangles(mesh,slot):
    """Loop indices for the active texture set. Seam loops have independent UVs."""
    tris = mesh.loop_triangles
    count = len(tris)
    owners = np.empty(count,dtype="i")
    corners = np.empty((count,3),dtype="i")
    tris.foreach_get("material_index",owners)
    tris.foreach_get("loops",corners.ravel())
    return corners[owners==slot]


def lines(mesh,slot):
    """Separate UV islands from internal edges without drawing each face twice."""
    n = len(mesh.polygons)
    points = np.zeros((len(mesh.loops),3),dtype="f")
    xy = np.empty((len(points),2),dtype="f")
    mesh.uv_layers.active.data.foreach_get("uv",xy.ravel())
    points[:,:2] = xy
    material,start,count = np.empty((3,n),dtype="i")
    mesh.polygons.foreach_get("material_index",material)
    mesh.polygons.foreach_get("loop_start",start)
    mesh.polygons.foreach_get("loop_total",count)
    active = np.flatnonzero(np.repeat(material==slot,count)).astype("i")
    nxt = np.arange(1,len(points)+1,dtype="i")
    nxt[start+count-1] = start
    edge,vert = np.empty((2,len(points)),dtype="i")
    mesh.loops.foreach_get("edge_index",edge)
    mesh.loops.foreach_get("vertex_index",vert)
    # Orient both loops of a shared edge by the same vertex. Seams remain
    # outlines on both sides, including those between two texture sets.
    owner = np.empty(len(mesh.edges),dtype="i")
    owner[edge[active]] = active
    mate = owner[edge[active]]
    choices = active[active!=mate]
    mate = mate[active!=mate]
    flipped = vert[choices]!=vert[mate]
    p = np.where(flipped,nxt[mate],mate)
    q = np.where(flipped,mate,nxt[mate])
    same = ((np.abs(xy[choices]-xy[p])<1e-6).all(axis=1) &
            (np.abs(xy[nxt[choices]]-xy[q])<1e-6).all(axis=1))
    inside = np.unique(mate[same])
    border = np.ones(len(points),dtype=bool)
    border[choices[same]] = False
    border[inside] = False
    outside = active[border[active]]
    return points,np.column_stack((outside,nxt[outside])),np.column_stack((inside,nxt[inside]))


def refresh(ctx):
    """Notify the companion views during a stroke, ahead of Blender's release event."""
    key = ctx.window.as_pointer()
    if not deck.active(ctx):
        _buffers.pop(key,None)
        return
    if key in _buffers and not any(a.type=="IMAGE_EDITOR" for a in ctx.screen.areas):
        _buffers.pop(key,None)
    if ctx.mode!="PAINT_TEXTURE" or not any(op.bl_idname=="PAINT_OT_image_paint"
                                           for op in ctx.window.modal_operators):
        return
    for area in ctx.screen.areas:
        if deck.kind(area)==deck.DOCK or (area.type=="IMAGE_EDITOR" and ctx.area.type=="VIEW_3D"):
            area.tag_redraw()


@bpy.app.handlers.persistent
def invalidate_mesh(scene,depsgraph):
    if not _buffers or not depsgraph.id_type_updated("MESH"):
        return
    for update in depsgraph.updates:
        if isinstance(update.id,bpy.types.Mesh) and update.is_updated_geometry:
            uid = update.id.original.session_uid
            for view in _buffers.values():
                if view.wire_key and view.wire_key[0]==uid:
                    view.wire_key = None


def draw():
    from . import interaction
    ctx = bpy.context
    if not deck.active(ctx) or not ctx.area or ctx.area.type!="IMAGE_EDITOR":
        return
    data = interaction.state(ctx)
    data.pop("uv_note",None)
    mat = studio.material(ctx)
    combined = sheet.enabled(ctx)
    target = None if combined else pattern_edit.target_preview(ctx,mat)
    if not mat or ctx.mode not in {"OBJECT","PAINT_TEXTURE"} or not (combined or target):
        _buffers.pop(ctx.window.as_pointer(),None)
        return
    region = ctx.region
    view = rectangle(region)
    if not view:
        return
    import gpu
    old = gpu.state.blend_get(),gpu.state.depth_test_get(),gpu.state.depth_mask_get()
    width = gpu.state.line_width_get()
    key = ctx.window.as_pointer()
    try:
        gpu.state.depth_test_set("NONE")
        gpu.state.depth_mask_set(False)
        gpu.state.blend_set("NONE")
        gpu.state.line_width_set(1.)
        if key not in _buffers:
            _buffers[key] = Canvas()
            if len(_buffers)>3:
                _buffers.popitem(last=False)
        _buffers.move_to_end(key)
        _buffers[key].show(ctx,mat,*view,target=target)
    except Exception as exc:
        data["uv_note"] = str(exc)[:170] or "Preview unavailable"
        if data["uv_note"] not in _warned:
            _warned.add(data["uv_note"])
            import traceback
            traceback.print_exc()
    finally:
        gpu.state.depth_mask_set(old[2])
        gpu.state.blend_set(old[0])
        gpu.state.depth_test_set(old[1])
        gpu.state.line_width_set(width)


@bpy.app.handlers.persistent
def reset(*_):
    _buffers.clear()
    _warned.clear()


def register():
    if not bpy.app.background and not _handles:
        _handles.append(bpy.types.SpaceImageEditor.draw_handler_add(draw,(),"WINDOW","POST_VIEW"))
        bpy.app.handlers.load_pre.append(reset)
        bpy.app.handlers.undo_pre.append(reset)
        bpy.app.handlers.redo_pre.append(reset)
        bpy.app.handlers.exit_pre.append(reset)
        bpy.app.handlers.depsgraph_update_post.append(invalidate_mesh)


def unregister():
    for handle in _handles:
        bpy.types.SpaceImageEditor.draw_handler_remove(handle,"WINDOW")
    _handles.clear()
    updates = bpy.app.handlers.depsgraph_update_post
    if invalidate_mesh in updates:
        updates.remove(invalidate_mesh)
    for callbacks in (bpy.app.handlers.load_pre,bpy.app.handlers.undo_pre,
                      bpy.app.handlers.redo_pre,bpy.app.handlers.exit_pre):
        if reset in callbacks:
            callbacks.remove(reset)
    reset()
