"""Bind a Painter material to a differently named UV slot without editing mesh data."""
import bpy
import numpy as np
from bpy.props import BoolProperty, EnumProperty, IntProperty, PointerProperty
from . import channels, graph, projection


class SPP_SlotBinding(bpy.types.PropertyGroup):
    slot: IntProperty(min=0)
    previous: PointerProperty(type=bpy.types.Material)
    was_object: BoolProperty()
    assigned: PointerProperty(type=bpy.types.Material)


def active(obj,choice=-1):
    i=obj.active_material_index
    if not obj.material_slots:
        return None
    slot=obj.material_slots[i]
    for index in ([choice] if choice>=0 else reversed(range(len(obj.spp_bindings)))):
        if index>=len(obj.spp_bindings):
            continue
        link=obj.spp_bindings[index]
        if link.slot!=i or not link.assigned:
            continue
        if slot.link=="OBJECT" and slot.material==link.assigned:
            return link,True
        if slot.material==link.previous and (slot.link=="OBJECT")==link.was_object:
            return link,False


def bind(obj,material):
    slot=obj.material_slots[obj.active_material_index]
    if material==slot.material:
        raise ValueError("The slot already uses that material")
    entry=obj.spp_bindings.add()
    entry.slot=obj.active_material_index
    entry.was_object=slot.link=="OBJECT"
    entry.previous=slot.material
    entry.assigned=material
    try:
        slot.link="OBJECT"
        slot.material=material
    except Exception:
        restore(obj,entry)
        obj.spp_bindings.remove(len(obj.spp_bindings)-1)
        raise


def restore(obj,entry):
    slot=obj.material_slots[entry.slot]
    if entry.was_object:
        slot.link="OBJECT"
        slot.material=entry.previous
    else:
        slot.link="DATA"


def snapshot(mesh,slot,name):
    """Preserve local UV triangles for camera replay on a posed or shifted avatar."""
    co,uv=projection.geometry(mesh,slot)
    if not len(co):
        raise ValueError("The source slot has no faces")
    data=bpy.data.meshes.new("Recorded • "+name)
    count=len(co)*3
    data.vertices.add(count)
    data.vertices.foreach_set("co",co.astype(np.float32).ravel())
    data.loops.add(count)
    data.loops.foreach_set("vertex_index",np.arange(count,dtype=np.int32))
    data.polygons.add(len(co))
    data.polygons.foreach_set("loop_start",np.arange(0,count,3,dtype=np.int32))
    data.update(calc_edges=True)
    from . import topology
    faces=topology.face_ids(mesh,slot)
    for field in (topology.POLYGON,topology.PART):
        labels=topology.labels(mesh,faces,field)
        if labels is not None:
            topology.write(data,field,labels)
    mapping=data.uv_layers.new(name="UVMap")
    mapping.uv.foreach_set("vector",uv.astype(np.float32).ravel())
    return data


def independent(src,slot):
    """Copy working canvases once, retaining the source inputs and saved caches."""
    material=src.material_slots[slot].material
    copy=material.copy()
    copy.spp_ready=False
    remap={}
    budget=0

    def fresh(image):
        nonlocal budget
        if image and image not in remap:
            budget+=image.size[0]*image.size[1]
            if budget>128_000_000:
                raise ValueError("Large texture set. Use a shared material or lower resolution")
            remap[image]=channels.duplicate_image(image)
        return remap.get(image)
    copy.spp_preview=False
    copy.spp_display_channel="LIT"
    for layer in copy.spp_layers:
        layer.projector=None
        for key in ("mask","paint","coverage",*(p+k for k,*_ in graph.CHANNEL_INFO[1:] for p in ("map_","cover_"))):
            image=getattr(layer,key)
            if image:
                setattr(layer,key,fresh(image))
        for mask in layer.masks:
            if mask.image:
                mask.image=fresh(mask.image)
    for layer in copy.spp_layers:
        for key in ("stamp","fill_image"):
            img=getattr(layer,key)
            if img and img in remap:
                setattr(layer,key,remap[img])
    if copy.spp_stamp and copy.spp_stamp in remap:
        copy.spp_stamp=remap[copy.spp_stamp]
    if not copy.spp_recording and any(r.paint_ops or r.masked or r.height_pattern or
               any(inp.projection in (4,7) for inp in r.inputs) for r in copy.spp_source):
        copy.spp_recording=snapshot(src.data,slot,copy.spp_set)
        copy.spp_original_pose=True
    copy.spp_ready=True
    graph.build(copy)
    return copy


