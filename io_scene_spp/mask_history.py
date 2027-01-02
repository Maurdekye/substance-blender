"""Unpack an imported composite mask without overwriting the existing image."""
import json

import bpy
import numpy as np

from . import effects, graph, patterns, replay, modes


def source_row(layer):
    mat=layer.id_data
    i=layer.original_index
    if i<0:
        return
    rows=mat.spp_source
    if layer.original_uid:
        if not mat.spp_report:
            return
        group=next((r for r in mat.spp_report.spp_unassigned if r.uid==layer.original_uid),None)
        if not group:
            return
        rows=group.spp_source
    if i<len(rows):
        return rows,rows[i]


def find_source(layer):
    if layer.unpacked or not layer.mask:
        return
    source=source_row(layer)
    if source and source[1].mask_plan:
        return source


def recipe(kind,data,size):
    if kind=="filter":
        return json.dumps(dict(kind=data["kind"],radius=data.get("radius",0)*size,
                               balance=data.get("balance",.5),contrast=data.get("contrast",0)))
    if kind=="pattern" and "anchor" not in data:
        return json.dumps(dict(kind=data["kind"],scale=data["scale"][0],scale_y=data["scale"][1],
                   radius=data["width"]*size if data["kind"] in {"BORDER","STITCH","WEAR"} else 3,
                   width=data["width"],seed=data["seed"],angle=data["angle"],invert_source=data["invert"],
                   offset_x=data["offset"][0],offset_y=data["offset"][1],
                   balance=data["balance"],contrast=data["contrast"]))
    return ""


def instructions(row,individual):
    plan=json.loads(row.mask_plan or "[]")
    if not individual or not row.mask_breaks:
        return plan,{}
    steps=[]
    labels={}
    boundaries=json.loads(row.mask_breaks)
    i=0
    for step in plan:
        if step[0]!="stroke":
            steps.append(step)
            continue
        first=i
        while i<len(boundaries) and boundaries[i][0]<=step[1]:
            i+=1
        # Preserve the background revealed by an eraser. A paint group that
        # owns one shared blend or opacity already has a single boundary.
        if any(label=="Eraser" for _,label in boundaries[first:i]):
            steps.append(["under",None,1,0])
        for slot in range(first,i):
            end,label=boundaries[slot]
            labels[end]=f"{slot+1} • {label}"
            steps.append(["erase" if label=="Eraser" else "stroke",end,*step[2:]])
        if not i or boundaries[i-1][0]!=step[1]:
            raise ValueError("Invalid paint action boundary")
    return steps,labels


def draw(layout,layer):
    match=find_source(layer)
    if not match:
        return
    row=match[1]
    layout.operator("spp.unpack_mask",icon="PACKAGE").individual=False
    if row.mask_breaks:
        count=len(json.loads(row.mask_breaks))
        if count>sum(step[0]=="stroke" for step in json.loads(row.mask_plan)):
            text=f"Separate {count} paint actions"
            layout.operator("spp.unpack_mask",text=text,icon="BRUSH_DATA").individual=True


