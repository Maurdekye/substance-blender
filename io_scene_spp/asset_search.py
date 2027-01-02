"""Cross-shelf search, bookmarks in a Blender file and a keyboard focus limited to the studio."""
import json
from time import monotonic

import bpy
from bpy.props import StringProperty,IntProperty

from . import asset_query, deck, favorites, workspace
from .drawkit import ACCENT, ACTIVE, ALERT, DARK, FIELD, INK, LINE, MUTED, PANEL, RAISED, SUBTLE, measure


GROUPS = (("ALL","All"),("SURFACE","Materials"),("BRUSH","Brushes"),("MASK","Masks"),
          ("STENCIL","Stencils"),("IMAGE","Decals"))
ICONS = {"SURFACE":"fill","BRUSH":"brush","MASK":"mask","STENCIL":"stencil","IMAGE":"image","ALL":"grid"}
SAVED = "_spp_saved_searches"
MAX_SAVED = 40
KEY = "shelf_RESULTS"


def area(ctx):
    return next((a for a in ctx.screen.areas if deck.kind(a)==deck.SHELF),None)


def new(text="",group="ALL",starred=False):
    return dict(text=text[:asset_query.LIMIT],group=group,starred=starred,index=0)


def describe(entry,group):
    name,chip,action,_,tip = entry
    tag = chip[0] if chip else ""
    key = action[-1]
    detail = ""
    library = "starter"
    if group=="SURFACE":
        usage = "smartmaterial" if tag=="layers" else "material"
        if tag=="fill" or tag=="layers" and not key.startswith("smart:base:"):
            library = "project"
            detail = "imported"
        else:
            from . import finishes
            entry = finishes.FINISHES.get(key)
            detail = entry.category if entry else "smart material"
    elif group=="MASK":
        usage = "smartmask"
        detail = "mask"
        from . import mask_presets
        if key not in mask_presets.STOCK:
            library = "project"
    elif group=="BRUSH":
        usage = "brush"
        if action[1]=="LOCAL":
            library = "project"
            item = bpy.data.brushes.get((key,None))
            if item:
                detail = " ".join(str(item.get(k,"")) for k in (
                    "spp_preset_tip","spp_preset_kind","spp_preset_material"))
                detail += " imported" if item.get("spp_preset_id") else " saved"
                if "spp_particles" in item:
                    detail += " physics particles"
        elif action[0]=="PHYSICS":
            detail = "particles physics"
        else:
            from . import shapes
            detail = shapes.keywords(key)
    else:
        usage = "image" if group=="IMAGE" else "alpha"
        detail = "decal texture" if group=="IMAGE" else "stencil image"
        if action[1].endswith("_FILE"):
            library = "project"
    section = dict(GROUPS)[group]
    path = f"{library}/{section}/{name}"
    return name,usage,library,path,f"{tip} {detail} {section}"


def _signature(ctx):
    from . import interface,studio
    mat = studio.material(ctx)
    image = mat.spp_stamp if mat else None
    brush = ctx.tool_settings.image_paint.brush
    return (ctx.scene.session_uid,interface.subject(ctx),ctx.mode,
            ctx.window_manager.spp_finish_mode,brush.session_uid if brush else 0,
            image.session_uid if image else 0,len(bpy.data.brushes),len(bpy.data.materials),
            len(bpy.data.images),len(ctx.scene.spp_smart_masks),ctx.scene.get(favorites.STORE,""))


def catalog(ctx,find):
    """One snapshot per live search. Values are strings, bytes, numbers and card tuples."""
    from . import palette
    stamp = _signature(ctx)
    now = monotonic()
    old = find.get("_catalog")
    if old and old[0]==stamp and now-old[1]<.6:
        return old[2],old[3]
    pins = set()
    records = []
    for group,_ in GROUPS[1:]:
        entries = palette.items(ctx,group,broad=True)
        rows,starred = favorites.arrange(ctx.scene,{},group,entries)
        pins.update(starred)
        for row in rows:
            records.append((group,row,row[2] in starred,describe(row,group)))
    find["_catalog"] = (stamp,now,records,pins)
    find.pop("_results",None)
    return records,pins


def results(ctx,find):
    records,pins = catalog(ctx,find)
    key = find["text"],find["group"],find["starred"]
    cached = find.get("_results")
    if cached and cached[0]==key:
        return cached[1],pins
    ranked = []
    try:
        match = asset_query.compile_query(find["text"])
        find.pop("error",None)
    except ValueError as exc:
        find["error"] = str(exc)
        return [],pins
    for group,row,pinned,info in records:
        if find["group"] not in {"ALL",group} or find["starred"] and not pinned:
            continue
        score = match(*info) if find["text"] else 1
        if score:
            ranked.append(((pinned,score),row))
    ranked.sort(key=lambda pair:pair[0],reverse=True)
    rows = [r for _,r in ranked]
    find["_results"] = (key,rows)
    return rows,pins


