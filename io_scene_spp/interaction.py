"""Input and rendering limited to the Painter studio's own window regions."""
import json
import traceback
import bpy
from bpy.app.handlers import persistent

from . import asset_search, favorites, geometry_ui, particle_tool, particle_ui, material_picker
from . import path_tool, region_tool, region_ui, effect_ui, mask_stack, pattern_edit, pattern_transform, brush_panel
from . import deck, workspace, drawkit, interface, drag, order, sheet_render, shelf_drag, drop, uv_stamps
from bpy.props import StringProperty, IntProperty
from . import graph, studio, popups, targets, tools, paint_history, palette, gestures
from . import stencil_view, stencil_move, tip_stack, mirror_guide

_handles = []
_items = []
_state = {}
_regions = {}
_gpu = {}
_errors = set()


def state(context):
    return _state.setdefault((context.window.as_pointer(),context.screen.session_uid), {})


def show_asset(context,tab,action=None):
    """Newly imported cards must stay reachable even with Favorites open."""
    if not context.window or not context.screen:
        return
    data = state(context)
    data["tab"] = tab
    data.pop("finder",None)
    data.pop(("view",tab),None)
    index = 0
    if action:
        entries = palette.entries(context,data,tab)
        index = next((i for i,row in enumerate(entries) if row[2]==action),0)
    data["shelf_"+tab] = index
    deck.refresh(context)


def region(context):
    return _regions.setdefault((context.window.as_pointer(),context.region.as_pointer()), {})


def supported(context):
    return bool(context.window and context.region and context.region.type == "WINDOW" and
                deck.active(context) and deck.kind(context.area))


def draw():
    context = bpy.context
    if context.area and context.area.type in {"VIEW_3D","IMAGE_EDITOR"}:
        sheet_render.refresh(context)
    editor = path_tool.active(context)
    if not supported(context):
        if (editor and context.area and context.area.type in brush_panel.CANVAS and
                context.region and context.region.type=="WINDOW"):
            r = context.region
            page = drawkit.Page(r.width,r.height,context.preferences.system.ui_scale,editor.hover)
            path_tool.strip(context,page,editor)
            cache = _gpu.setdefault(context.window.as_pointer(),drawkit.Cache())
            page.paint(cache,r.as_pointer())
            return
        if (context.window and context.area and context.area.type in brush_panel.CANVAS
                and context.mode=="PAINT_TEXTURE" and stencil_view.enabled(tip_stack.active(context))):
            cache = _gpu.setdefault(context.window.as_pointer(), drawkit.Cache())
            stencil_view.draw(context,cache)
        return
    area = deck.kind(context.area)
    data = region(context)
    try:
        r = context.region
        page = drawkit.Page(r.width, r.height, context.preferences.system.ui_scale, data.get("hover"))
        item = state(context).get("carry")
        cache = _gpu.setdefault(context.window.as_pointer(), drawkit.Cache())
        if not editor and area in brush_panel.CANVAS and not material_picker.active(context) and brush_panel.eligible(context):
            forced = bool(stencil_move.active(context))
            host = state(context).get("stencil_host")
            if forced or not host or host==context.area.as_pointer() or not any(
                    a.as_pointer()==host and a.type in brush_panel.CANVAS for a in context.screen.areas):
                stencil_view.draw(context,cache,forced)
        if area=="IMAGE_EDITOR":
            region_tool.overlay(context)
            geometry_ui.overlay(context)
        shelf_drag.uv(context,item)
        interface.render(page, context, state(context), area)
        if area in brush_panel.CANVAS:
            from . import id_ui
            picker = id_ui.active(context)
            if picker:
                id_ui.overlay(page,picker)
            eyedropper = material_picker.active(context)
            if eyedropper:
                material_picker.overlay(page,context,eyedropper)
        page.paint(cache, r.as_pointer())
        if editor and area in {deck.DOCK,deck.SHELF}:
            editor.maps[r.as_pointer()] = (page.hits,page.s)
        if not editor and area in brush_panel.CANVAS:
            brush_panel.draw(page,context,cache)
            stencil_move.draw(page,context,cache)
            mirror_guide.draw(page,context,cache)
        if item:
            shelf_drag.badge(context,item,cache)
        elif not editor and not material_picker.active(context):
            hint(context,data,page,cache)
        data.update(hits=page.hits, scrolls=page.scrolls, scale=page.s, height=page.pixels,
                    subject=interface.subject(context))
    except Exception as exc:
        name = (area, type(exc).__name__, str(exc)[:180])
        if name not in _errors:
            _errors.add(name)
            print("Painter draw:", name, flush=True)
            traceback.print_exc()


@persistent
def reset(*_):
    from . import id_ui
    id_ui.reset()
    material_picker.reset()
    path_tool.reveal_all()
    stencil_view.reset()
    mirror_guide.reset()
    for fn in _hints.values():
        if bpy.app.timers.is_registered(fn):
            bpy.app.timers.unregister(fn)
    _hints.clear()
    _state.clear()
    _regions.clear()
    _gpu.clear()
    _errors.clear()


