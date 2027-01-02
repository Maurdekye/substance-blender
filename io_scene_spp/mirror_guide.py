"""Guides for local symmetry. Only the active Painter view draws guides."""
from math import cos, sin, tau
import traceback

import bpy
from bpy_extras.view3d_utils import (location_3d_to_region_2d, region_2d_to_origin_3d,
                                    region_2d_to_vector_3d)
from mathutils import Vector
import numpy as np

from . import symmetry as mirror
from .drawkit import ACCENT, ACTIVE, BG, FIELD, HOVER, INK, LINE, MUTED, PANEL, RAISED, SUBTLE, fade

COLORS = ((1.,.36,.32),(.52,.91,.45),(.31,.69,1.))
CACHE = {}
FAILED = set()


def reset(*_):
    CACHE.clear()
    FAILED.clear()


def invalidate(deps):
    if not CACHE:
        return
    for update in deps.updates:
        if update.is_updated_geometry and isinstance(update.id,(bpy.types.Mesh,bpy.types.Object)):
            uid = update.id.original.session_uid
            for key in tuple(CACHE):
                if uid in key[:2]:
                    del CACHE[key]


def build(obj,axes,section=True):
    # Cache geometry, never Blender references. This keeps undo, workspace
    # switches and saving a .blend independent of the draw callback.
    mesh = obj.data
    key = obj.original.session_uid,mesh.original.session_uid,axes,section
    if key in CACHE:
        return CACHE[key]
    if len(CACHE)>=4:
        CACHE.pop(next(iter(CACHE)))
    if not len(mesh.vertices):
        return ()
    bounds = np.asarray(obj.bound_box,np.float32)
    low,high = bounds.min(axis=0),bounds.max(axis=0)
    if section and len(mesh.loop_triangles):
        points = np.zeros((len(mesh.vertices),3),np.float32)
        mesh.vertices.foreach_get("co",points.ravel())
        indices = np.zeros((len(mesh.loop_triangles),3),np.int32)
        mesh.loop_triangles.foreach_get("vertices",indices.ravel())
    else:
        section = False
    data = []
    for name in axes:
        i = mirror.AXES.index(name)
        face = mirror.corners(low,high,i)
        lines = mirror.section(points,indices,i) if section else ()
        data.append((COLORS[i],face,lines))
    CACHE[key] = data
    return data


def draw_guides(ctx,axes):
    import gpu
    from gpu_extras.batch import batch_for_shader
    plane,section = mirror.option(ctx,"plane"),mirror.option(ctx,"section")
    if not (plane or section):
        return
    obj = ctx.active_object.evaluated_get(ctx.evaluated_depsgraph_get())
    geometry = build(obj,axes,section)
    sh = gpu.shader.from_builtin("UNIFORM_COLOR")
    edge = gpu.shader.from_builtin("POLYLINE_UNIFORM_COLOR")
    state = gpu.state
    old = state.blend_get(),state.depth_mask_get(),state.depth_test_get()
    def line(points,color,width):
        batch = batch_for_shader(edge,"LINES",{"pos":points})
        edge.bind()
        edge.uniform_float("color",color)
        edge.uniform_float("lineWidth",width)
        edge.uniform_float("viewportSize",state.viewport_get()[2:])
        batch.draw(edge)
    try:
        with gpu.matrix.push_pop():
            gpu.matrix.multiply_matrix(obj.matrix_world)
            state.blend_set("ALPHA")
            state.depth_mask_set(False)
            for color,face,lines in geometry:
                state.depth_test_set("LESS_EQUAL")
                if plane:
                    batch = batch_for_shader(sh,"TRIS",{"pos":face},indices=((0,1,2),(0,2,3)))
                    sh.bind()
                    sh.uniform_float("color",(*color,.075))
                    batch.draw(sh)
                    line(face[[0,1,1,2,2,3,3,0]],(*color,.70),1.4)
                if len(lines):
                    # Fine translucent silhouette on the far side, strong
                    # section where the plane reaches the visible surface.
                    state.depth_test_set("NONE")
                    line(lines,(*color,.27),1.8)
                    state.depth_test_set("LESS_EQUAL")
                    line(lines,(*color,.98),2.3)
    finally:
        state.blend_set(old[0])
        state.depth_mask_set(old[1])
        state.depth_test_set(old[2])


def model_overlay():
    from . import deck,interaction
    ctx = bpy.context
    if not (ctx.window and deck.active(ctx) and ctx.mode in {"PAINT_TEXTURE","OBJECT"}):
        return
    axes = mirror.active(ctx)
    if not axes or "guides" in FAILED or not ctx.active_object.visible_get(viewport=ctx.space_data):
        return
    try:
        draw_guides(ctx,axes)
    except Exception as exc:
        FAILED.add("guides")
        interaction._errors.add(("symmetry",type(exc).__name__,str(exc)[:180]))
        print("Painter draw: symmetry",exc,flush=True)
        traceback.print_exc()


