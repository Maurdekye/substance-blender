"""Turn a saved source outline into a switchable, editable layer group."""
import json
import bpy
from . import graph, library, replay, effects, patterns


def convert_row(mat,target,row,size):
    layer=mat.spp_layers.add()
    layer.name=row.name.split("  [")[0]
    layer.depth=row.depth+1
    layer.folder=row.folder
    layer.visible=row.enabled
    layer.source="RECOVERED"
    layer.opacity=row.opacity
    notes=[]
    for key,*_ in graph.CHANNEL_INFO:
        setattr(layer,"opacity_"+key,row.get("strength_"+key,1))
    color=next((ref for ref in row.inputs if ref.role=="Color" and ref.image and ref.projection in (0,4,7)),None)
    if not layer.folder:
        for key,*_ in graph.CHANNEL_INFO:
            setattr(layer,"use_"+key,key in row)
            if key in row:
                setattr(layer,key,row[key])
        if row.height_pattern:
            data=json.loads(row.height_pattern)
            inv,balance,contrast=(data.pop(k) for k in ("invert","balance","contrast"))
            a=patterns.levels(patterns.pattern(size=size,target=target,**data),balance,contrast)
            layer.map_height=graph.packed(layer.name+" • Height",patterns.mask_pixels(1-a if inv else a))
            layer.use_height=True
            notes.append("Generated height approximation")
        if "hsv" in row:
            layer.adjust=True
            layer.hue,layer.saturation,layer.value=row["hsv"]
            notes.append("HSV approximation")
        if color and color.projection:
            pixels=library.project_pixels(color,target,size)
            if pixels[:,:,3].any():
                layer.paint=graph.packed(layer.name+" • Decal",pixels,color=True,alpha=True)
                notes.append("Approximate projection")
            else:
                notes.append("Projection missed")
        elif color:
            layer.paint=library.copy_pixels(color,layer.name+" • Color",size)
        elif row.blank:
            layer.paint=graph.make_image(layer.name+" • Blank",size)
        elif row.paint_ops:
            px=replay.replay(target,row.paint_ops,size,inputs=row.inputs)
            if px is not None:
                layer.paint=graph.packed(layer.name+" • Paint",px,color=True,alpha=True)
            else:
                notes.append("No paint hits")
        if layer.paint:
            layer.use_color=True
        elif not row.fill and not layer.map_height:
            # Preserve the position and label without inventing a color.
            layer.visible=False
            notes.append("No supported source")
    if row.masked:
        px=effects.render_mask(row,target,size,notes)
        layer.mask=graph.packed(layer.name+" • Mask",px)
        layer.use_mask=row.mask_enabled
    if row.has_effect and not row.height_pattern and "hsv" not in row:
        notes.append("Material parameters only" if "material_hint" in row else "Color effects omitted")
    layer.note=" • ".join(dict.fromkeys(notes))
    return layer


class SPP_OT_rebuild(bpy.types.Operator):
    bl_idname="spp.rebuild_stack"
    bl_label="Rebuild Original Layers"
    bl_description="Create an editable approximation beneath your edits. Hide its folder to return to saved maps"
    bl_options={"UNDO"}

    @classmethod
    def poll(cls,context):
        obj=context.active_object
        mat=obj.active_material if obj and obj.type=="MESH" else None
        return bool(mat and mat.spp_ready and mat.spp_source and context.mode=="OBJECT"
                    and not any(l.source=="REBUILD" for l in mat.spp_layers))

    def execute(self,context):
        return build_rows(self,context,context.active_object.active_material.spp_source)


class SPP_OT_unassigned(bpy.types.Operator):
    bl_idname="spp.copy_unassigned"
    bl_label="Copy Set as Hidden Folder"
    bl_description="Reconstruct a separate copy above the active material. The source has no matching embedded mesh"
    bl_options={"UNDO"}

    @classmethod
    def poll(cls,context):
        obj=context.object
        mat=obj.active_material if obj and obj.type=="MESH" else None
        report=mat.spp_report if mat and mat.spp_ready else None
        return bool(context.mode=="OBJECT" and report and report.spp_unassigned_index<len(report.spp_unassigned)
                    and report.spp_unassigned[report.spp_unassigned_index].spp_source)

    def execute(self,context):
        report=context.object.active_material.spp_report
        item=report.spp_unassigned[report.spp_unassigned_index]
        return build_rows(self,context,item.spp_source,item.name)


