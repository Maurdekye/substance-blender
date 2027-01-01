"""Single undo step for an interactive path. Escape leaves the canvas untouched."""
import traceback

import bpy
from bpy.app.handlers import persistent
from bpy.props import BoolProperty

from . import deck, drawkit, graph, path_editor, path_layers as paths, path_ui, region_tool, studio

CANVAS = {"VIEW_3D","IMAGE_EDITOR"}
RUN = {"RUNNING_MODAL"}
PASS = {"PASS_THROUGH"}
CANCEL = {"CANCELLED"}


_hidden = {}


def hidden(mat):
    entry = _hidden.get(getattr(mat,"session_uid",None))
    return entry[:2] if entry else (-1,-1)


def hide_previous(mat,s):
    """Hide the generated mark under its replacement, keeping the real layer data intact."""
    if not s.edit or s.separate or not mat.node_tree:
        return
    if mat.session_uid in _hidden:
        raise ValueError("Finish the path already open on this material")
    i = mat.spp_index
    row = paths.selected(mat)
    j = graph.selected(mat).mask_index if s.mask else -1
    prefix = f"SPP {i} "
    name = prefix+f"item {j} alpha" if s.mask else prefix+"opacity"
    node = mat.node_tree.nodes.get(name)
    if node:
        s.gain = float(row.opacity)
        entry = (i,j,name,node.as_pointer(),float(node.inputs[1].default_value))
        s.hidden = mat.session_uid
        _hidden[mat.session_uid] = entry
        node.inputs[1].default_value = 0.


def reveal(uid):
    entry = _hidden.pop(uid,None)
    if not entry:
        return
    mat = next((m for m in bpy.data.materials if m.session_uid==uid),None)
    node = mat.node_tree.nodes.get(entry[2]) if mat and mat.node_tree else None
    if node and node.as_pointer()==entry[3] and node.inputs[1].default_value==0.:
        node.inputs[1].default_value = entry[4]


@persistent
def reveal_all(*_):
    for uid in tuple(_hidden):
        reveal(uid)


def active(ctx):
    if not (ctx.window and ctx.screen):
        return
    from . import interaction
    return interaction._state.get((ctx.window.as_pointer(),ctx.screen.session_uid),{}).get("path")


def tag(ctx):
    if ctx and ctx.screen:
        deck.refresh(ctx)


def strip(ctx,page,s):
    path_ui.canvas(page,ctx,s)
    s.maps[ctx.region.as_pointer()] = (page.hits,page.s)


def ui_hit(s,r,xy):
    hits,scale = s.maps.get(r.as_pointer(),((),1.))
    return drawkit.pick(hits,xy[0]/scale,(r.height-xy[1])/scale)


class SPP_OT_path_options(bpy.types.Operator):
    bl_idname = "spp.path_options"
    bl_label = "Path Settings"
    bl_description = "Adjust the stroke, source, tiling, pressure and projection depth"
    bl_options = {"INTERNAL"}

    def invoke(self,ctx,event):
        s = active(ctx)
        if s:
            s.pop_before = s.snapshot(ctx)
        return ctx.window_manager.invoke_popup(self,width=345)

    def draw(self,ctx):
        path_ui.settings(self.layout,ctx.window_manager.spp_path,active(ctx))

    def execute(self,ctx):
        tag(ctx)
        return {"FINISHED"}


