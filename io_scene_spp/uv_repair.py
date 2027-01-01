"""Offer a fresh, editable UV map for texture sets without any usable coordinates."""
from math import radians

import bpy
from bpy.props import IntProperty
import numpy as np

from . import deck, sets, workspace


def alternate(mesh,slot):
    """Choose an existing first-tile layout for a fully collapsed set."""
    layers = mesh.uv_layers
    if len(layers)<2:
        return
    mesh.calc_loop_triangles()
    triangles = mesh.loop_triangles
    slots = np.empty(len(triangles),np.int32)
    triangles.foreach_get("material_index",slots)
    loops = np.empty((len(triangles),3),np.int32)
    triangles.foreach_get("loops",loops.ravel())
    loops = loops[slots==slot]
    if not len(loops):
        return
    corners = np.unique(loops)
    coords = np.empty((len(mesh.loops),2),np.float32)
    best = None
    score = 0
    for layer in layers:
        if layer.active:
            continue
        layer.uv.foreach_get("vector",coords.ravel())
        data = coords[corners]
        if not np.isfinite(data).all() or data.min()<-1e-5 or data.max()>1.00001:
            continue
        a,b,c = coords[loops].transpose(1,0,2)
        b,c = b-a,c-a
        count = np.count_nonzero(np.abs(b[:,0]*c[:,1]-b[:,1]*c[:,0])>1e-14)
        if count>score and count>=len(loops)*.95:
            best = layer.name,corners,data
            score = count
    return best


def recover(obj,missing,report):
    """Build a working UV layer solely on a newly created object. Keep every source UV set."""
    mesh = obj.data
    if not missing or len(mesh.uv_layers)<2 or len(mesh.uv_layers)>=8:
        return missing
    fixes = {}
    for slot in sorted(missing):
        if match:=alternate(mesh,slot):
            fixes[slot] = match
    if not fixes:
        return missing
    coords = np.empty((len(mesh.loops),2),np.float32)
    mesh.uv_layers.active.uv.foreach_get("vector",coords.ravel())
    for _,corners,data in fixes.values():
        coords[corners] = data
    out = mesh.uv_layers.new(name="Painter UV",do_init=False)
    if not out:
        return missing
    out.uv.foreach_set("vector",coords.ravel())
    out.active = out.active_render = True
    mesh.update()
    for slot,(name,_,_) in fixes.items():
        report.write(f"\n{obj.name} • {obj.material_slots[slot].name} has no area on the first UV map. "
                     f"Used {name} on {out.name} for this set. All original UV maps remain available.")
    return sets.uv_audit(obj)


def extract(mesh,slot):
    """Collect loops in face order, excluding every other material slot."""
    faces = [face.index for face in mesh.polygons if face.material_index==slot]
    if not faces:
        raise ValueError("There are no faces on this texture set")
    indices = np.array([i for f in faces for i in mesh.polygons[f].loop_indices],np.int32)
    vertices = np.empty(len(mesh.loops),np.int32)
    mesh.loops.foreach_get("vertex_index",vertices)
    unique,refs = np.unique(vertices[indices],return_inverse=True)
    coords = np.empty((len(mesh.vertices),3),np.float32)
    mesh.vertices.foreach_get("co",coords.ravel())
    coords = coords[unique].astype(np.float64)
    extent = np.ptp(coords,axis=0).max()
    if not np.isfinite(coords).all() or not extent:
        raise ValueError("The source mesh needs valid geometry")
    coords = (coords-coords.min(axis=0))/extent
    offsets = np.cumsum([mesh.polygons[f].loop_total for f in faces])
    polys = [refs[a:b].tolist() for a,b in zip(np.r_[0,offsets[:-1]],offsets)]
    return indices,coords,polys,refs


def unwrap(ctx,mesh,slot):
    """Isolate Blender's unwrap operator on a temporary object in a throwaway scene."""
    indices,coords,polys,refs = extract(mesh,slot)
    scene = bpy.data.scenes.new("Painter • temporary unwrap")
    part = obj = None
    try:
        part = bpy.data.meshes.new("Painter • temporary unwrap")
        obj = bpy.data.objects.new("Painter • temporary unwrap",part)
        scene.collection.objects.link(obj)
        part.from_pydata(coords.tolist(),[],polys)
        part.uv_layers.new(do_init=False)
        layer = scene.view_layers[0]
        layer.update()
        layer.objects.active = obj
        obj.select_set(True,view_layer=layer)
        with ctx.temp_override(scene=scene,view_layer=layer,active_object=obj,object=obj,
                               selected_objects=[obj],selected_editable_objects=[obj]):
            try:
                if bpy.ops.object.mode_set(mode="EDIT")!={"FINISHED"} or not part.is_editmode:
                    raise ValueError("Could not prepare the temporary mesh")
                with ctx.temp_override(edit_object=obj,objects_in_mode=[obj],objects_in_mode_unique_data=[obj]):
                    bpy.ops.mesh.select_all(action="SELECT")
                    result = bpy.ops.uv.smart_project(angle_limit=radians(65),island_margin=.005,
                                                      margin_method="FRACTION",correct_aspect=False)
                    if result!={"FINISHED"}:
                        raise ValueError("Automatic unwrap could not project this set")
            finally:
                if part.is_editmode:
                    bpy.ops.object.mode_set(mode="OBJECT")
        order = np.empty(len(part.loops),np.int32)
        part.loops.foreach_get("vertex_index",order)
        if not np.array_equal(order,refs):
            raise ValueError("The temporary unwrap changed corner order")
        uv = np.empty((len(order),2),np.float32)
        part.uv_layers.active.uv.foreach_get("vector",uv.ravel())
        if not np.isfinite(uv).all() or not np.ptp(uv,axis=0).all():
            raise ValueError("Automatic unwrap produced an empty map")
        return indices,uv
    finally:
        if obj is not None:
            bpy.data.objects.remove(obj,do_unlink=True)
        bpy.data.scenes.remove(scene)
        if part is not None and part.users==0:
            bpy.data.meshes.remove(part)


