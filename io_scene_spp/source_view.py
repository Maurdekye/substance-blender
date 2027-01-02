"""Browse the imported stack before spending time and memory on reconstruction."""
import bpy
from bpy.props import BoolProperty,EnumProperty,IntProperty

from . import deck, detail, graph, rebuild, studio, targets
from .drawkit import (BG,PANEL,RAISED,FIELD,LINE,SUBTLE,MUTED,INK,ACCENT,ACTIVE,HOVER,ALERT,
                      raw_chip,srgb)


def folded(state,mat,index):
    default = bool(index>=0 and mat.spp_source[index].get("collapsed",False))
    return default != ((mat.session_uid,index) in state.get("source_folds",()))


def entries(state,mat):
    """Negative indices are placeholders. They are never indices into spp_layers."""
    if not mat.spp_source or any(l.source=="REBUILD" for l in mat.spp_layers):
        return []
    result = [-1]
    if folded(state,mat,-1):
        return result
    hidden = None
    for index,row in enumerate(mat.spp_source):
        if hidden is not None and row.depth>hidden:
            continue
        hidden = row.depth if row.folder and folded(state,mat,index) else None
        result.append(-2-index)
    return result


def header(p,mat,state,y,step):
    w = p.w
    h,mid = step-3,y+(step-3)*.5
    collapsed = folded(state,mat,-1)
    count = len(mat.spp_source)
    message = "Expand original layers" if collapsed else "Collapse original layers"
    box = (8,y,w-18,h)
    hover = p.hit(box,("ORIGINAL","FOLD",-1),message+"   •   Right-click for source options")
    p.rect(*box,HOVER if hover else PANEL,5)
    p.icon("right" if collapsed else "down",23,mid,MUTED,14)
    left = 38
    if w>292:
        thumb = raw_chip(graph.get_image(mat,1))
        if thumb:
            p.image(thumb,left,mid-11,22,22)
            left += 29
    right = w-15
    bw = 60 if w>273 else 29
    p.button((right-bw,mid-12,bw,24),("POP","SOURCE"),"Source settings and rebuild resolution",
             "adjust",mat.spp_rebuild_size if bw>30 else "",bg=FIELD,size=12)
    right -= bw+4
    if any(graph.get_image(mat,flag) for _,_,flag,*_ in graph.CHANNEL_INFO):
        on = state.get("source_match",True)
        fast = on and state.get("source_fast",False)
        title = ("Use the saved difference. Shift-click for "+
                 ("precise CPU matching." if fast else "faster GPU matching. Small details may differ."))
        bw = 60 if w>290 else 26
        p.button((right-bw,mid-12,bw,24),("ORIGINAL","MATCH",-1),title,
                 "check" if on else "layers",("Fast" if fast else "Match") if bw>30 else "",
                 active=on,bg=FIELD,size=12)
        right -= bw+6
    p.text(left,mid,"Original  ·  "+str(count),INK,13,right-left)


def thumbnail(p,row,x,y,side):
    p.rect(x,y,side,side,LINE,5)
    p.rect(x+1,y+1,side-2,side-2,BG,4)
    mid = x+side*.5,y+side*.5
    if row.folder:
        p.icon("folder",*mid,MUTED,17)
        return
    image = next((ref.image for ref in row.inputs if ref.role=="Color" and ref.image),None)
    chip = raw_chip(image)
    if chip:
        p.image(chip,x+2,y+2,side-4,side-4)
    elif "color" in row:
        p.rect(x+2,y+2,side-4,side-4,srgb(row["color"]),3)
    elif row.swatches:
        p.rect(x+2,y+2,side-4,side-4,srgb(row.swatches[0].color),3)
        p.icon("brush",*mid,INK,13)
    else:
        p.icon("fill" if row.fill else "brush",*mid,SUBTLE,15)


