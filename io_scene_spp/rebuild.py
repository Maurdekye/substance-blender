"""Turn a saved source outline into a switchable, editable layer group."""
import json
import bpy
import numpy as np
from . import graph, library, replay, effects, patterns, inks, modes, lighting, surface


def convert_row(mat,target,row,size):
    layer=mat.spp_layers.add()
    layer.name=row.name.split("  [")[0]
    layer.depth=row.depth+1
    layer.folder=row.folder
    layer.visible=row.enabled
    layer.source="RECOVERED"
    layer.opacity=row.opacity
    notes=[]
    painted_channels=0
    for key,*_ in graph.CHANNEL_INFO:
        setattr(layer,"opacity_"+key,row.get("strength_"+key,1))
        if "blend_"+key in row:
            code=row["blend_"+key]
            value=modes.layer_mode(key,code)
            if key=="height" and layer.folder and code==2:
                # Children already contain the underlying height. Applying Hard
                # Light a second time discards all relief over a zero base.
                value="MIX"
            setattr(layer,"blend" if key=="color" else "blend_"+key,value)
            if code!=25:
                known = value!="MIX" or (key=="height" and layer.folder and code==2)
                notes.append(("Estimated" if known else "Unknown")+" "+key+" blend "+str(code))
    color=next((ref for ref in row.inputs if ref.role=="Color" and ref.image and ref.projection in (0,4,7)),None)
    if layer.folder:
        if "environment" in row:
            lighting.from_source(mat,target,layer,size,row["environment"],notes)
        if "hsv" in row:
            layer.adjust=True
            layer.hue,layer.saturation,layer.value=row["hsv"]
            notes.append("HSV approximation")
    if not layer.folder:
        for key,*_ in graph.CHANNEL_INFO:
            setattr(layer,"use_"+key,key in row)
            if key in row:
                setattr(layer,key,row[key])
        # Painter combines ordinary height layers additively. A recorded
        # per-channel override that we cannot translate stays at normal mix.
        if "strength_height" not in row:
            layer.blend_height="ADD"
        surface.from_source(layer,row,notes)
        if row.height_pattern:
            data=json.loads(row.height_pattern)
            inv,balance,contrast=(data.pop(k) for k in ("invert","balance","contrast"))
            a=patterns.levels(patterns.pattern(size=size,target=target,**data),balance,contrast)
            # Scalar values already carry a sign. For maps, mid-gray is zero.
            signed=(1-2*a) if inv else (2*a-1)
            if "height_blur" in row:
                signed=patterns.blur(signed,min(64.,max(0.,row["height_blur"]*size)))
            layer.map_height=graph.packed(layer.name+" • Height",patterns.mask_pixels(signed),floating=True)
            layer.use_height=True
            notes.append("Generated height approximation")
        if "hsv" in row:
            layer.adjust=True
            layer.hue,layer.saturation,layer.value=row["hsv"]
            notes.append("HSV approximation")
        if color and not color.projection:
            from . import vector_assets
            if vector_assets.vector(color.image):
                from types import SimpleNamespace
                color = SimpleNamespace(image=vector_assets.resized(color.image,size),
                    **{k:getattr(color,k) for k in ("role","projection","wrap","scale","offset","angle","opacity")})
                notes.append("Editable vector art")
        if color and color.projection:
            pixels=library.project_pixels(color,target,size)
            if pixels[:,:,3].any():
                layer.paint=graph.packed(layer.name+" • Decal",pixels,color=True,alpha=True)
                if not (mat.spp_recording and mat.spp_original_pose):
                    from . import projectors
                    projectors.from_input(layer,color)
                notes.append("Approximate projection")
            else:
                notes.append("Projection missed")
        elif color:
            from . import fills
            layer.paint=library.copy_pixels(color,layer.name+" • Color",size)
            fills.original(layer,color)
        elif row.blank:
            layer.paint=graph.make_image(layer.name+" • Blank",size)
        elif row.paint_ops:
            commands=json.loads(row.paint_ops)
            px=replay.replay(target,commands,size,inputs=row.inputs)
            if px is not None:
                layer.paint=graph.packed(layer.name+" • Paint",px,color=True,alpha=True)
            painted_channels=inks.apply(target,row,layer,size,commands)
            if not painted_channels and layer.paint is None:
                notes.append("No paint hits")
        for ref in row.inputs:
            if ref.role!="Bitmap" or ref.projection!=0 or not ref.image:
                continue
            field = next((key for key,_,flag,*_ in graph.CHANNEL_INFO[1:]
                          if str(flag)==ref.get("channel")),None)
            if field is None:
                continue
            px = library.map_pixels(ref,size)
            if field=="height":
                px[:,:,:3] = px[:,:,:3]*2.-1.
            if field=="normal":
                if mat.get("spp_dx"):
                    px[:,:,1] = 1.-px[:,:,1]
                if ref.get("written_input") and "strength_normal" not in row:
                    # The writer emits an explicit record for ordinary Mix.
                    layer.blend_normal = "RNM"
            if np.any(px[:,:,3]<1.):
                cover = patterns.mask_pixels(px[:,:,3])
                setattr(layer,"cover_"+field,graph.packed(layer.name+" • "+field+" strokes",cover))
                px[:,:,3] = 1.
            image = graph.packed(layer.name+" • "+field,px,color=field=="glow",
                                 floating=field in ("height","normal"))
            setattr(layer,"map_"+field,image)
            setattr(layer,"use_"+field,True)
            painted_channels+=1
        if layer.paint:
            layer.use_color=True
        elif not row.fill and not layer.map_height and not painted_channels and not layer.finish_tile:
            # Preserve the position and label without inventing a color.
            layer.visible=False
            notes.append("No supported source")
    if "mesh_rule" in row:
        from . import geometry_masks
        geometry_masks.restore(target,layer,row,size,notes)
    if row.masked:
        px=effects.render_mask(row,target,size,notes)
        layer.mask=graph.packed(layer.name+" • Mask",px)
        layer.use_mask=row.mask_enabled
    if row.has_effect and not row.height_pattern and "hsv" not in row and not layer.light_normals and not layer.finish_tile:
        notes.append("Material parameters only" if "material_hint" in row else "Color effects omitted")
    if "saved_flags" in row:
        from . import stored_channels
        stored_channels.apply(mat,row,layer,size,notes)
    layer.note=" • ".join(dict.fromkeys(notes))
    return layer