class SPP_OT_path(bpy.types.Operator):
    bl_idname = "spp.path"
    bl_label = "Paint Along Path"
    bl_description = "Place points on the model or UVs to paint a line, ribbon or brush trail"
    bl_options = {"UNDO","BLOCKING"}

    edit: BoolProperty(name="Edit selected path",options={"SKIP_SAVE"})

    @classmethod
    def poll(cls,ctx):
        return bool(ctx.window and ctx.screen and studio.material(ctx) and
                    ctx.mode in {"OBJECT","PAINT_TEXTURE"} and not active(ctx))

    def invoke(self,ctx,event):
        from . import brush_panel, interaction, pattern_transform, particle_tool
        if ctx.scene.spp_paint.quick:
            self.report({"WARNING"},"Finish Quick Mask before starting a path")
            return CANCEL
        try:
            s = path_editor.Editor(ctx,self.edit)
            hide_previous(studio.material(ctx),s)
        except (ValueError,RuntimeError,AttributeError,MemoryError) as exc:
            self.report({"WARNING"},str(exc)[:180])
            return CANCEL
        region_tool.stop(ctx)
        particle_tool.stop(ctx)
        pattern_transform.stop(ctx)
        brush_panel.close(ctx)
        self.host = (ctx.window.as_pointer(),ctx.screen.session_uid)
        self.editor = s
        self.slide = None
        s.drag_area = None
        s.pop_before = None
        interaction.state(ctx)["path"] = s
        ctx.window_manager.modal_handler_add(self)
        region_tool.sync_cursors()
        tag(ctx)
        return RUN

    def cancel(self,ctx):
        from . import interaction
        if getattr(self,"editor",None):
            reveal(self.editor.hidden)
        session = interaction._state.get(getattr(self,"host",None))
        if session and session.get("path") is getattr(self,"editor",None):
            session.pop("path",None)
        self.editor = None
        if hasattr(bpy.types.WindowManager,"spp_path"):
            region_tool.sync_cursors()
            tag(ctx)

    def finish(self,ctx):
        s = self.editor
        separate = s.commit(ctx)
        self.cancel(ctx)
        if separate:
            self.report({"INFO"},"Kept your painted version and created a new path")
        return {"FINISHED"}

    def popup(self,ctx):
        bpy.ops.spp.path_options("INVOKE_DEFAULT")
        return RUN

    def scrub(self,ctx,event):
        action,start,value,width,old = self.slide
        step = (event.mouse_x-start)/max(width,32.)
        if event.shift:
            step *= .1
        if action=="WIDTH":
            ctx.window_manager.spp_path.width = max(.0001,min(1.,value+.16*step))
        else:
            for i in self.editor.picked:
                self.editor.points[i].pressure = max(0.,min(1.,value+step))
        self.editor.sync(ctx)
        if event.type=="LEFTMOUSE" and event.value=="RELEASE":
            self.slide = None
            self.editor.changed(ctx,old)
        return RUN

    def button(self,ctx,event,hit):
        s = self.editor
        if not hit.action or hit.action[0]!="CURVE":
            s.message = "Apply the path or press Esc before switching tools"
            return RUN
        _,action,*args = hit.action
        s.message = ""
        if action=="TAB":
            s.section = args[0]
            return RUN
        if action=="ASSET":
            s.choose(ctx,*args)
            return RUN
        if action=="PAGE":
            s.pages[s.section] = max(0,min(s.limit,s.pages.get(s.section,0)+args[0]))
            return RUN
        if action=="CLEAR":
            ctx.window_manager.spp_brush_search = ""
            ctx.window_manager.spp_brush_category = "ALL"
            return RUN
        if action=="OPTIONS" or event.type=="RIGHTMOUSE":
            return self.popup(ctx)
        if action=="CANCEL":
            self.cancel(ctx)
            return CANCEL
        if action=="APPLY":
            return self.finish(ctx)
        if action in {"WIDTH","PRESSURE"}:
            value = s.data["width"] if action=="WIDTH" else s.points[s.index].pressure
            self.slide = (action,event.mouse_x,value,hit.box[2]*ctx.preferences.system.ui_scale,s.snapshot(ctx))
            return RUN
        s.change(ctx,action,*args)
        return RUN

    def modal(self,ctx,event):
        s = self.editor
        try:
            if (not s or not hasattr(bpy.types.WindowManager,"spp_path") or active(ctx) is not s or
                    ctx.mode not in {"OBJECT","PAINT_TEXTURE"} or path_editor.key(ctx)!=s.identity):
                self.cancel(ctx)
                return CANCEL
            if event.type.startswith("TIMER") or event.type in {"INBETWEEN_MOUSEMOVE","WINDOW_DEACTIVATE"}:
                return PASS
            if s.pop_before is not None:
                s.defaults(ctx)
                s.changed(ctx,s.pop_before)
                s.pop_before = None
            result = self.handle(ctx,event)
            if result==RUN:
                tag(ctx)
            return result
        except (ValueError,RuntimeError,MemoryError) as exc:
            s.message = str(exc)[:180] or "Reduce the path width or project resolution"
            tag(ctx)
            return RUN
        except Exception as exc:
            traceback.print_exc()
            self.report({"ERROR"},"Path tool • "+str(exc)[:140])
            self.cancel(ctx)
            return CANCEL

    def handle(self,ctx,event):
        s = self.editor
        key = event.type
        press = event.value in {"PRESS","DOUBLE_CLICK"}
        if key=="ESC" and press:
            self.cancel(ctx)
            return CANCEL
        if self.slide:
            return self.scrub(ctx,event)
        area,r,xy = path_editor.region_at(ctx,event)
        model = bool(area and area.type in CANVAS)
        if s.drag:
            if key=="LEFTMOUSE" and event.value=="RELEASE":
                s.release(ctx)
            elif key=="MOUSEMOVE" and model and area.as_pointer()==s.drag_area:
                with ctx.temp_override(area=area,region=r):
                    s.move(ctx,xy,event.alt,event.ctrl,event.shift)
            return RUN
        if area and deck.kind(area)==deck.SHELF and key in {"WHEELDOWNMOUSE","WHEELUPMOUSE"}:
            delta = 1 if key=="WHEELDOWNMOUSE" else -1
            s.pages[s.section] = min(getattr(s,"limit",0),max(0,s.pages.get(s.section,0)+delta))
            return RUN
        if key in {"MIDDLEMOUSE","WHEELDOWNMOUSE","WHEELUPMOUSE","TRACKPADPAN","TRACKPADZOOM",
                   "NDOF_MOTION","NUMPAD_1","NUMPAD_2","NUMPAD_3","NUMPAD_4","NUMPAD_5",
                   "NUMPAD_6","NUMPAD_7","NUMPAD_8","NUMPAD_9","NUMPAD_PERIOD","HOME"}:
            return PASS if model else RUN
        if event.alt and key in {"LEFTMOUSE","RIGHTMOUSE"}:
            return PASS if model else RUN
        hit = ui_hit(s,r,xy) if area else None
        if key=="MOUSEMOVE":
            s.hover = hit
            s.highlight = None
            if model and not hit:
                with ctx.temp_override(area=area,region=r):
                    s.highlight = s.near(ctx,xy)
            return RUN
        if not press:
            return RUN
        if key in {"RET","NUMPAD_ENTER"}:
            return self.finish(ctx)
        if key=="RIGHTMOUSE" and area:
            return self.popup(ctx)
        if key=="LEFTMOUSE":
            if hit:
                return self.button(ctx,event,hit)
            if model:
                s.drag_area = area.as_pointer()
                with ctx.temp_override(area=area,region=r):
                    s.click(ctx,xy,event.shift,event.ctrl,event.value=="DOUBLE_CLICK")
            else:
                s.message = "Apply or cancel this path before changing tools"
            return RUN
        if key=="SPACE":
            return self.popup(ctx)
        if key=="Z" and (event.ctrl or event.oskey):
            s.change(ctx,"REDO" if event.shift else "UNDO")
        elif key=="Y" and event.ctrl:
            s.change(ctx,"REDO")
        elif key=="A" and (event.ctrl or event.oskey):
            s.change(ctx,"ALL")
        elif not (event.ctrl or event.oskey or event.alt):
            if key in {"LEFT_BRACKET","RIGHT_BRACKET"}:
                s.change(ctx,"WIDTH",s.data["width"]*(.85 if key=="LEFT_BRACKET" else 1./.85))
            elif key=="X" and s.mask:
                s.change(ctx,"INK")
            elif key in {"DEL","BACK_SPACE","C","H","T","R","V","L"}:
                s.change(ctx,{"DEL":"DELETE","BACK_SPACE":"DELETE","C":"CLOSE","H":"GUIDES",
                              "T":"HANDLES","R":"REVERSE","V":"CORNER","L":"MIRROR"}[key])
        return RUN


CLASSES = SPP_OT_path_options, SPP_OT_path
