"""Move complete layer branches. Compute a reversible plan before touching Blender data."""
from dataclasses import dataclass
import bpy
from bpy.props import EnumProperty, IntProperty

from . import folders, graph, stack_tools, targets, workspace


@dataclass(frozen=True)
class Move:
    sequence: tuple
    levels: tuple
    selected: int
    unfold: int
    sources: tuple
    changed: bool


def plan(mat, source, target, zone):
    layers = mat.spp_layers
    n = len(layers)
    if not 0 <= source < n or not 0 <= target < n:
        raise ValueError("Choose two layers")
    roots = stack_tools.roots(mat) if layers[source].marked else [source]
    indices = tuple(i for root in roots for i in range(root, folders.end(layers,root)))
    moving = set(indices)
    if target in moving:
        raise ValueError("A folder cannot be moved into its own contents")
    if any(layers[i].source == "REBUILD" for i in indices):
        raise ValueError("The original stack must stay at the base")
    depth = layers[target].depth
    unfold = -1
    if zone == "INSIDE":
        if not layers[target].folder:
            raise ValueError("Drop inside a folder")
        depth += 1
        unfold = target
        before = target+1
    elif zone == "BEFORE":
        before = target
    elif zone == "AFTER":
        before = folders.end(layers,target)
    else:
        raise ValueError("Unknown move")
    if not depth and any(l.source == "REBUILD" and j < before for j,l in enumerate(layers)):
        raise ValueError("Move above the original stack or into its folder")
    start = before - sum(i < before for i in moving)
    keep = [i for i in range(n) if i not in moving]
    sequence = tuple(keep[:start]) + indices + tuple(keep[start:])
    delta = depth-layers[source].depth
    levels = tuple(layers[i].depth+(delta if i in moving else 0) for i in sequence)
    # A selected block can include unmarked children. Never detach a child
    # from an unselected parent or turn a regular layer into a parent.
    for j,d in enumerate(levels):
        if d < 0 or (d and (j == 0 or d > levels[j-1]+int(layers[sequence[j-1]].folder))):
            raise ValueError("Choose a different parent folder")
    changed = bool(delta) or any(j != i for j,i in enumerate(sequence))
    return Move(sequence,levels,sequence.index(source),unfold,tuple(roots),changed)


def apply(mat, move):
    layers = mat.spp_layers
    order = list(range(len(layers)))
    old = mat.spp_index
    mat.spp_ready = False
    try:
        if move.unfold >= 0:
            layers[move.unfold].folded = False
        if len(move.sources) == 1:
            stack_tools.clear_marks(mat)
        # Apply each index against the current ordering. Do not hold RNA
        # pointers into a collection across a Blender move.
        for j,original in enumerate(move.sequence):
            prior = order.index(original,j)
            if j != prior:
                order.insert(j,order.pop(prior))
                layers.move(prior,j)
            if layers[j].depth != move.levels[j]:
                layers[j].depth = move.levels[j]
        mat.spp_index = move.selected
        if old != move.sequence[move.selected]:
            mat.spp_target = "CONTENT"
            mat.spp_preview = False
    finally:
        mat.spp_ready = True
    graph.build(mat)


class SPP_OT_reorder(bpy.types.Operator):
    bl_idname = "spp.reorder"
    bl_label = "Move Layers"
    bl_description = "Move a layer, folder or selection above, inside or below another layer"
    bl_options = {"UNDO","INTERNAL"}

    source: IntProperty(min=0,options={"SKIP_SAVE"})
    target: IntProperty(min=0,options={"SKIP_SAVE"})
    zone: EnumProperty(items=[("BEFORE","Above",""), ("INSIDE","Inside",""),
                              ("AFTER","Below","")], options={"SKIP_SAVE"})

    @classmethod
    def poll(cls,ctx):
        obj = ctx.active_object
        return bool(obj and obj.type=="MESH" and obj.active_material and obj.active_material.spp_ready
                    and ctx.mode in {"OBJECT","PAINT_TEXTURE"})

    def execute(self,ctx):
        mat = ctx.active_object.active_material
        try:
            move = plan(mat,self.source,self.target,self.zone)
        except ValueError as exc:
            self.report({"WARNING"},str(exc))
            return {"CANCELLED"}
        if not move.changed:
            return {"CANCELLED"}
        from . import ui
        paint = ctx.mode == "PAINT_TEXTURE" and targets.session(ctx,mat)
        if ctx.mode == "PAINT_TEXTURE":
            ui.end_paint(ctx)
        apply(mat,move)
        if paint and targets.current(mat)[0]:
            try:
                targets.select(ctx,mat,mat.spp_index,mat.spp_target,True)
            except (ValueError,RuntimeError) as exc:
                self.report({"WARNING"},str(exc)[:180])
        workspace.sync(ctx)
        return {"FINISHED"}


def check_mask(mat,source,target):
    layers = mat.spp_layers
    if not 0<=source<len(layers) or not 0<=target<len(layers) or source==target:
        raise ValueError("Choose a different destination")
    if not layers[source].mask:
        raise ValueError("Drag a mask thumbnail")
    if layers[target].mask or layers[target].masks:
        raise ValueError("Mask exists. Use Paste Mask to replace it")


class SPP_OT_copy_mask_to(bpy.types.Operator):
    bl_idname = "spp.copy_mask_to"
    bl_label = "Copy Mask to Layer"
    bl_description = "Drag a mask onto an unmasked layer or folder to copy it with its effects"
    bl_options = {"UNDO","INTERNAL"}

    source: IntProperty(min=0,options={"SKIP_SAVE"})
    target: IntProperty(min=0,options={"SKIP_SAVE"})

    @classmethod
    def poll(cls,ctx):
        return SPP_OT_reorder.poll(ctx)

    def execute(self,ctx):
        from . import ui
        mat = ctx.active_object.active_material
        try:
            check_mask(mat,self.source,self.target)
            rows = stack_tools.mask_data(mat.spp_layers[self.source])
        except (ValueError,RuntimeError,MemoryError) as exc:
            self.report({"WARNING"},str(exc)[:180] or "Not enough memory to copy this mask")
            return {"CANCELLED"}
        paint = ctx.mode=="PAINT_TEXTURE" and targets.session(ctx,mat)
        old = mat.spp_index,mat.spp_target
        if ctx.mode=="PAINT_TEXTURE":
            ui.end_paint(ctx)
        try:
            stack_tools.paste_data(mat,"MASK",mat.session_uid,rows,self.target)
        except (ValueError,RuntimeError,MemoryError) as exc:
            if paint:
                targets.select(ctx,mat,*old,True)
            self.report({"WARNING"},str(exc)[:180] or "Not enough memory to copy this mask")
            return {"CANCELLED"}
        if paint:
            try:
                targets.select(ctx,mat,self.target,"MASK",True)
            except (ValueError,RuntimeError) as exc:
                self.report({"WARNING"},str(exc)[:180])
        workspace.sync(ctx)
        return {"FINISHED"}