def can_rebuild(context, mat):
    if context.mode == "OBJECT":
        return True
    from . import deck, targets
    return (context.mode == "PAINT_TEXTURE" and deck.active(context)
            and targets.session(context, mat))


class SPP_OT_rebuild(bpy.types.Operator):
    bl_idname="spp.rebuild_stack"
    bl_label="Rebuild Original Layers"
    bl_description="Create an editable approximation beneath your edits. Hide its folder to return to saved maps"
    bl_options={"UNDO"}

    @classmethod
    def poll(cls,context):
        obj=context.active_object
        mat=obj.active_material if obj and obj.type=="MESH" else None
        return bool(mat and mat.spp_ready and mat.spp_source and can_rebuild(context,mat)
                    and not any(l.source=="REBUILD" for l in mat.spp_layers))

    def execute(self,context):
        return build_rows(self,context,context.active_object.active_material.spp_source)


def sets_on_object(obj):
    seen=set()
    for slot,entry in enumerate(obj.material_slots):
        mat=entry.material
        if mat and mat.spp_ready and mat.spp_source and mat not in seen:
            seen.add(mat)
            root=next((l for l in mat.spp_layers if l.source=="REBUILD"),None)
            yield slot,mat,root


class SPP_OT_all_sets(bpy.types.Operator):
    bl_idname="spp.all_stacks"
    bl_label="Original Stacks on This Object"
    bl_description="Rebuild missing stacks or compare existing stacks with the saved maps on this object"
    bl_options={"UNDO"}
    mode: bpy.props.EnumProperty(items=[("REBUILD","Rebuild missing stacks",""),
                                       ("SHOW","Show rebuilt folders",""),
                                       ("HIDE","Hide rebuilt folders","")])

    @classmethod
    def poll(cls,context):
        ob=context.active_object
        return bool(ob and ob.type=="MESH" and ob.active_material and ob.active_material.spp_ready
                    and can_rebuild(context,ob.active_material))

    def invoke(self,context,event):
        if self.mode=="REBUILD":
            obj=context.active_object
            count=sum(1 for _,_,root in sets_on_object(obj) if not root)
            size=obj.active_material.spp_rebuild_size
            return context.window_manager.invoke_confirm(self,event,
                        title=f"Rebuild {count} texture sets at {size} px?",
                        message="Existing rebuilt folders stay intact. Large stacks can take time.",
                        confirm_text="Rebuild missing sets")
        return self.execute(context)

    def execute(self,context):
        obj=context.active_object
        start=obj.active_material_index
        size=obj.active_material.spp_rebuild_size
        jobs=list(sets_on_object(obj))
        if self.mode!="REBUILD":
            count=0
            for _,_,root in jobs:
                if root:
                    root.visible=self.mode=="SHOW"
                    count+=1
            self.report({"INFO"},f"Updated {count} rebuilt folders")
            return {"FINISHED"}
        todo=[(slot,mat) for slot,mat,root in jobs if not root]
        if not todo:
            self.report({"INFO"},"All available stacks have been rebuilt")
            return {"CANCELLED"}
        cost=sum(len(mat.spp_source) for _,mat in todo)*int(size)**2
        if cost>180_000_000:
            self.report({"WARNING"},"Choose a smaller size for this batch or rebuild sets individually")
            return {"CANCELLED"}
        if context.mode == "PAINT_TEXTURE":
            from .ui import end_paint
            end_paint(context)
        count=0
        try:
            for slot,mat in todo:
                obj.active_material_index=slot
                prev=mat.spp_rebuild_size
                mat.spp_rebuild_size=size
                if build_rows(self,context,mat.spp_source,batch=True)=={"FINISHED"}:
                    count+=1
                else:
                    mat.spp_rebuild_size=prev
        finally:
            obj.active_material_index=start
        self.report({"INFO"} if count==len(todo) else {"WARNING"},
                    f"Rebuilt {count} of {len(todo)} missing texture sets. Check the individual layers.")
        return {"FINISHED"} if count else {"CANCELLED"}