def register():
    if bpy.app.background:
        return
    sheet_render.register()
    mirror_guide.register()
    _handles.append((bpy.types.SpaceView3D,bpy.types.SpaceView3D.draw_handler_add(
        mirror_guide.model_overlay,(),"WINDOW","POST_VIEW")))
    _handles.append((bpy.types.SpaceView3D,bpy.types.SpaceView3D.draw_handler_add(
        region_tool.model_overlay,(),"WINDOW","POST_VIEW")))
    _handles.append((bpy.types.SpaceView3D,bpy.types.SpaceView3D.draw_handler_add(
        geometry_ui.model_overlay,(),"WINDOW","POST_VIEW")))
    _handles.append((bpy.types.SpaceView3D,bpy.types.SpaceView3D.draw_handler_add(
        shelf_drag.model,(),"WINDOW","POST_VIEW")))
    for space in (bpy.types.SpaceView3D,bpy.types.SpaceNodeEditor,bpy.types.SpaceImageEditor):
        _handles.append((space,space.draw_handler_add(draw,(),"WINDOW","POST_PIXEL")))
    bpy.app.handlers.save_pre.append(path_tool.reveal_all)
    bpy.app.handlers.load_pre.append(reset)
    bpy.app.handlers.exit_pre.append(reset)
    register_inputs()


def unregister():
    mirror_guide.unregister()
    stencil_view.release_all()
    sheet_render.unregister()
    if path_tool.reveal_all in bpy.app.handlers.save_pre:
        bpy.app.handlers.save_pre.remove(path_tool.reveal_all)
    if reset in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.remove(reset)
    if reset in bpy.app.handlers.exit_pre:
        bpy.app.handlers.exit_pre.remove(reset)
    for space,handle in _handles:
        space.draw_handler_remove(handle,"WINDOW")
    _handles.clear()
    for km,item in _items:
        try:
            km.keymap_items.remove(item)
        except (ReferenceError,RuntimeError):
            pass
    _items.clear()
    reset()


def main(context):
    return workspace.viewport(context) or next((a for a in context.screen.areas if a.type == "IMAGE_EDITOR"), None)


def local(context, event, data):
    s = data.get("scale", context.preferences.system.ui_scale)
    return event.mouse_region_x/s, (context.region.height-event.mouse_region_y)/s


def blocked(context,r,x,y):
    """Keep modal placement out of the overlay control strips."""
    if not deck.active(context):
        return False
    data = _regions.get((context.window.as_pointer(),r.as_pointer()),{})
    s = data.get("scale",context.preferences.system.ui_scale)
    return drawkit.pick(data.get("hits",()),x/s,(r.height-y)/s) is not None


def over(context,event):
    if not supported(context):
        return False
    if deck.kind(context.area) in {deck.DOCK,deck.SHELF}:
        return True
    data = region(context)
    return drawkit.pick(data.get("hits",()),*local(context,event,data)) is not None


def owner_for(context, prop, index=-1):
    if prop.startswith("fx_"):
        mat = studio.material(context)
        return mask_stack.active(graph.selected(mat),index) if mat else None
    if prop in {"region_opacity","region_value"}:
        return context.window_manager.spp_region
    if prop in {"size","strength","spacing"}:
        if prop == "spacing":
            brush = context.tool_settings.image_paint.brush
            if not brush:
                raise ValueError("Choose a paint brush")
            return gestures.owned(context,brush)
        return interface.brush_prop(context,prop)
    mat = studio.material(context)
    return graph.selected(mat) if mat else None


class SPP_OT_scrub(bpy.types.Operator):
    bl_idname = "spp.scrub"
    bl_label = "Adjust Painter Value"
    bl_options = {"INTERNAL","UNDO","BLOCKING"}
    prop: StringProperty(options={"SKIP_SAVE"})
    width: IntProperty(min=1,default=120,options={"SKIP_SAVE"})
    index: IntProperty(default=-1,min=-1,options={"SKIP_SAVE"})

    @classmethod
    def poll(cls, context):
        return deck.active(context) and studio.material(context) is not None

    def invoke(self, context, event):
        if self.prop not in {"fx_id_hardness","fx_id_tolerance","fx_id_value",
                             "fx_opacity","fx_value","opacity","rough","metal","size","strength","spacing","finish_density","region_opacity","region_value"} | {
                "opacity_"+k for k in interface.CHANNELS}:
            return {"CANCELLED"}
        self.subject = interface.subject(context)
        self.origin = event.mouse_x
        self.low, self.high = {"size":(1,300),"spacing":(1,100),
                               "finish_density":(.01,6.)}.get(self.prop,(0.,1.))
        self.precise = event.shift
        owner = owner_for(context,self.prop,self.index)
        self.key = self.prop.removeprefix("region_").removeprefix("fx_")
        if not owner or not hasattr(owner,self.key):
            return {"CANCELLED"}
        self.initial = self.base = getattr(owner,self.key)
        self.high = max(self.high,self.initial)
        context.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def modal(self,context,event):
        if interface.subject(context) != self.subject:
            return {"CANCELLED"}
        if event.type=="LEFTMOUSE" and event.value=="RELEASE":
            return {"FINISHED"}
        owner = owner_for(context,self.prop,self.index)
        if not owner:
            return {"CANCELLED"}
        if event.type in {"ESC","RIGHTMOUSE","WINDOW_DEACTIVATE"}:
            setattr(owner,self.key,self.initial)
            deck.refresh(context)
            return {"CANCELLED"}
        if event.type=="MOUSEMOVE":
            if event.shift != self.precise:
                self.precise,self.base,self.origin = event.shift, getattr(owner,self.key),event.mouse_x
            factor = (event.mouse_x-self.origin)/self.width * (.1 if event.shift else 1.)
            value = min(self.high,max(self.low,self.base+factor*(self.high-self.low)))
            if isinstance(self.initial,int):
                value = round(value)
            if getattr(owner,self.key) != value:
                setattr(owner,self.key,value)
                deck.refresh(context)
        return {"RUNNING_MODAL"}