def assign(obj,src,slot,shared=False):
    material=src.material_slots[slot].material
    if not material or not material.spp_ready:
        raise ValueError("Choose a Painter material")
    if not obj.data.uv_layers.active or not obj.material_slots:
        raise ValueError("Choose a UV mesh with a material slot")
    if shared:
        bind(obj,material)
        return material
    owners=(bpy.data.materials,bpy.data.meshes,bpy.data.images)
    before=[set(kind) for kind in owners]
    try:
        copy=independent(src,slot)
        bind(obj,copy)
        return copy
    except Exception:
        for kind,known in zip(owners,before):
            for item in set(kind)-known:
                kind.remove(item,do_unlink=True)
        raise


def sources(scene):
    for obj in scene.objects:
        if obj.type=="MESH" and obj.data.uv_layers.active:
            for i,entry in enumerate(obj.material_slots):
                mat=entry.material
                if mat and mat.spp_ready:
                    yield f"S{obj.session_uid}_{i}_{mat.session_uid}",obj,i,mat


# Blender keeps pointers to strings from dynamic enum callbacks.
_choices=[]


def choices(self,context):
    if context is None:
        return _choices
    _choices[:]=[(key,f"{obj.name} / {i+1} • {mat.spp_set}",mat.name)
                 for key,obj,i,mat in sources(context.scene)]
    return _choices


class SPP_OT_bind_set(bpy.types.Operator):
    bl_idname="spp.bind_set"
    bl_label="Assign Painter Set to Slot"
    bl_description="Use an imported set on this slot even if the names differ. Requires matching UVs"
    bl_options={"UNDO"}
    source: EnumProperty(name="From",items=choices)
    shared: BoolProperty(name="Share edits with the source",default=False,
                          description="Use the same material and working canvases on both objects")

    @classmethod
    def poll(cls,context):
        obj=context.active_object
        return bool(context.mode=="OBJECT" and obj and obj.type=="MESH" and obj.is_editable
                    and obj.data.uv_layers.active and obj.material_slots)

    def invoke(self,context,event):
        obj=context.active_object
        first=next((key for key,other,i,mat in sources(context.scene)
                    if mat!=obj.active_material),None)
        if not first:
            self.report({"WARNING"},"Import the desired set on a separate mesh first")
            return {"CANCELLED"}
        self.source=first
        # A list can change if a source leaves the scene during the dialog.
        self._target=(obj,obj.active_material_index,obj.active_material)
        return context.window_manager.invoke_props_dialog(self,width=440)

    def draw(self,context):
        obj=context.active_object
        box=self.layout
        box.label(text=f"To {obj.name} / slot {obj.active_material_index+1}")
        box.prop(self,"source")
        box.prop(self,"shared")
        box.label(text="Check matching UVs. Rig and mesh data stay intact.",icon="INFO")
        if self.shared:
            box.label(text="Painting changes every object using this set.")
        else:
            box.label(text="Working images and layers are copied independently.")

    def execute(self,context):
        obj=context.active_object
        if hasattr(self,"_target") and self._target!=(obj,obj.active_material_index,obj.active_material):
            self.report({"WARNING"},"Target slot changed")
            return {"CANCELLED"}
        selected=self.source
        found=next(((src,i) for key,src,i,mat in sources(context.scene) if key==selected),None)
        if not found:
            return {"CANCELLED"}
        try:
            assign(obj,*found,shared=self.shared)
        except Exception as exc:
            self.report({"WARNING"},str(exc)[:200])
            return {"CANCELLED"}
        return {"FINISHED"}


class SPP_OT_set_compare(bpy.types.Operator):
    bl_idname="spp.compare_slot"
    bl_label="Compare Slot Materials"
    bl_description="Switch the active object slot between its previous material and the assigned Painter set"
    bl_options={"UNDO"}
    choice: IntProperty(default=-1,options={"HIDDEN"})

    @classmethod
    def poll(cls,context):
        return SPP_OT_bind_set.poll(context) and bool(active(context.active_object))

    def execute(self,context):
        obj=context.active_object
        option=active(obj,self.choice)
        if not option:
            return {"CANCELLED"}
        entry,showing=option
        if showing:
            restore(obj,entry)
        else:
            slot=obj.material_slots[entry.slot]
            slot.link="OBJECT"
            slot.material=entry.assigned
        return {"FINISHED"}


def draw(layout,context,obj):
    if context.mode!="OBJECT" or not obj or obj.type!="MESH" or not obj.material_slots:
        return
    for index in reversed(range(len(obj.spp_bindings))):
        match=active(obj,index)
        if match:
            entry,showing=match
            label="Show previous material" if showing else "Show assigned set"
            dest=entry.previous if showing else entry.assigned
            if dest:
                label+=" • "+dest.name
            layout.operator("spp.compare_slot",text=label,icon="ARROW_LEFTRIGHT").choice=index
    if any(mat!=obj.active_material for _,_,_,mat in sources(context.scene)):
        layout.operator("spp.bind_set",icon="MATERIAL")