def saved(scene):
    data = scene.get(SAVED,"")
    if not isinstance(data,str) or len(data)>180000:
        return []
    try:
        rows = json.loads(data)
    except (ValueError,RecursionError):
        return []
    if not isinstance(rows,list):
        return []
    result = []
    for row in rows[:MAX_SAVED]:
        if not (isinstance(row,list) and len(row)==4 and all(isinstance(x,str) for x in row[:3])
                and row[1] in dict(GROUPS) and len(row[2])<=asset_query.LIMIT
                and type(row[3]) is bool and 0<len(row[0])<=56):
            continue
        result.append(row)
    return result


def record(scene,find,name=""):
    asset_query.compile_query(find["text"])
    label = str(name).strip() or find["text"].strip() or dict(GROUPS)[find["group"]]
    parts = [find["group"],find["text"],find["starred"]]
    rows = [r for r in saved(scene) if r[1:]!=parts]
    if len(rows)>=MAX_SAVED:
        raise ValueError("Remove a saved search before adding another")
    scene[SAVED] = json.dumps([[label[:56],*parts],*rows],ensure_ascii=False)
    return label[:56]


def reset(state):
    state[KEY] = 0
    state[KEY+"_selected"] = None
    find = state.get("finder")
    if find:
        find["index"] = 0


def cycle(find,step):
    keys = list(dict(GROUPS))
    find["group"] = keys[(keys.index(find["group"])+step)%len(keys)]


def header(p,find,count):
    w = p.w
    editing = find.get("focus",False)
    # Preserve a usable field, close button and saved list at 228 pixels.
    right = w-7
    for key,icon,tip,threshold in (
            ("CLOSE","close","Close asset search",0),("LIST","folder","Saved searches",0),
            ("SAVE","bookmark","Save this search    •    Ctrl Enter",285),
            ("STAR","favorite","Limit to favorites",345)):
        if w>=threshold:
            right -= 31
            p.button((right,6,29,29),("FIND",key),tip,icon,size=16,
                     active=key=="STAR" and find["starred"])
    large = w>=620
    width = min(405,right-8-(min(512,max(250,w*.44)) if large else 40))
    left = 8
    over = p.hit((left,6,width,29),("FIND","EDIT"),"Search all shelf cards    •    Ctrl F")
    p.rect(left,6,width,29,ACCENT if editing else LINE if over else RAISED,5)
    p.rect(left+1,7,width-2,27,FIELD,4)
    p.icon("search",left+16,20,ACCENT if editing else MUTED,15)
    room = width-65 if width>=145 else width-35
    text = find["text"]
    start = left+30
    caret = min(len(text),find.get("cursor",len(text)))
    size = round(13*p.s)
    visible = text
    if editing:
        before = text[:caret]
        while before and measure(before,size)>max(0,room-9)*p.s:
            before = before[1:]
        visible = before+text[caret:]
        advance = measure(before,size)/p.s
        if find.get("select") and text:
            p.rect(start-1,10,min(room+2,advance+3),20,ACTIVE,2)
        p.rect(start+advance,12,1.5,17,ACCENT)
    p.text(start,20,visible or "Search assets",INK if text else SUBTLE,13,room)
    if width>=145:
        p.text(left+width-8,20,str(count),MUTED,11,31,"RIGHT")
    cursor = left+width+7
    if large:
        step = min(95,(right-cursor-5)/len(GROUPS))
        for group,title in GROUPS:
            active = find["group"]==group
            label = title if step>=63 else ""
            p.button((cursor,6,step-2,29),("FIND","GROUP",group),title+"    •    Tab",
                     "" if label else ICONS[group],label,active=active,size=15,text_size=12)
            cursor += step
    else:
        group = find["group"]
        p.button((cursor,6,29,29),("FIND","NEXT"),"Cycle asset type    •    Tab",
                 ICONS[group],active=group!="ALL",size=16)


def empty(p,find):
    message = find.get("error") or "No matching assets"
    p.text(16,41+(p.h-41)/2,message,ALERT if "error" in find else MUTED,12,p.w-132)
    p.button((p.w-111,41+(p.h-41)/2-13,96,26),("FIND","CLEAR"),
             "Clear text, type and favorite filters","close","Clear",bg=RAISED)