class SPP_OT_isolate(bpy.types.Operator):
    bl_idname = "spp.isolate"
    bl_label = "Isolate Model"
    bl_options = {"INTERNAL"}

    @classmethod
    def poll(cls,context):
        return bool(deck.active(context) and context.active_object and workspace.viewport(context))

    def execute(self,context):
        area = workspace.viewport(context)
        deck.isolate(context,area,not area.spaces.active.local_view)
        return {"FINISHED"}


class SPP_OT_switch(bpy.types.Operator):
    bl_idname = "spp.switch"
    bl_label = "Painter Setting"
    bl_options = {"INTERNAL","UNDO"}
    prop: StringProperty(options={"SKIP_SAVE"})
    index: IntProperty(default=-1,options={"SKIP_SAVE"})

    @classmethod
    def poll(cls,context):
        return deck.active(context)

    def execute(self,context):
        obj = context.active_object
        mat = studio.material(context)
        if self.prop == "spp_show_sets" and obj:
            obj.spp_show_sets = not obj.spp_show_sets
        elif not mat:
            return {"CANCELLED"}
        elif self.prop == "spp_preview":
            mat.spp_preview = not mat.spp_preview
            workspace.sync(context)
        elif self.prop in {"invert","use_mask","use_rough","use_metal","folded"}:
            index = self.index if self.index >= 0 else mat.spp_index
            if index >= len(mat.spp_layers):
                return {"CANCELLED"}
            layer = mat.spp_layers[index]
            setattr(layer,self.prop,not getattr(layer,self.prop))
        else:
            return {"CANCELLED"}
        deck.refresh(context)
        return {"FINISHED"}


