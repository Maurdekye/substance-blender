"""Deferred click and drag gestures for the dedicated layer list."""
from time import monotonic

import bpy

from . import deck, order, studio, workspace


def begin(op, ctx, event, hit):
    from . import interaction, interface
    if (deck.kind(ctx.area) != deck.DOCK or event.type != "LEFTMOUSE" or event.value != "PRESS"
            or event.shift or event.ctrl or event.alt or event.oskey
            or hit.action[0] not in {"ROW","TARGET"}):
        return False
    op.copy_mask = hit.action[0] == "TARGET" and hit.action[2] == "MASK"
    op.origin = (event.mouse_x,event.mouse_y)
    op.identity = interface.subject(ctx)
    op.pressed = hit
    op.dragging = False
    op.drop = None
    op.clock = None
    op.after = 0.
    op.data = interaction.state(ctx)
    ctx.window_manager.modal_handler_add(op)
    return True


def finish(op,ctx):
    if op.clock:
        ctx.window_manager.event_timer_remove(op.clock)
        op.clock = None
    if op.dragging and ctx.window:
        ctx.window.cursor_modal_restore()
    op.data.pop("drag",None)
    op.pressed = None
    deck.refresh(ctx)


def landing(mat, hits, y):
    rows = [h for h in hits if h.action and h.action[0]=="ROW"]
    if not rows:
        return None
    target = min(rows,key=lambda h:abs(h.box[1]+h.box[3]/2-y))
    i = target.action[1]
    fraction = (y-target.box[1])/target.box[3]
    layer = mat.spp_layers[i]
    if layer.folder and .24 <= fraction <= .76:
        return i,"INSIDE"
    return i,("BEFORE" if fraction < .5 else "AFTER")


def track(op,ctx,event):
    from . import interaction
    region = interaction.region(ctx)
    if event.type != "TIMER":
        op.xy = interaction.local(ctx,event,region)
    x,y = op.xy
    op.drop = None
    op.data.pop("drag",None)
    ctx.area.tag_redraw()
    for box,key,first,limit in region.get("scrolls",()):
        if key != "layers":
            continue
        left,top,w,h = box
        if x < left or x >= left+w or y < top or y > top+h:
            return
        mat = studio.material(ctx)
        source = op.pressed.action[1]
        dest = landing(mat,region.get("hits",()),y)
        if not dest:
            return
        target,zone = dest
        if event.type=="TIMER":
            step = -1 if y < top+22 else 1 if y > top+h-22 else 0
            if step and 0 <= first+step <= limit:
                from . import folders
                visible = [i for i,on in enumerate(folders.visibility(mat.spp_layers)) if on]
                next_row = visible.index(target)+step
                if 0 <= next_row < len(visible):
                    target = visible[next_row]
                    zone = "AFTER" if step > 0 else "BEFORE"
                    op.data["layers"] = first+step
        if source == target:
            return
        try:
            if op.copy_mask:
                order.check_mask(mat,source,target)
                op.drop = (source,target,"MASK")
                op.data["drag"] = (*op.drop,"")
                return
            move = order.plan(mat,source,target,zone)
        except ValueError as exc:
            op.data["drag"] = (source,target,"INVALID",str(exc))
            return
        if move.changed:
            op.drop = (source,target,zone)
            op.data["drag"] = (*op.drop,"")
        return


def modal(op,ctx,event):
    from . import interaction, interface
    if (event.type in {"ESC","RIGHTMOUSE","WINDOW_DEACTIVATE"}
            or not interaction.supported(ctx) or deck.kind(ctx.area) != deck.DOCK
            or op.identity != interface.subject(ctx)):
        finish(op,ctx)
        return {"CANCELLED"}
    if event.type == "MOUSEMOVE" and not op.dragging:
        distance = (event.mouse_x-op.origin[0])**2+(event.mouse_y-op.origin[1])**2
        if distance > (5*ctx.preferences.system.ui_scale)**2:
            op.dragging = True
            op.clock = ctx.window_manager.event_timer_add(.12,window=ctx.window)
            op.after = monotonic()+.35
            ctx.window.cursor_modal_set("HAND")
    if event.type=="TIMER":
        if op.dragging and monotonic() >= op.after:
            op.after = monotonic()+.096
            track(op,ctx,event)
        return {"PASS_THROUGH"}
    if op.dragging and event.type=="MOUSEMOVE":
        track(op,ctx,event)
    if event.type=="LEFTMOUSE" and event.value=="RELEASE":
        pressed = op.pressed
        if op.dragging:
            track(op,ctx,event)
        finish(op,ctx)
        if not op.dragging:
            interaction.command(ctx,pressed.action,event,pressed)
        elif op.drop:
            source,target,zone = op.drop
            area = interaction.main(ctx)
            with workspace.override(ctx,area):
                if zone=="MASK":
                    bpy.ops.spp.copy_mask_to("EXEC_DEFAULT",True,source=source,target=target)
                else:
                    bpy.ops.spp.reorder("EXEC_DEFAULT",True,source=source,target=target,zone=zone)
        deck.refresh(ctx)
        return {"FINISHED"}
    return {"RUNNING_MODAL"}