def command(ctx,state,args,event):
    what = args[0]
    if what=="LIST" or event.type=="RIGHTMOUSE" and what=="EDIT":
        return bpy.ops.spp.saved_searches("INVOKE_DEFAULT")
    if what=="EDIT":
        return bpy.ops.spp.find_asset("INVOKE_DEFAULT")
    if what=="CLOSE":
        state.pop("finder",None)
        return
    if what=="SAVE":
        return bpy.ops.spp.save_search("INVOKE_DEFAULT",True)
    find = state.get("finder")
    if not find:
        return
    if what=="CLEAR":
        state["finder"] = new()
    elif what=="GROUP":
        find["group"] = args[1]
    elif what=="NEXT":
        cycle(find,-1 if event.shift else 1)
    elif what=="STAR":
        find["starred"] = not find["starred"]
    reset(state)
    deck.refresh(ctx)


class SPP_OT_save_search(bpy.types.Operator):
    bl_idname = "spp.save_search"
    bl_label = "Save Asset Search"
    bl_options = {"INTERNAL","UNDO"}
    name: StringProperty(name="Name",maxlen=56,options={"SKIP_SAVE"})

    def invoke(self,ctx,event):
        from . import interaction
        find = interaction.state(ctx).get("finder")
        if not find:
            return {"CANCELLED"}
        self.name = (find["text"] or dict(GROUPS)[find["group"]])[:56]
        return ctx.window_manager.invoke_props_dialog(self,width=315,confirm_text="Save search")

    def draw(self,ctx):
        self.layout.prop(self,"name")
        self.layout.label(text="Keep this search in the .blend",icon="FILE_BLEND")

    def execute(self,ctx):
        from . import interaction
        find = interaction.state(ctx).get("finder")
        if not find:
            return {"CANCELLED"}
        try:
            name = record(ctx.scene,find,self.name)
        except (RuntimeError,ValueError,TypeError) as exc:
            self.report({"WARNING"},str(exc)[:128])
            return {"CANCELLED"}
        self.report({"INFO"},"Saved search • "+name)
        deck.refresh(ctx)
        return {"FINISHED"}


class SPP_OT_remove_search(bpy.types.Operator):
    bl_idname = "spp.remove_search"
    bl_label = "Remove Saved Search"
    bl_options = {"INTERNAL","UNDO"}
    index: IntProperty(min=0,options={"SKIP_SAVE"})

    def execute(self,ctx):
        rows = saved(ctx.scene)
        if self.index>=len(rows):
            return {"CANCELLED"}
        del rows[self.index]
        ctx.scene[SAVED] = json.dumps(rows,ensure_ascii=False)
        deck.refresh(ctx)
        return {"FINISHED"}


class SPP_OT_recall_search(bpy.types.Operator):
    bl_idname = "spp.recall_search"
    bl_label = "Show Saved Search"
    bl_options = {"INTERNAL"}
    index: IntProperty(min=-1,default=-1,options={"SKIP_SAVE"})

    def execute(self,ctx):
        from . import interaction
        state = interaction.state(ctx)
        rows = saved(ctx.scene)
        if self.index>=len(rows):
            return {"CANCELLED"}
        if self.index<0:
            state["finder"] = new(starred=True)
        else:
            _,group,text,starred = rows[self.index]
            state["finder"] = new(text,group,starred)
        reset(state)
        deck.refresh(ctx)
        return {"FINISHED"}


class SPP_OT_saved_searches(bpy.types.Operator):
    bl_idname = "spp.saved_searches"
    bl_label = "Saved Searches"
    bl_options = {"INTERNAL"}

    def invoke(self,ctx,event):
        return ctx.window_manager.invoke_popup(self,width=349)

    def draw(self,ctx):
        from . import interaction
        layout = self.layout
        layout.label(text="Saved searches",icon="BOOKMARKS")
        layout.operator("spp.recall_search",text="All favorites",icon="SOLO_ON").index = -1
        if interaction.state(ctx).get("finder"):
            layout.operator("spp.save_search",text="Save current search",icon="ADD")
        rows = saved(ctx.scene)
        if rows:
            layout.separator()
        for i,(label,group,_,starred) in enumerate(rows):
            row = layout.row(align=True)
            row.operator("spp.recall_search",text=label,
                         icon="SOLO_ON" if starred else "VIEWZOOM").index = i
            row.label(text=dict(GROUPS)[group])
            row.operator("spp.remove_search",text="",icon="X").index = i
        layout.separator()
        layout.label(text="Search by name, type or library")
        layout.label(text="n:stitch   u:brush   s:starter")
        layout.label(text="Tab changes type. Enter uses a result.")