def command(context, action, event, hit):
    cmd, *args = action
    data = state(context)
    wm = context.window_manager
    mat = studio.material(context)
    if cmd=="ORIGINAL":
        return source_view.command(context,args,event)
    if cmd=="MIRROR_CFG":
        return mirror_guide.command(context,args[0])
    if (action in {("TOOL","MIRROR"),("PHYSICS","MIRROR")} and
            (event.type=="RIGHTMOUSE" or event.shift)):
        return mirror_guide.toggle(context)
    if cmd=="LINK":
        if args[0]=="LINK":
            return bpy.ops.spp.color_link("INVOKE_DEFAULT",True,action="LINK")
        mode = "FREEZE" if event.type=="RIGHTMOUSE" else args[0]
        return bpy.ops.spp.color_link("EXEC_DEFAULT",True,action=mode)
    if cmd=="SWATCH":
        from . import color_links
        return color_links.command(context,args,event,data)
    if cmd=="GEOM":
        return geometry_ui.command(context,args,event)
    if data.get("geometry"):
        geometry_ui.stop(context)
    if cmd=="ID" or (event.type=="LEFTMOUSE" and event.ctrl and
                     action in {("MENU","mask"),("ADD","BLACK")}):
        from . import id_ui
        return id_ui.command(args if cmd=="ID" else ("ADD",))
    if cmd=="FIND":
        return asset_search.command(context,data,args,event)
    if cmd=="SHELF_VIEW":
        key = "RECENT" if event.type=="RIGHTMOUSE" else args[0]
        return favorites.switch(data,data.get("tab","SURFACE"),key)
    if cmd=="FAVORITE":
        return bpy.ops.spp.favorite("EXEC_DEFAULT",True,item=json.dumps(args))
    on_shelf = deck.kind(context.area)==deck.SHELF and favorites.card(action)
    if on_shelf and event.type=="RIGHTMOUSE" and not event.shift:
        return favorites.popup(context,mat,action)
    if cmd=="PHYSICS":
        result = particle_ui.command(context,args,event,hit)
        if on_shelf:
            favorites.remember(data,action)
        return result
    if cmd=="SLIDE" and args[0] in {"size","strength","spacing"} and brush_panel.eligible(context):
        return brush_panel.action(context,"BR_VALUE",args,event,hit)
    if cmd=="BR_INK":
        from . import ink_panel
        return ink_panel.command(context,args,event,hit)
    if cmd.startswith("BR_"):
        return brush_panel.action(context,cmd,args,event,hit)
    if event.type=="RIGHTMOUSE" and cmd=="PATH":
        return bpy.ops.spp.path_options("INVOKE_DEFAULT")
    if event.type == "RIGHTMOUSE":
        if cmd in {"HANDLE","POSITION","POSITION_CENTER"}:
            return pattern_transform.stop(context)
        if cmd=="TUNE":
            which = "BASE" if mat and mat.spp_target=="MASK" else "ITEM"
            return bpy.ops.spp.make_mask("INVOKE_DEFAULT",True,target=which,select_result=True)
        if cmd=="ASSET" and args[0] in {"LOCAL","STENCIL_FILE","IMAGE_FILE"} and mat:
            from . import letters
            source = (bpy.data.brushes.get((args[1],None)) if args[0]=="LOCAL" else palette.user_image(mat,args[1]))
            from . import vector_assets
            if vector_assets.vector(source):
                kind = {"LOCAL":"BRUSH","STENCIL_FILE":"STENCIL","IMAGE_FILE":"IMAGE"}[args[0]]
                return bpy.ops.spp.vector_art("INVOKE_DEFAULT",True,use=kind,source=vector_assets.source(source).name)
            if letters.values(source):
                kind = {"LOCAL":"BRUSH","STENCIL_FILE":"STENCIL","IMAGE_FILE":"IMAGE"}[args[0]]
                return bpy.ops.spp.lettering("INVOKE_DEFAULT",True,use=kind,source=source.name)
        if cmd=="ASSET" and args[0]=="MASK":
            return bpy.ops.spp.smart_options("INVOKE_DEFAULT",key=args[1])
        if cmd=="TAB" and args[0]=="BRUSH":
            return bpy.ops.spp.brush_filter("INVOKE_DEFAULT")
        if cmd=="TAB" and args[0]=="MASK":
            return bpy.ops.wm.call_menu(name="SPP_MT_smart")
        if cmd=="EFFECT":
            if mat and (mat.spp_target!="EFFECT" or graph.selected(mat).mask_index!=args[0]):
                bpy.ops.spp.effect("EXEC_DEFAULT",True,action="SELECT",index=args[0],paint=False)
            return bpy.ops.spp.options("INVOKE_DEFAULT",section="FX_VALUES")
        if cmd=="RAMP" or (cmd=="SLIDE" and args[0].startswith("fx_")):
            if cmd=="SLIDE" and len(args)>1 and mat:
                layer = graph.selected(mat)
                if mat.spp_target!="EFFECT" or layer.mask_index!=args[1]:
                    bpy.ops.spp.effect("EXEC_DEFAULT",True,action="SELECT",index=args[1],paint=False)
            return bpy.ops.spp.options("INVOKE_DEFAULT",section="FX_VALUES")
        if cmd in {"FX","PATTERN"}:
            return bpy.ops.spp.options("INVOKE_DEFAULT",section="FX_ADD")
        if cmd in {"REGION","FILL_KIND","FILL_SHAPE"} or (cmd=="SLIDE" and args[0].startswith("region_")):
            return bpy.ops.spp.options("INVOKE_DEFAULT",section="POLYGON")
        if cmd == "TOOL" and args[0] == "POLYGON":
            return bpy.ops.spp.options("INVOKE_DEFAULT",section="POLYGON")
        if cmd in {"ROW","TARGET","EYE"}:
            part = args[1] if len(args)>1 else "CONTENT"
            if mat and args[0] != mat.spp_index:
                bpy.ops.spp.target("EXEC_DEFAULT",True,index=args[0],part=part,paint=False)
            which = "mask" if part == "MASK" else "layer"
            return bpy.ops.wm.call_menu(name="SPP_MT_"+which)
        if cmd=="ADD" and args[0]=="BLACK":
            return bpy.ops.wm.call_menu(name="SPP_MT_mask")
        if cmd=="SLIDE":
            return bpy.ops.spp.options("INVOKE_DEFAULT",section="BRUSH" if args[0] in {
                "size","strength","spacing"} else "LAYER")
        if cmd=="FINISH":
            from . import surface
            return surface.apply_finish(args[0],"PAINT")
        if cmd=="TOOL":
            return bpy.ops.spp.options("INVOKE_DEFAULT",section="BRUSH")
        return
    if cmd == "REGION":
        region_ui.command(context,args)
    elif cmd in {"FILL_KIND","FILL_SHAPE"}:
        region_ui.command(context,(cmd[5:],args[0]))
    elif cmd == "TAB":
        data.pop("finder",None)
        data["tab"] = args[0]
    elif cmd=="LETTERING":
        bpy.ops.spp.lettering("INVOKE_DEFAULT",True,use=args[0])
    elif cmd=="PRESET_IMPORT":
        bpy.ops.import_scene.painter_brushes("INVOKE_DEFAULT",True)
    elif cmd=="BRUSH_FILTER":
        bpy.ops.spp.brush_filter("INVOKE_DEFAULT")
    elif cmd=="BRUSH_CLEAR":
        wm.spp_brush_search = ""
        wm.spp_brush_category = "ALL"
    elif cmd=="MASK_FILTER":
        bpy.ops.spp.mask_filter("INVOKE_DEFAULT")
    elif cmd=="MASK_CLEAR":
        from . import smart_ui
        smart_ui.clear(context)
    elif cmd=="SMART_SAVE":
        bpy.ops.spp.smart_save("INVOKE_DEFAULT",True)
    elif cmd=="SMART_IMPORT":
        bpy.ops.spp.smart_import("INVOKE_DEFAULT",True)
    elif cmd == "PAGE":
        key, step, limit = args
        data[key] = min(limit,max(0,data.get(key,0)+step))
    elif cmd=="SMART_SHELF":
        wm.spp_finish_search = ""
        wm.spp_finish_category = "ALL" if wm.spp_finish_category=="SMART" else "SMART"
        if wm.spp_finish_mode=="REPLACE":
            wm.spp_finish_mode = "FILL"
        data.pop(("view","SURFACE"),None)
        data["shelf_SURFACE"] = 0
    elif cmd == "MODE":
        wm.spp_finish_mode = args[0]
    elif cmd == "POP":
        if args[0]=="BRUSH" and particle_tool.active(context):
            bpy.ops.spp.physics_settings("INVOKE_DEFAULT")
            return
        if args[0]=="BRUSH" and brush_panel.toggle(context):
            return
        bpy.ops.spp.options("INVOKE_DEFAULT",section=args[0])
    elif cmd == "MENU":
        bpy.ops.wm.call_menu(name="SPP_MT_"+args[0])
    elif cmd == "SHEET" and context.area.type=="IMAGE_EDITOR":
        context.workspace["_spp_combined_uv"] = args[0]=="STACK"
        context.area.tag_redraw()
    elif cmd == "UV" and context.area.type=="IMAGE_EDITOR":
        from . import sheet
        sp = context.space_data
        style = sheet.next_wire(context)
        if style != "OFF" and sheet.enabled(context):
            context.workspace["_spp_uv_style"] = style
        sp.overlay.show_overlays = True
        sp.uv_editor.show_uv = style != "OFF"
        context.area.tag_redraw()
    elif cmd == "FRAME":
        workspace.focus(context,True)
    elif cmd == "VIEW":
        if args[0]=="MODEL":
            pattern_transform.stop(context)
        bpy.ops.spp.workspace(view=args[0])
    elif cmd == "SAVE":
        if event.ctrl:
            if bpy.ops.export_scene.painter_spp.poll():
                bpy.ops.export_scene.painter_spp("INVOKE_DEFAULT",True)
            elif bpy.ops.export_scene.painter_model.poll():
                bpy.ops.export_scene.painter_model("INVOKE_DEFAULT",True)
            else:
                raise ValueError("Select a UV mesh to create a Painter project")
        else:
            bpy.ops.wm.save_as_mainfile("INVOKE_DEFAULT")
    elif cmd == "SETS":
        bpy.ops.spp.switch("EXEC_DEFAULT",True,prop="spp_show_sets")
    elif cmd == "RAMP":
        scale = region(context)["scale"]
        bpy.ops.spp.ramp("INVOKE_DEFAULT",line=args[0],left=(hit.box[0]+5)*scale,width=(hit.box[2]-10)*scale)
    elif cmd == "SLIDE":
        bpy.ops.spp.scrub("INVOKE_DEFAULT",prop=args[0],width=round(hit.box[2]*region(context)["scale"]),
                          index=args[1] if len(args)>1 else -1)
    elif cmd == "EFFECT" and event.value=="DOUBLE_CLICK":
        bpy.ops.spp.options("INVOKE_DEFAULT",section="FX_NAME")
    elif cmd=="POSITION":
        pattern_transform.toggle(context,mat)
    elif cmd=="POSITION_CENTER":
        bpy.ops.spp.center_pattern("EXEC_DEFAULT",True)
    elif cmd=="HANDLE":
        bpy.ops.spp.transform_pattern("INVOKE_DEFAULT",True,handle=args[0])
    elif cmd=="MASK_WRAP":
        bpy.ops.spp.pattern_wrap("EXEC_DEFAULT",True)
    elif cmd=="TUNE_PAGE":
        if args[0]!="UV":
            pattern_transform.stop(context)
        d = pattern_edit.config(pattern_edit.owner(mat))
        if d:
            data[("pattern_page",mat.session_uid,mat.spp_index,d["kind"])] = args[0]
    elif cmd=="TUNE":
        bpy.ops.spp.pattern_drag("INVOKE_DEFAULT",True,key=args[0],width=hit.box[2]*region(context)["scale"])
    elif cmd == "PATTERN":
        if args[0] in {"BASE","ITEM"}:
            bpy.ops.spp.make_mask("INVOKE_DEFAULT",True,target=args[0],select_result=True)
        else:
            bpy.ops.spp.make_mask("INVOKE_DEFAULT",True,kind=args[0],select_result=True)
    elif cmd == "FOLD":
        bpy.ops.spp.switch("EXEC_DEFAULT",True,prop="folded",index=args[0])
    elif cmd == "TOGGLE":
        bpy.ops.spp.switch("EXEC_DEFAULT",True,prop=args[0])
    else:
        area = context.area if context.area.type in {"VIEW_3D","IMAGE_EDITOR"} else main(context)
        if not area:
            raise ValueError("Open a model or image view first")
        with workspace.override(context,area):
            act(context, cmd, args, event, mat, data)
        if on_shelf and mat:
            favorites.remember(data,action)