def draw(p,mat,state,entry,y,step):
    if entry==-1:
        return header(p,mat,state,y,step)
    index = -2-entry
    row = mat.spp_source[index]
    name = row.name.split("  [")[0] or ("Folder" if row.folder else "Layer")
    mid = y+(step-2)*.5
    box = (8,y,p.w-18,step-2)
    hint = "Open "+name+" for editing. The first click rebuilds this texture set."
    hover = p.hit(box,("ORIGINAL","CONTENT",index),hint)
    if hover:
        p.rect(*box,HOVER,5)
    p.button((12,mid-13,26,26),("ORIGINAL","EYE",index),"Rebuild and change visibility",
             "eye" if row.enabled else "hidden",fg=MUTED if row.enabled else SUBTLE,size=15)
    x = 42+min(6,row.depth)*min(10,max(3,(p.w-185)/6))
    if row.folder:
        p.button((x-3,mid-13,17,26),("ORIGINAL","FOLD",index),"Expand or collapse without rebuilding",
                 "right" if folded(state,mat,index) else "down",size=14)
        x += 16
    side = min(28,step-7)
    thumbnail(p,row,x,mid-side*.5,side)
    x += side+6
    if row.masked:
        mask = (x,mid-side*.5,side,side)
        hover_mask = p.hit(mask,("ORIGINAL","MASK",index),"Edit mask   •   Alt-click to preview   •   Shift-click to toggle")
        p.rect(*mask,ACCENT if hover_mask else LINE if row.mask_enabled else ALERT,4)
        p.rect(x+1,mid-side*.5+1,side-2,side-2,BG,3)
        p.icon("mask",x+side*.5,mid,MUTED if row.mask_enabled else ALERT,17)
        x += side+6
    right = p.w-21
    if row.has_effect and right-x>104:
        p.text(right,mid,"fx",SUBTLE,12,20,"RIGHT")
        right -= 22
    p.text(x,mid,name,INK if hover else MUTED if row.enabled else SUBTLE,13,max(1,right-x))


def command(context,args,event):
    from . import interaction
    state = interaction.state(context)
    action,index = args
    mat = studio.material(context)
    if not mat or not mat.spp_source:
        return
    if event.type=="RIGHTMOUSE":
        return bpy.ops.spp.options("INVOKE_DEFAULT",section="SOURCE")
    if action=="FOLD":
        flags = state.setdefault("source_folds",set())
        flags.symmetric_difference_update({(mat.session_uid,index)})
        deck.refresh(context)
        return
    if action=="DETAIL":
        return bpy.ops.spp.saved_detail("EXEC_DEFAULT",True,index=index,follow=event.shift)
    if action=="MATCH":
        if event.shift:
            state["source_fast"] = not (state.get("source_match",True) and state.get("source_fast",False))
            state["source_match"] = True
        else:
            state["source_match"] = not state.get("source_match",True)
            state["source_fast"] = False
        deck.refresh(context)
        return
    return bpy.ops.spp.open_original("EXEC_DEFAULT",True,index=index,part=action,
        match=state.get("source_match",True),fast=state.get("source_fast",False),
        preview=event.alt,toggle=event.shift and not event.alt)


def working_size(requested,count):
    for size in (4096,2048,1024,512,256):
        if size<=requested and count<=500 and count*size*size<=180_000_000:
            return size
    raise ValueError("This stack exceeds the 500-layer reconstruction limit")


def detail_button(p,mat,layer,index,right,mid):
    if not any(ready for _,_,ready in detail.candidates(mat,layer)):
        return right
    p.button((right-63,mid-12,63,24),("ORIGINAL","DETAIL",index),
             "Toggle saved detail. Shift-click to switch between following edits and a fixed match.",
             "check" if layer.retain_detail else "layers",
             "Auto" if layer.follow_edits else "Match",active=layer.retain_detail,bg=FIELD,size=12)
    return right-70