def edit(find,key,char,ctrl):
    """Text edits use Unicode code points. Only consume typed search input."""
    text = find["text"]
    i = find.get("cursor",len(text))
    select = find.get("select",False)
    if key=="A" and ctrl:
        find.update(select=True,cursor=len(text))
        return False
    if key in {"HOME","END","LEFT_ARROW","RIGHT_ARROW"}:
        if key=="HOME" or key=="LEFT_ARROW" and select:
            i = 0
        elif key=="END" or key=="RIGHT_ARROW" and select:
            i = len(text)
        else:
            i = min(len(text),max(0,i+(1 if key=="RIGHT_ARROW" else -1)))
        find.update(cursor=i,select=False)
        return False
    if key in {"BACK_SPACE","DEL"}:
        if select:
            text,i = "",0
        elif key=="BACK_SPACE":
            start = max(0,i-1)
            if ctrl:
                while start>0 and text[start-1].isspace():
                    start -= 1
                while start>0 and not text[start-1].isspace():
                    start -= 1
            text,i = text[:start]+text[i:],start
        else:
            text = text[:i]+text[i+1:]
    elif char and not ctrl and char.isprintable():
        if select:
            text,i = "",0
        part = char[:asset_query.LIMIT-len(text)]
        text = text[:i]+part+text[i:]
        i += len(part)
    else:
        return False
    changed = text!=find["text"]
    find.update(text=text,cursor=i,select=False)
    return changed


class SPP_OT_find_asset(bpy.types.Operator):
    bl_idname = "spp.find_asset"
    bl_label = "Search Painter Assets"
    bl_description = "Search all shelf cards. Tab changes category. Enter uses the selected asset"
    bl_options = {"INTERNAL"}

    @classmethod
    def poll(cls,ctx):
        from . import interaction
        return bool(ctx.window and ctx.screen and deck.active(ctx) and area(ctx)
                    and not interaction.state(ctx).get("path"))

    def invoke(self,ctx,event):
        from . import interaction
        if event.type=="F" and not ctx.window_manager.spp_keys:
            return {"PASS_THROUGH"}
        self.state = state = interaction.state(ctx)
        self.previous = state.get("finder")
        self.offset = state.get(KEY,0)
        self.find = state["finder"] = self.previous.copy() if self.previous else new()
        self.find.update(focus=True,select=True,cursor=len(self.find["text"]))
        reset(state)
        ctx.window_manager.modal_handler_add(self)
        deck.refresh(ctx)
        return {"RUNNING_MODAL"}

    def finish(self,ctx,restore=False):
        if self.state.get("finder") is self.find:
            self.find["focus"] = False
            if restore:
                if self.previous:
                    self.state["finder"] = self.previous
                else:
                    self.state.pop("finder",None)
                self.state[KEY] = self.offset
        deck.refresh(ctx)

    def cancel(self,ctx):
        self.finish(ctx,True)

    def modal(self,ctx,event):
        from . import interaction
        key = event.type
        if (not deck.active(ctx) or interaction.state(ctx) is not self.state
                or self.state.get("finder") is not self.find or not area(ctx)
                or key=="WINDOW_DEACTIVATE"):
            self.finish(ctx)
            return {"CANCELLED"}
        if key=="ESC" and event.value=="PRESS":
            self.finish(ctx,True)
            return {"CANCELLED"}
        if key in {"LEFTMOUSE","MIDDLEMOUSE","RIGHTMOUSE","PEN","ERASER"} and event.value=="PRESS":
            self.finish(ctx)
            return {"FINISHED","PASS_THROUGH"}
        if key in {"MOUSEMOVE","INBETWEEN_MOUSEMOVE","WHEELUPMOUSE","WHEELDOWNMOUSE",
                   "TIMER","TIMER_REPORT","TIMERREGION"}:
            return {"PASS_THROUGH"}
        if event.value!="PRESS":
            return {"RUNNING_MODAL"}
        find = self.find
        if key=="TAB":
            cycle(find,-1 if event.shift else 1)
            reset(self.state)
        elif key in {"UP_ARROW","DOWN_ARROW"}:
            total = len(results(ctx,find)[0])
            find["index"] = (find["index"]+(1 if key=="DOWN_ARROW" else -1))%max(1,total)
        elif key in {"RET","NUMPAD_ENTER"}:
            self.finish(ctx)
            if event.ctrl or event.oskey:
                bpy.ops.spp.save_search("EXEC_DEFAULT",True)
            elif not event.shift and (find["text"] or find["index"] or find["starred"]):
                rows = results(ctx,find)[0]
                if rows:
                    action = rows[min(len(rows)-1,find["index"])][2]
                    try:
                        with workspace.override(ctx,area(ctx)):
                            interaction.command(ctx,action,event,None)
                    except (ValueError,RuntimeError,IndexError,KeyError,ReferenceError) as exc:
                        self.report({"WARNING"},str(exc)[:140])
            deck.refresh(ctx)
            return {"FINISHED"}
        elif edit(find,key,event.unicode,event.ctrl or event.oskey):
            reset(self.state)
        deck.refresh(ctx)
        return {"RUNNING_MODAL"}


CLASSES = (SPP_OT_save_search,SPP_OT_recall_search,SPP_OT_remove_search,SPP_OT_saved_searches,
           SPP_OT_find_asset)