def act(context, cmd, args, event, mat, data):
    if cmd == "OPEN":
        bpy.ops.import_scene.painter_spp("INVOKE_DEFAULT",True,open_workspace=True)
    elif cmd == "REPAIR":
        bpy.ops.spp.generate_uv("INVOKE_DEFAULT",True,slot=args[0])
    elif cmd == "NEW":
        if not bpy.ops.spp.new_material.poll():
            raise ValueError("Select an editable mesh with a UV map first")
        if bpy.ops.spp.new_material("EXEC_DEFAULT",True)=={"FINISHED"}:
            deck.start(context)
    elif cmd == "SET":
        bpy.ops.spp.texture_set("INVOKE_DEFAULT",True,action=args[0],slot=args[1])
    elif not mat:
        raise ValueError("Open a project or choose Paint selected mesh first")
    elif cmd=="PATH":
        bpy.ops.spp.path("INVOKE_DEFAULT",True,edit=bool(args and args[0]=="EDIT"))
    elif cmd == "TOOL":
        bpy.ops.spp.tool(action=args[0])
    elif cmd == "PICK":
        if bpy.ops.spp.pick_color.poll():
            bpy.ops.spp.pick_color("INVOKE_DEFAULT",True,all_channels=bool(event.shift))
    elif cmd == "QUICK":
        tools.ensure_canvas(context,mat)
        bpy.ops.spp.quick_mask("EXEC_DEFAULT",True,action="EDIT")
    elif cmd == "ADD":
        kind = "WHITE" if args[0]=="BLACK" and event.shift else args[0]
        bpy.ops.spp.add("EXEC_DEFAULT",True,kind=kind)
    elif cmd == "FINISH":
        mode = "MASKED" if event.ctrl else context.window_manager.spp_finish_mode
        from . import surface
        surface.apply_finish(args[0],mode)
    elif cmd == "REPOSITION":
        if graph.selected(mat).source=="UV_DECAL":
            bpy.ops.spp.uv_stamp("INVOKE_DEFAULT",True,edit=True)
        else:
            bpy.ops.spp.project("INVOKE_DEFAULT",True,edit=True)
    elif cmd=="VECTOR_EDIT":
        bpy.ops.spp.vector_art("INVOKE_DEFAULT",True,edit=True)
    elif cmd == "LOAD":
        bpy.ops.spp.load_image("INVOKE_DEFAULT",True,use="STENCIL" if args and args[0]=="STENCIL" else "IMAGE")
    elif cmd=="ASSET" and args[0]=="MASK":
        bpy.ops.spp.drop("EXEC_DEFAULT",True,tab="MASK",key=args[1],masked=event.ctrl)
    elif cmd == "ASSET":
        palette.apply(context,mat,*args)
    elif cmd == "FX_OPEN":
        close = mat.spp_index==args[0] and mat.spp_target in {"MASK","EFFECT"}
        bpy.ops.spp.target("EXEC_DEFAULT",True,index=args[0],part="CONTENT" if close else "MASK",paint=False)
    elif cmd == "EFFECT":
        bpy.ops.spp.effect("EXEC_DEFAULT",True,action="SELECT",index=args[0])
    elif cmd == "FX":
        bpy.ops.spp.effect("EXEC_DEFAULT",True,action=args[0],index=args[1] if len(args)>1 else -1)
    elif cmd == "STACK":
        bpy.ops.spp.stack("INVOKE_DEFAULT",True,action=args[0])
    elif cmd == "EYE":
        bpy.ops.spp.stack("INVOKE_DEFAULT",True,action="VISIBILITY",index=args[0])
    elif cmd == "ROW" and event.value == "DOUBLE_CLICK":
        bpy.ops.spp.options("INVOKE_DEFAULT",section="NAME")
    elif cmd in {"TARGET","ROW"}:
        bpy.ops.spp.target("INVOKE_DEFAULT",True,index=args[0],part=args[1] if cmd=="TARGET" else "CONTENT")
    elif cmd == "INK":
        tools.brush_mode(context,mat,"PAINT")
        if targets.current(mat)[2] or context.scene.spp_paint.quick:
            paint_history.stroke_color(context.scene,args[0]=="WHITE")
    elif cmd == "END":
        bpy.ops.spp.edit("EXEC_DEFAULT",True,action="EXIT")
    elif cmd == "EDIT":
        bpy.ops.spp.edit("EXEC_DEFAULT",True,action=args[0])