def batch_ui(layout,obj):
    jobs=list(sets_on_object(obj))
    if len(jobs)<2:
        return
    box=layout.box()
    found=sum(1 for _,_,root in jobs if root)
    box.label(text=f"This object • {found} / {len(jobs)} stacks rebuilt")
    if found<len(jobs):
        if any(root and m==obj.active_material for _,m,root in jobs):
            box.prop(obj.active_material,"spp_rebuild_size")
        box.operator("spp.all_stacks",text="Rebuild missing sets",icon="FILE_REFRESH").mode="REBUILD"
    if found:
        bar=box.row(align=True)
        bar.operator("spp.all_stacks",text="Hide rebuilds").mode="HIDE"
        bar.operator("spp.all_stacks",text="Show rebuilds").mode="SHOW"


class SPP_OT_unassigned(bpy.types.Operator):
    bl_idname="spp.copy_unassigned"
    bl_label="Copy Set as Hidden Folder"
    bl_description="Reconstruct a separate copy above the active material. The source has no matching embedded mesh"
    bl_options={"UNDO"}

    @classmethod
    def poll(cls,context):
        obj=context.active_object
        mat=obj.active_material if obj and obj.type=="MESH" else None
        report=mat.spp_report if mat and mat.spp_ready else None
        return bool(context.mode=="OBJECT" and report and report.spp_unassigned_index<len(report.spp_unassigned)
                    and report.spp_unassigned[report.spp_unassigned_index].spp_source)

    def execute(self,context):
        report=context.active_object.active_material.spp_report
        item=report.spp_unassigned[report.spp_unassigned_index]
        return build_rows(self,context,item.spp_source,item.name)


