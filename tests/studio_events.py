"""Private-window input for opt-in studio tests. No operating-system events."""
import traceback

import bpy

from io_scene_spp import deck, interaction, projection, targets, workspace

ctx = bpy.context

def find_area(role):
    return next(area for area in ctx.screen.areas if deck.kind(area) == role)


def center(role="VIEW_3D"):
    with workspace.override(ctx,find_area(role)):
        region = ctx.region
        return region.x+region.width//2, region.y+region.height//2


def button(action, role):
    with workspace.override(ctx,find_area(role)):
        page = interaction.region(ctx)
        for hit in page["hits"]:
            if hit.action == action:
                x,y,w,h = hit.box
                scale = page["scale"]
                r = ctx.region
                return round(r.x+(x+w/2)*scale), round(r.y+r.height-(y+h/2)*scale)
        raise AssertionError(("Missing control",action,role))


def event(xy,key="MOUSEMOVE",value="NOTHING",**kwargs):
    ctx.window.event_simulate(type=key,value=value,x=xy[0],y=xy[1],**kwargs)


def drag(start,end=None):
    event(start)
    yield .11
    event(start,"LEFTMOUSE","PRESS")
    yield .09
    if end:
        for i in range(1,7):
            event(tuple(round(a+(b-a)*i/6) for a,b in zip(start,end)))
            yield .05
    event(end or start,"LEFTMOUSE","RELEASE")
    yield .45
    assert not interaction._errors


def hit(action,role=deck.DOCK):
    yield from drag(button(action,role))


def undo(redo=False):
    xy = button(("POP","VIEW"),deck.DOCK)
    event(xy)
    yield .13
    event(xy,"LEFT_CTRL","PRESS",ctrl=True)
    if redo:
        event(xy,"LEFT_SHIFT","PRESS",ctrl=True,shift=True)
    yield .08
    event(xy,"Z","PRESS",ctrl=True,shift=redo)
    yield .08
    event(xy,"Z","RELEASE",ctrl=True,shift=redo)
    if redo:
        event(xy,"LEFT_SHIFT","RELEASE",ctrl=True)
    event(xy,"LEFT_CTRL","RELEASE")
    yield .6


def canvas():
    mat = ctx.active_object.active_material
    image = ctx.tool_settings.image_paint.canvas
    assert ctx.mode == "PAINT_TEXTURE" and targets.session(ctx,mat)
    assert image and image == targets.current(mat)[0]
    return projection.rgba(image)



def run(steps):
    def advance():
        try:
            return next(steps)
        except StopIteration:
            bpy.ops.wm.quit_blender()
        except Exception:
            traceback.print_exc()
            bpy.ops.wm.quit_blender()
    bpy.app.timers.register(advance,first_interval=.5)