def ghost_centers(ctx,xy,axes):
    """Project reflected brush centers. The native brush still owns the dab."""
    obj = ctx.active_object.evaluated_get(ctx.evaluated_depsgraph_get())
    world = obj.matrix_world
    if abs(world.to_3x3().determinant())<1.e-20:
        return []
    r,view = ctx.region,ctx.region_data
    inv = world.inverted()
    ro = inv@region_2d_to_origin_3d(r,view,xy)
    rd = inv.to_3x3()@region_2d_to_vector_3d(r,view,xy)
    hit,point,normal,face = obj.ray_cast(ro,rd.normalized())
    if not hit:
        return []
    result = []
    for signs in mirror.reflections(axes):
        pos = world@Vector(tuple(v*s for v,s in zip(point,signs)))
        p = location_3d_to_region_2d(r,view,pos)
        if not p or not (0<=p.x<r.width and 0<=p.y<r.height):
            continue
        if (p-Vector(xy)).length<2 or any((p-q).length<2 for q in result):
            continue
        result.append(p)
    return result


_CURSOR = None
_RING = np.asarray([(cos(t*tau/64),sin(t*tau/64),0.) for t in range(65)],np.float32)


def cursor(xy):
    from . import deck,gestures,interaction,material_picker,particle_tool,path_tool,region_tool
    ctx = bpy.context
    if (not ctx.window or not deck.active(ctx) or not ctx.area or ctx.area.type!="VIEW_3D"
            or ctx.mode!="PAINT_TEXTURE" or "cursor" in FAILED):
        return
    # WindowManager.draw_cursor_add receives window pixels. Ray cast,
    # hit-test in region coordinates, including in Split view.
    xy = (xy[0]-ctx.region.x,xy[1]-ctx.region.y)
    axes = mirror.active(ctx)
    if (not axes or not mirror.option(ctx,"cursor") or interaction.blocked(ctx,ctx.region,*xy)
            or particle_tool.active(ctx) or region_tool.active(ctx) or path_tool.active(ctx)
            or material_picker.active(ctx)):
        return
    try:
        if mirror.option(ctx,"hide") and any(op.bl_idname=="PAINT_OT_image_paint"
                                              for op in ctx.window.modal_operators):
            return
        paint = ctx.tool_settings.image_paint
        if not paint.brush or not paint.canvas or not ctx.active_object.visible_get(viewport=ctx.space_data):
            return
        centers = ghost_centers(ctx,xy,axes)
        if not centers:
            return
        import gpu
        from gpu_extras.batch import batch_for_shader
        radius = max(2,gestures.size_parent(paint).size*.5)
        sh = gpu.shader.from_builtin("UNIFORM_COLOR")
        old = gpu.state.blend_get()
        try:
            gpu.state.blend_set("ALPHA")
            for center in centers:
                # WM draws cursors in the full window. The region origin is
                # not necessarily zero when an asset shelf or 2D view is open.
                origin = np.array((center.x+ctx.region.x,center.y+ctx.region.y,0.),np.float32)
                for half_width,col in ((1.75,(.03,.08,.09,.62)),(.85,(.38,.99,.78,1.))):
                    strip = np.empty((2*len(_RING),3),np.float32)
                    strip[0::2] = origin+_RING*(radius+half_width)
                    strip[1::2] = origin+_RING*(radius-half_width)
                    ring = batch_for_shader(sh,"TRI_STRIP",{"pos":strip})
                    sh.bind()
                    sh.uniform_float("color",col)
                    ring.draw(sh)
        finally:
            gpu.state.blend_set(old)
    except Exception as exc:
        FAILED.add("cursor")
        interaction._errors.add(("cursor",type(exc).__name__,str(exc)[:180]))
        print("Painter draw: mirror cursor",exc,flush=True)
        traceback.print_exc()


def register():
    global _CURSOR
    if _CURSOR is None and not bpy.app.background:
        _CURSOR = bpy.types.WindowManager.draw_cursor_add(cursor,(),"VIEW_3D","WINDOW")


def unregister():
    global _CURSOR
    if _CURSOR is not None:
        bpy.types.WindowManager.draw_cursor_remove(_CURSOR)
        _CURSOR = None
    reset()


def settings(ctx):
    from . import interaction
    return interaction.state(ctx)


def close(ctx):
    from . import deck
    if settings(ctx).pop("mirror_options",None):
        deck.refresh(ctx)