_hints = {}


def tip(context,data,hit):
    wid, rid = context.window.as_pointer(),context.region.as_pointer()
    if wid in _hints:
        old = _hints.pop(wid)
        if bpy.app.timers.is_registered(old):
            bpy.app.timers.unregister(old)
    data["tip"] = False
    if not hit or not hit.tip:
        return

    def reveal():
        _hints.pop(wid,None)
        if data.get("hover") != hit:
            return
        ctx = bpy.context
        win = next((w for w in ctx.window_manager.windows if w.as_pointer()==wid),None)
        if win:
            for area in win.screen.areas:
                if any(r.as_pointer()==rid for r in area.regions):
                    data["tip"] = True
                    area.tag_redraw()
                    return

    _hints[wid] = reveal
    bpy.app.timers.register(reveal,first_interval=.53)


def hint(ctx, data, page, cache):
    hit = data.get("hover")
    if not data.get("tip") or not hit or hit not in page.hits or not hit.tip:
        return
    x,y,w,h = hit.box
    scale = page.s
    tw = min(page.w-14,16+drawkit.measure(hit.tip[:256],max(8,round(12*scale)))/scale)
    tx = min(page.w-tw-6,max(6,x+(w-tw)*.5))
    ty = y+h+6 if y+h+37 < page.h else max(4,y-34)
    if x < 28 and w < 40 and page.w-tw > x+w+10:
        tx,ty = x+w+8,y+(h-26)*.5
    r = ctx.region
    popup = drawkit.Page(r.width,r.height,scale)
    popup.rect(tx-1,ty-1,tw+2,28,drawkit.LINE,5)
    popup.rect(tx,ty,tw,26,drawkit.FIELD,4)
    popup.text(tx+8,ty+13,hit.tip,drawkit.INK,12,tw-16)
    popup.paint(cache,-r.as_pointer())