def create(ctx,obj,slot):
    mesh = obj.data
    if not obj.is_editable or mesh.is_editmode:
        raise ValueError("Choose an editable mesh in Object or Texture Paint mode")
    if mesh.uv_layers.active and slot not in sets.uv_audit(obj):
        raise ValueError("This set already has UV area. Its coordinates were kept")
    match = alternate(mesh,slot)
    if match:
        _,indices,uv = match
    else:
        indices,uv = unwrap(ctx,mesh,slot)
    source = mesh.uv_layers.active
    old = source.name if source else None
    render = next((u.name for u in mesh.uv_layers if u.active_render),old)
    values = np.zeros((len(mesh.loops),2),np.float32)
    if source:
        source.uv.foreach_get("vector",values.ravel())
    values[indices] = uv
    copy = mesh.users>1 or not mesh.is_editable
    former = mesh
    if copy:
        mesh = former.copy()
    target = None
    try:
        target = mesh.uv_layers.new(name="Painter UV",do_init=False)
        if not target:
            raise ValueError("No UV map slots available on this object")
        target.uv.foreach_set("vector",values.ravel())
        target.active = target.active_render = True
        mesh.update()
        if copy:
            obj.data = mesh
        if slot in sets.uv_audit(obj):
            raise ValueError("No surface area after automatic unwrap")
        return target.name
    except Exception:
        if copy:
            if obj.data==mesh:
                obj.data = former
            if not mesh.users:
                bpy.data.meshes.remove(mesh)
        else:
            if target:
                mesh.uv_layers.remove(target)
            if old:
                mesh.uv_layers[old].active = True
            if render:
                mesh.uv_layers[render].active_render = True
        sets.uv_audit(obj)
        raise


class SPP_OT_generate_uv(bpy.types.Operator):
    bl_idname = "spp.generate_uv"
    bl_label = "Prepare Paint UVs"
    bl_description = "Use another saved map for this set or generate paint UVs. Keep the existing maps"
    bl_options = {"UNDO"}
    slot: IntProperty(default=-1,options={"SKIP_SAVE"})

    @classmethod
    def poll(cls,ctx):
        obj = ctx.active_object
        return bool(obj and obj.type=="MESH" and obj.is_editable and ctx.mode in {"OBJECT","PAINT_TEXTURE"})

    def invoke(self,ctx,event):
        obj = ctx.active_object
        slot = obj.active_material_index if self.slot<0 else self.slot
        match = alternate(obj.data,slot)
        self.source = match[0] if match else None
        return ctx.window_manager.invoke_props_dialog(self,width=364,
                    confirm_text="Use saved UVs" if match else "Generate UVs")

    def draw(self,ctx):
        obj = ctx.active_object
        slot = obj.active_material_index if self.slot<0 else self.slot
        label = obj.material_slots[slot].name if slot<len(obj.material_slots) else obj.name
        self.layout.label(text=label,icon="UV")
        self.layout.label(text="Create a new active UV map for painting.")
        self.layout.label(text="Other sets keep their coordinates.")
        if getattr(self,"source",None):
            self.layout.label(text="Use coordinates from "+self.source+" for this set.")
        else:
            self.layout.label(text="Smart UV Project creates a new layout.")
        if obj.data.users>1 or not obj.data.is_editable:
            self.layout.label(text="This object will get a separate mesh copy.",icon="INFO")

    def execute(self,ctx):
        obj = ctx.active_object
        slot = obj.active_material_index if self.slot<0 else self.slot
        try:
            if not 0<=slot<max(1,len(obj.material_slots)):
                raise ValueError("Choose a texture set")
            name = create(ctx,obj,slot)
            if ctx.mode=="PAINT_TEXTURE":
                from . import ui
                ui.end_paint(ctx)
            if slot!=obj.active_material_index or not sets.visible(obj,slot):
                sets.choose(ctx,obj,slot,resume=False)
            if deck.active(ctx):
                deck.start(ctx,undo=False)
                deck.refresh(ctx)
            workspace.sync(ctx)
        except (ValueError,RuntimeError,IndexError,TypeError) as exc:
            self.report({"WARNING"},str(exc)[:180])
            return {"CANCELLED"}
        self.report({"INFO"},"Created "+name+" for the active set")
        return {"FINISHED"}