class SPP_OT_saved_detail(bpy.types.Operator):
    bl_idname = "spp.saved_detail"
    bl_label = "Toggle Saved Detail"
    follow: BoolProperty(default=False,options={"SKIP_SAVE"})
    bl_options = {"UNDO","INTERNAL"}
    index: IntProperty(default=-1,options={"SKIP_SAVE"})

    def execute(self,ctx):
        mat = studio.material(ctx)
        if not mat or not 0<=self.index<len(mat.spp_layers):
            return {"CANCELLED"}
        layer = mat.spp_layers[self.index]
        if not any(ready for _,_,ready in detail.candidates(mat,layer)):
            return {"CANCELLED"}
        if self.follow:
            layer.follow_edits = not layer.follow_edits
            layer.retain_detail = True
        else:
            layer.retain_detail = not layer.retain_detail
        deck.refresh(ctx)
        return {"FINISHED"}


class SPP_OT_open_original(bpy.types.Operator):
    bl_idname = "spp.open_original"
    bl_label = "Edit Original Layer"
    bl_description = "Reconstruct the imported stack and select this layer or mask"
    bl_options = {"UNDO","INTERNAL"}

    index: IntProperty(default=-1,options={"SKIP_SAVE"})
    part: EnumProperty(items=[(v,v.title(),"") for v in ("CONTENT","MASK","EYE")],options={"SKIP_SAVE"})
    match: BoolProperty(default=True,options={"SKIP_SAVE"})
    fast: BoolProperty(options={"SKIP_SAVE"})
    preview: BoolProperty(options={"SKIP_SAVE"})
    toggle: BoolProperty(options={"SKIP_SAVE"})

    @classmethod
    def poll(cls,ctx):
        mat = studio.material(ctx)
        return bool(mat and mat.spp_ready and mat.spp_source and rebuild.can_rebuild(ctx,mat)
                    and not any(l.source=="REBUILD" for l in mat.spp_layers))

    def execute(self,ctx):
        from . import interaction
        mat = studio.material(ctx)
        rows = mat.spp_source
        count = len(rows)
        if not 0<=self.index<count or (self.part=="MASK" and not rows[self.index].masked):
            return {"CANCELLED"}
        preferred = mat.spp_rebuild_size
        try:
            size = working_size(int(preferred),count)
        except ValueError as exc:
            self.report({"WARNING"},str(exc))
            return {"CANCELLED"}
        before = len(mat.spp_layers)
        win = ctx.window
        if win:
            win.cursor_modal_set("WAIT")
        try:
            mat.spp_rebuild_size = str(size)
            try:
                match = ("FAST" if self.fast else "CPU") if self.match else None
                status = rebuild.build_rows(self,ctx,rows,match=match)
            finally:
                mat.spp_rebuild_size = preferred
            if status!={"FINISHED"}:
                return status
            if str(size)!=preferred:
                self.report({"INFO"},f"Opened {count} layers at {size} px to limit memory use")
            state = interaction.state(ctx) if win else {}
            index = before+1+self.index
            for i,row in enumerate(rows):
                if row.folder:
                    mat.spp_layers[before+1+i].folded = folded(state,mat,i)
            layer = mat.spp_layers[index]
            if self.part=="EYE":
                layer.visible = not layer.visible
            mask = self.part=="MASK" and layer.mask
            if mask and self.toggle:
                layer.use_mask = not layer.use_mask
            part = "MASK" if mask else "CONTENT"
            try:
                targets.select(ctx,mat,index,part,paint=self.part!="EYE" and not (mask and (self.toggle or self.preview)),
                               preview=bool(mask and self.preview))
            except (ValueError,RuntimeError) as exc:
                self.report({"WARNING"},"Layer opened. "+str(exc)[:120])
            studio.focus(ctx,"MASK" if mask else "LAYER")
            deck.refresh(ctx)
            return {"FINISHED"}
        finally:
            if win:
                win.cursor_modal_restore()