def hover(context,data,hit):
    wid = context.window.as_pointer()
    for (other,_),state in tuple(_regions.items()):
        if other != wid or state is data or not state.get("hover"):
            continue
        state["hover"] = None
        state["tip"] = False
        deck.refresh(context)
    if data.get("hover") != hit:
        data["hover"] = hit
        tip(context,data,hit)
        context.area.tag_redraw()


class SPP_OT_pointer(bpy.types.Operator):
    bl_idname = "spp.pointer"
    bl_label = "Painter Controls"
    bl_options = {"INTERNAL"}

    @classmethod
    def poll(cls,context):
        return supported(context)

    def invoke(self,context,event):
        data = region(context)
        x,y = local(context,event,data)
        hit = drawkit.pick(data.get("hits",()),x,y)
        owned = deck.kind(context.area) in {deck.DOCK,deck.SHELF}
        if event.type == "MOUSEMOVE":
            hover(context,data,hit)
            if not owned and tip_stack.active(context):
                s = state(context)
                if s.get("stencil_host")!=context.area.as_pointer():
                    s["stencil_host"] = context.area.as_pointer()
                    deck.refresh(context)
            particle_tool.hover(context,event,owned or hit is not None)
            region_tool.hover(context,event,owned or hit is not None)
            geometry_ui.hover(context,event,hit,owned)
            return {"PASS_THROUGH"}
        if state(context).get("mirror_options") and event.type in {"LEFTMOUSE","RIGHTMOUSE"}:
            action = hit.action if hit else None
            if not (action and (action[0]=="MIRROR_CFG" or action in {
                    ("TOOL","MIRROR"),("PHYSICS","MIRROR")})):
                mirror_guide.close(context)
        if not hit:
            if not owned and geometry_ui.click(context,event):
                return {"FINISHED"}
            if pattern_transform.canvas_active(context) and not (event.alt or event.oskey):
                if event.type=="LEFTMOUSE":
                    bpy.ops.spp.transform_pattern("INVOKE_DEFAULT",True,handle="MOVE")
                    return {"FINISHED"}
                if event.type=="RIGHTMOUSE":
                    pattern_transform.stop(context)
                    return {"FINISHED"}
            if not owned and particle_tool.active(context) and not (event.alt or event.ctrl or event.oskey):
                if event.type=="LEFTMOUSE":
                    bpy.ops.spp.particle_stroke("INVOKE_DEFAULT",True)
                    return {"FINISHED"}
                if event.type=="RIGHTMOUSE" and not event.shift:
                    bpy.ops.spp.physics_settings("INVOKE_DEFAULT")
                    return {"FINISHED"}
            if not owned and region_tool.active(context) and not (event.alt or event.ctrl or event.oskey):
                if event.type=="LEFTMOUSE":
                    bpy.ops.spp.region_drag("INVOKE_DEFAULT",True)
                    return {"FINISHED"}
                if event.type=="RIGHTMOUSE" and not event.shift:
                    bpy.ops.spp.options("INVOKE_DEFAULT",section="POLYGON")
                    return {"FINISHED"}
            return {"FINISHED"} if owned else {"PASS_THROUGH"}
        tip(context,data,None)
        data["hover"] = None
        if data.get("subject") != interface.subject(context):
            deck.refresh(context)
            return {"FINISHED"}
        try:
            if event.type.startswith("WHEEL"):
                for box,key,first,limit in data.get("scrolls",()):
                    if drawkit.Hit(box,(),"").contains(x,y):
                        delta = 1 if event.type=="WHEELDOWNMOUSE" else -1
                        state(context)[key] = min(limit,max(0,first+delta))
                        break
            elif hit.action and event.type in {"LEFTMOUSE","RIGHTMOUSE"}:
                if drag.begin(self,context,event,hit) or shelf_drag.begin(self,context,event,hit):
                    return {"RUNNING_MODAL"}
                if ((hit.action[0] in {"MENU","PRESET_IMPORT","BRUSH_FILTER","LETTERING","VECTOR_EDIT","MASK_FILTER","SMART_IMPORT","SMART_SAVE"} or
                     hit.action==("LINK","LINK") or hit.action[:2]==("SWATCH","EDIT")) and
                        event.type=="LEFTMOUSE" and event.value=="PRESS"):
                    # Menus and dialogs at either edge may land under the pointer.
                    # Avoid triggering the first row or the confirm button on release.
                    self.menu_action = hit.action
                    context.window_manager.modal_handler_add(self)
                    return {"RUNNING_MODAL"}
                if hit.action[0] == "SCROLL":
                    self.scroll = hit.action
                    self.update_scroll(context,y)
                    context.window_manager.modal_handler_add(self)
                    return {"RUNNING_MODAL"}
                if event.value != "DOUBLE_CLICK" or hit.action[0] in {"ROW","EFFECT"}:
                    command(context,hit.action,event,hit)
        except (RuntimeError,ValueError,ReferenceError,IndexError) as exc:
            self.report({"WARNING"},str(exc)[:180])
        deck.refresh(context)
        return {"FINISHED"}

    def update_scroll(self,context,y):
        _,key,top,h,length,limit = self.scroll
        first = round((y-top-length/2)*limit/max(1,h-length))
        state(context)[key] = min(limit,max(0,first))
        context.area.tag_redraw()

    def cancel(self,context):
        if getattr(self,"pressed",None):
            drag.finish(self,context)
        if getattr(self,"carry",None):
            self.carry.finish(context)

    def modal(self,context,event):
        if getattr(self,"pressed",None) or getattr(self,"carry",None):
            try:
                if getattr(self,"carry",None):
                    return self.carry.modal(context,event)
                return drag.modal(self,context,event)
            except (RuntimeError,ValueError,ReferenceError,IndexError,KeyError,TypeError) as exc:
                self.cancel(context)
                self.report({"WARNING"},str(exc)[:180])
                return {"CANCELLED"}
        if event.type in {"ESC","WINDOW_DEACTIVATE"} or not supported(context):
            return {"CANCELLED"}
        if getattr(self,"menu_action",None):
            if event.type=="LEFTMOUSE" and event.value=="RELEASE":
                data = region(context)
                hit = drawkit.pick(data.get("hits",()),*local(context,event,data))
                if hit and hit.action==self.menu_action:
                    command(context,hit.action,event,hit)
                return {"FINISHED"}
            if event.type=="RIGHTMOUSE":
                return {"CANCELLED"}
            return {"RUNNING_MODAL"}
        if event.type in {"LEFTMOUSE","RIGHTMOUSE"} and event.value=="RELEASE":
            return {"FINISHED"}
        if event.type=="MOUSEMOVE":
            self.update_scroll(context,local(context,event,region(context))[1])
        return {"RUNNING_MODAL"}