def build_rows(self,context,rows,spare="",batch=False,*,match=None):
    obj=context.active_object
    mat=obj.active_material
    size=int(mat.spp_rebuild_size)
    if len(rows)>500 or len(rows)*size*size>180_000_000:
        self.report({"WARNING"} if batch else {"ERROR"},"Set too large to reconstruct at this resolution")
        return {"CANCELLED"}
    if context.mode == "PAINT_TEXTURE":
        from .ui import end_paint
        end_paint(context)
    previous=len(mat.spp_layers)
    selected=mat.spp_index
    old_target=mat.spp_target
    old_preview=mat.spp_preview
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
        root.follow_edits=bool(match and not spare)
        root["resolution"]=size
        shader_backdrop=bool(not spare and mat.get("spp_shader_defaults"))
        if shader_backdrop:
            root["shader_backdrop"]=True
        root.note=("Unassigned source • Check UVs" if spare else "Hide to compare with the saved composite")
        partial=0
        for i,row in enumerate(rows):
            wm.progress_update(i)
            layer=convert_row(mat,target,row,size)
            if (not spare and not shader_backdrop and row.get("saved_kind")=="vector"
                    and layer.fill_image and layer.use_color):
                # Pre-0.38 imports stored raw RGB on black.
                # Adding a row can move the entire Blender collection.
                mat.spp_layers[previous]["vector_backdrop"]=True
            layer.original_index=i
            if spare:
                report=mat.spp_report
                layer.original_uid=report.spp_unassigned[report.spp_unassigned_index].uid
            partial+=bool(layer.note)
        from . import color_links, spp_export
        added = mat.spp_layers[previous+1:]
        color_links.bind(rows,added)
        if not spare:
            for row,layer in zip(rows,added):
                if "source_uid" in row:
                    spp_export.remember(layer,row)
        if spare:
            for i in range(1+len(rows)):
                mat.spp_layers.move(previous+i,i)
                moved+=1
        mat.spp_index=0 if spare else previous
        mat.spp_target="CONTENT"
        mat.spp_preview=False
        mat.spp_ready=True
        matched = None
        if match and not spare:
            from . import detail
            try:
                matched = detail.initial(context,mat,match)
                if matched=="CPU" and match=="FAST":
                    self.report({"INFO"},"Used CPU matching for this texture set")
            except (RuntimeError,ValueError,MemoryError) as exc:
                self.report({"WARNING"},"Opened without saved correction. "+str(exc)[:120])
        # Matching builds the graph when it assigns the reference images.
        # No need to create and immediately discard a second uncorrected graph.
        if not matched:
            graph.build(mat)
        if not batch:
            from . import workspace
            workspace.sync(context)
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
        mat.spp_target=old_target
        mat.spp_preview=old_preview
        mat.spp_ready=True
        for image in set(bpy.data.images)-before:
            bpy.data.images.remove(image)
        graph.build(mat)
        self.report({"WARNING"} if batch else {"ERROR"},str(exc)[:200])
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
        obj=context.active_object
        mat=obj.active_material if obj and obj.type=="MESH" else None
        layer=graph.selected(mat) if mat and mat.spp_ready else None
        return bool(layer and layer.source=="REBUILD" and graph.get_image(mat,1)
                    and not layer.reference and context.mode=="OBJECT")

    def execute(self,context):
        from .detail import capture
        try:
            capture(context,context.active_object.active_material,["color"])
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
        obj=context.active_object
        mat=obj.active_material if obj and obj.type=="MESH" else None
        layer=graph.selected(mat) if mat and mat.spp_ready else None
        return bool(context.mode=="OBJECT" and layer and layer.source in {"REBUILD","OTHER"})

    def invoke(self,context,event):
        return context.window_manager.invoke_confirm(self,event,
                title="Discard this folder and all edits inside it?",confirm_text="Discard folder")

    def execute(self,context):
        from . import anchors,folders
        mat=context.active_object.active_material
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