def toggle(ctx):
    from . import deck
    state = settings(ctx)
    if state.get("mirror_options"):
        close(ctx)
        return
    host = ctx.area if ctx.area.type in {"VIEW_3D","IMAGE_EDITOR"} else next(
        (a for a in ctx.screen.areas if a.type=="VIEW_3D"),None)
    if not host:
        host = next((a for a in ctx.screen.areas if a.type=="IMAGE_EDITOR"),None)
    if host:
        state["mirror_options"] = host.as_pointer()
        deck.refresh(ctx)


def draw(page,ctx,cache):
    from . import drawkit
    if settings(ctx).get("mirror_options")!=ctx.area.as_pointer() or not mirror.mesh(ctx):
        return
    if page.w<193 or page.h<240:
        return
    p = drawkit.Page(ctx.region.width,ctx.region.height,page.s,page.hover)
    w = min(251,p.w-16)
    h = min(238,p.h-57)
    anchor = next((a.box for a in page.hits if a.action in {
        ("TOOL","MIRROR"),("PHYSICS","MIRROR")} and a.box[1]<38),None)
    center = (anchor[0]+anchor[2]/2 if anchor else p.w*.5)
    x = round(min(p.w-w-8,max(8,center-w/2)))
    y = 49
    p.hit((x,y,w,h),("MIRROR_CFG","PANEL"))
    p.rect(x-2,y-1,w+4,h+5,fade(BG,.44),10)
    p.rect(x,y,w,h,PANEL,9)
    axes = mirror.active(ctx)
    p.button((x+9,y+8,w-52,28),("MIRROR_CFG","TOGGLE"),"Toggle symmetry    L","mirror",
             "Symmetry" if axes else "Symmetry off",bg=RAISED,active=bool(axes))
    p.button((x+w-37,y+8,28,28),("MIRROR_CFG","CLOSE"),"Close    Esc","close",size=14)
    dy = y+43
    pitch = (w-14)/3
    for j,name in enumerate(mirror.AXES):
        left = x+9+j*pitch
        p.button((left,dy,pitch-4,29),("MIRROR_CFG",name),"Mirror across local "+name,
                 label=name,active=name in axes,bg=FIELD)
        p.dot(left+12,dy+14,3.5,(*COLORS[j],1.) if name in axes else SUBTLE)
    dy += 37
    if h>=229:
        p.text(x+12,dy+10,"3D guides",MUTED,12,w-24)
        dy += 24
    pitch = min(31,(y+h-8-dy)/4)
    tips = ("Show the mirror plane","Trace the plane on the active mesh",
            "Preview reflected 3D brush centers","Hide reflected cursors while painting")
    for (key,(title,_)),tip in zip(mirror.OPTIONS.items(),tips):
        on = mirror.option(ctx,key)
        p.button((x+9,dy,w-18,pitch-3),("MIRROR_CFG",key),tip,label=title,
                 bg=ACTIVE if on else FIELD,fg=ACCENT if on else MUTED)
        p.dot(x+21,dy+(pitch-3)/2,3,ACCENT if on else SUBTLE)
        dy += pitch
    p.paint(cache,(ctx.region.as_pointer(),"SYMMETRY"))
    page.hits.extend(p.hits)


class SPP_OT_symmetry(bpy.types.Operator):
    bl_idname = "spp.symmetry"
    bl_label = "Mirror Strokes"
    bl_options = {"REGISTER","UNDO","INTERNAL"}
    action: bpy.props.EnumProperty(items=[(k,k.title(),"") for k in ("TOGGLE","RESET",*mirror.AXES,*mirror.OPTIONS)],
                                   options={"SKIP_SAVE"})

    def execute(self,ctx):
        try:
            mirror.change(ctx,self.action)
        except (RuntimeError,ValueError) as exc:
            self.report({"WARNING"},str(exc)[:150])
            return {"CANCELLED"}
        return {"FINISHED"}


class SPP_OT_close_symmetry(bpy.types.Operator):
    bl_idname = "spp.close_symmetry"
    bl_label = "Close Symmetry"
    bl_options = {"INTERNAL"}

    @classmethod
    def poll(cls,ctx):
        from . import deck
        return bool(ctx.window and ctx.screen and deck.active(ctx) and settings(ctx).get("mirror_options"))

    def execute(self,ctx):
        close(ctx)
        return {"FINISHED"}


def command(ctx,key):
    if key=="CLOSE":
        close(ctx)
    elif key!="PANEL":
        bpy.ops.spp.symmetry("EXEC_DEFAULT",True,action=key)


def native(layout,ctx):
    row = layout.row(align=True)
    axes = mirror.active(ctx)
    row.operator("spp.symmetry",text="Mirror",depress=bool(axes)).action = "TOGGLE"
    for name in mirror.AXES:
        row.operator("spp.symmetry",text=name,depress=name in axes).action = name


CLASSES = (SPP_OT_symmetry,SPP_OT_close_symmetry)