def register_inputs():
    cfg = bpy.context.window_manager.keyconfigs.addon
    if not cfg or _items:
        return
    # The Sample tool consumes buttons ahead of the generic image keymap
    # while a fill or decal is selected and the UV editor is in View mode.
    km = cfg.keymaps.new(name="Image Editor Tool: Sample",space_type="IMAGE_EDITOR",
                         region_type="WINDOW",tool=True)
    _items.append((km,km.keymap_items.new("spp.pointer","LEFTMOUSE","PRESS",any=True,head=True)))
    # Blender routes wheel input through View2D before the node editor.
    km = cfg.keymaps.new(name="View2D",space_type="EMPTY",region_type="WINDOW")
    for key in ("WHEELUPMOUSE","WHEELDOWNMOUSE"):
        _items.append((km,km.keymap_items.new("spp.pointer",key,"PRESS",any=True,head=True)))
    for name,st in (("Node Editor","NODE_EDITOR"),("Image","IMAGE_EDITOR"),("3D View","VIEW_3D"),
                    ("Image Paint","EMPTY"),("Object Mode","EMPTY")):
        km = cfg.keymaps.new(name=name,space_type=st,region_type="WINDOW")
        _items.append((km,km.keymap_items.new("spp.find_asset","F","PRESS",ctrl=True,head=True)))
        _items.append((km,km.keymap_items.new("spp.close_symmetry","ESC","PRESS",head=True)))
        _items.append((km,km.keymap_items.new("spp.end_geometry","ESC","PRESS",head=True)))
        _items.append((km,km.keymap_items.new("spp.particle_exit","ESC","PRESS",head=True)))
        _items.append((km,km.keymap_items.new("spp.end_transform","ESC","PRESS",head=True)))
        _items.append((km,km.keymap_items.new("spp.close_brush","ESC","PRESS",head=True)))
        for key,event,mods in (("ESC","PRESS",{}),("A","PRESS",{"shift":True}),("A","RELEASE",{"any":True})):
            _items.append((km,km.keymap_items.new("spp.region_key",key,event,head=True,**mods)))
        for key in ("LEFTMOUSE","MIDDLEMOUSE","RIGHTMOUSE","WHEELUPMOUSE","WHEELDOWNMOUSE","MOUSEMOVE"):
            event_type = "ANY" if key=="MOUSEMOVE" else "PRESS"
            item = km.keymap_items.new("spp.pointer",key,event_type,any=True,head=True)
            _items.append((km,item))
        if st=="NODE_EDITOR":
            item = km.keymap_items.new("spp.pointer","LEFTMOUSE","DOUBLE_CLICK",head=True)
            _items.append((km,item))


from . import source_view

CLASSES = (*asset_search.CLASSES,favorites.SPP_OT_favorite,source_view.SPP_OT_open_original,source_view.SPP_OT_saved_detail,*mirror_guide.CLASSES,stencil_move.SPP_OT_move_stencil,*brush_panel.CLASSES,*pattern_transform.CLASSES,*pattern_edit.CLASSES,*effect_ui.CLASSES,*region_tool.CLASSES,*popups.CLASSES,order.SPP_OT_reorder,order.SPP_OT_copy_mask_to,palette.SPP_OT_asset,drop.SPP_OT_drop,uv_stamps.SPP_OT_uv_stamp,SPP_OT_isolate,SPP_OT_switch,SPP_OT_scrub,material_picker.SPP_OT_sample,SPP_OT_pointer)