def build_rows(self,context,rows,spare=""):
    obj=context.active_object
    mat=obj.active_material
    size=int(mat.spp_rebuild_size)
    if len(rows)>500 or len(rows)*size*size>180_000_000:
        self.report({"ERROR"},"Set too large to reconstruct at this resolution")
        return {"CANCELLED"}
    previous=len(mat.spp_layers)
    selected=mat.spp_index
    before=set(bpy.data.images)
    wm=context.window_manager
    wm.progress_begin(0,len(rows))
    mat.spp_ready=False
    moved=0
    try:
        target=replay.Target(obj,recorded=not spare)
        effects.capture_anchors(rows,target,size)
        root=mat.spp_layers.add()
        root.name=("Unassigned • "+spare if spare else "Rebuilt • "+mat.spp_set)
        root.folder=True
        root.source="OTHER" if spare else "REBUILD"
        root.visible=not spare
        root["resolution"]=size
        root.note=("Unassigned source • Check UVs" if spare else "Hide to compare with the saved composite")
        partial=0
        for i,row in enumerate(rows):
            wm.progress_update(i)
            layer=convert_row(mat,target,row,size)
            partial+=bool(layer.note)
        if spare:
            for i in range(1+len(rows)):
                mat.spp_layers.move(previous+i,i)
                moved+=1
        mat.spp_index=0 if spare else previous
        mat.spp_ready=True
        graph.build(mat)
        self.report({"INFO"},f"Reconstructed {len(rows)} rows, {partial} with notes. Compare before use.")
        return {"FINISHED"}
    except Exception as exc:
        import traceback
        traceback.print_exc()
        mat.spp_ready=False
        for _ in range(moved):
            mat.spp_layers.remove(0)
        while len(mat.spp_layers)>previous:
            mat.spp_layers.remove(len(mat.spp_layers)-1)
        mat.spp_index=selected
        mat.spp_ready=True
        for image in set(bpy.data.images)-before:
            bpy.data.images.remove(image)
        graph.build(mat)
        self.report({"ERROR"},str(exc)[:200])
        return {"CANCELLED"}
    finally:
        mat.spp_ready=True
        wm.progress_end()


class SPP_OT_match(bpy.types.Operator):
    bl_idname="spp.match_color"
    bl_label="Match Saved Colors"
    bl_description="Capture the current rebuild as a baseline and add back the missing color difference. Use before editing"
    bl_options={"UNDO"}

    @classmethod
    def poll(cls,context):
        obj=context.object
        mat=obj.active_material if obj and obj.type=="MESH" else None
        layer=graph.selected(mat) if mat and mat.spp_ready else None
        return bool(layer and layer.source=="REBUILD" and graph.get_image(mat,1)
                    and not layer.reference and context.mode=="OBJECT")

    def execute(self,context):
        from .exporter import baker
        mat=context.object.active_material
        layer=graph.selected(mat)
        size=layer.get("resolution",int(mat.spp_rebuild_size))
        try:
            if size not in (256,512,1024,2048,4096):
                raise ValueError("Unsupported baseline size")
            with baker(context,mat,size) as read:
                pixels=read("color",folder=mat.spp_index)
            pixels[:,:,3]=1
            layer.reference=graph.packed(mat.spp_set+" • Rebuild baseline",pixels,floating=True)
            self.report({"INFO"},"Saved color difference added. Reduce correction to check for retained detail.")
            return {"FINISHED"}
        except Exception as exc:
            self.report({"ERROR"},str(exc)[:180])
            return {"CANCELLED"}


class SPP_OT_discard(bpy.types.Operator):
    bl_idname="spp.discard_folder"
    bl_label="Discard Folder and Contents"
    bl_description="Remove this reconstructed group, including hand edits still inside it. Other layers and saved maps stay"
    bl_options={"UNDO"}

    @classmethod
    def poll(cls,context):
        obj=context.object
        mat=obj.active_material if obj and obj.type=="MESH" else None
        layer=graph.selected(mat) if mat and mat.spp_ready else None
        return bool(context.mode=="OBJECT" and layer and layer.source in {"REBUILD","OTHER"})

    def invoke(self,context,event):
        return context.window_manager.invoke_confirm(self,event,
                title="Discard this folder and all edits inside it?",confirm_text="Discard folder")

    def execute(self,context):
        from . import anchors,folders
        mat=context.object.active_material
        start=mat.spp_index
        stop=folders.end(mat.spp_layers,start)
        for k in range(start,stop):
            anchors.release(mat.spp_layers[k])
        mat.spp_ready=False
        try:
            for i in range(start,stop):
                mat.spp_layers.remove(start)
            mat.spp_index=max(0,min(start,len(mat.spp_layers)-1))
        finally:
            mat.spp_ready=True
        graph.build(mat)
        return {"FINISHED"}