def unpack(obj,layer,individual=False):
    mat=layer.id_data
    rows,row=find_source(layer)
    size,height=layer.mask.size
    plan,labels=instructions(row,individual)
    count=sum(len(data["steps"]) if k=="smart" else 1 for k,data,*_ in plan if k!="under")
    if count>512 or size!=height or size>4096 or (count+1)*size*size>128_000_000:
        raise ValueError("Too large to unpack. Try a smaller reconstruction size")
    target=replay.Target(obj,recorded=not layer.original_uid)
    if any(k=="reference" or (k=="pattern" and "anchor" in data) for k,data,*_ in plan):
        effects.capture_anchors(rows,target,size)
    else:
        target.anchors={}
    original=layer.mask
    old_recipe=layer.mask_recipe
    old_index=layer.mask_index
    old_count=len(layer.masks)
    created=[]
    parts=[]
    notes=[]

    def collect(kind,data,value,opacity,mode):
        from .mask_tools import LABELS
        name={"uniform":"Fill","stroke":"Paint and fills","reference":"Anchor snapshot",
              "image":"Image","levels":"Levels","projection":"Projected fill",
              "bevel":"Bevel","smart":"Generator snapshot"}.get(kind)
        if kind=="component":
            step,d = data
            args = {k:step[k] for k in ("name","opacity","blend","invert","visible")}
            if d:
                record = json.dumps(d)
                im = graph.packed(layer.name+" • "+step["name"],patterns.mask_pixels(value))
                created.append(im)
                from . import pattern_edit
                im["_spp_tuned"] = pattern_edit.stamp(im,record)
                args.update(image=im,recipe=record)
            else:
                args.update(live=True,**{k:step[k] for k in ("black","white","gamma","floor","ceiling")})
            parts.append(args)
            return
        if kind=="stroke":
            name=labels.get(data,name)
        if kind=="field":
            name={"WORLD":"3D linear gradient","OCCLUSION":"Ambient occlusion",
                  "CURVATURE":"Curvature"}.get(data["kind"],"Generator")
        if name is None:
            name=LABELS.get(data.get("kind"),"Snapshot")
        blend=modes.MASK.get(mode,"MIX")
        args=dict(name=name,opacity=opacity,blend=blend,recipe=recipe(kind,data,size))
        if kind=="uniform" and 0<=value<=1:
            args.update(solid=True,value=value)
        elif kind=="levels":
            args.update(live=True,**dict(zip(("black","white","gamma","floor","ceiling"),data)))
        elif kind=="filter" and data["kind"]=="INVERT":
            args.update(live=True,invert=True,recipe="")
        else:
            if kind=="stroke":
                args["use_alpha"]=True
            else:
                if np.isscalar(value):
                    value=np.full((size,size),value,np.float32)
                value=patterns.mask_pixels(value)
            im=graph.packed(layer.name+" • "+name,value,alpha=kind=="stroke")
            created.append(im)
            args["image"]=im
        parts.append(args)

    moved=0
    mat.spp_ready=False
    try:
        effects.render_mask(row,target,size,notes,capture=collect,instructions=plan)
        if not parts:
            raise ValueError("No supported mask actions in this row")
        # Enabling the backup restores the pre-unpack base, under any extra masks.
        parts.append(dict(name="Before unpacking",image=original,visible=False,
                          blend="MIX",recipe=old_recipe))
        layer.mask=graph.make_image(layer.name+" • Initial",size,float(row.initial))
        created.append(layer.mask)
        layer.mask_recipe=""
        for args in parts:
            item=layer.masks.add()
            for k,v in args.items():
                setattr(item,k,v)
        for i in range(len(parts)):
            layer.masks.move(old_count+i,i)
            moved+=1
        layer.mask_index=0
        layer.unpacked=True
        mat.spp_ready=True
        graph.rebuild_mask(layer)
        return len(parts)-1
    except Exception:
        mat.spp_ready=False
        for _ in range(moved):
            layer.masks.remove(0)
        while len(layer.masks)>old_count:
            layer.masks.remove(len(layer.masks)-1)
        layer.mask=original
        layer.mask_recipe=old_recipe
        layer.mask_index=old_index
        layer.unpacked=False
        for im in created:
            bpy.data.images.remove(im)
        mat.spp_ready=True
        graph.rebuild_mask(layer)
        raise
    finally:
        mat.spp_ready=True


class SPP_OT_unpack_mask(bpy.types.Operator):
    bl_idname="spp.unpack_mask"
    bl_label="Unpack Original Mask"
    bl_description="Rebuild individual mask operations. The existing base stays as a hidden backup before your extra masks"
    bl_options={"UNDO"}
    individual: bpy.props.BoolProperty(name="Separate paint actions",default=False)

    @classmethod
    def poll(cls,context):
        ob=context.active_object
        m=ob.active_material if ob and ob.type=="MESH" else None
        layer=graph.selected(m) if m and m.spp_ready else None
        return bool(layer and context.mode=="OBJECT" and find_source(layer))

    def execute(self,context):
        obj=context.active_object
        try:
            count=unpack(obj,graph.selected(obj.active_material),self.individual)
            unit="step" if count==1 else "steps"
            self.report({"INFO"},f"Unpacked {count} approximate {unit}. Enable Before unpacking to restore the old base.")
            return {"FINISHED"}
        except Exception as exc:
            self.report({"WARNING"},str(exc)[:175])
            return {"CANCELLED"}
