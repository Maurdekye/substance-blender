"""Favorite shelf cards in the .blend, recent selections in the current workspace."""
import json

import bpy
from bpy.props import StringProperty


STORE = "_spp_favorites"
FLAG = "_spp_starred"
VIEWS = {"FAVORITES":"Favorites","RECENT":"Recently used"}


def card(action):
    return bool(action) and (
        len(action)==2 and action[0]=="FINISH" or
        len(action)==3 and (action[:2]==("PHYSICS","PICK") or action[0]=="ASSET"
                           and action[1] in {"BRUSH","LOCAL","MASK","STENCIL","IMAGE",
                                             "IMAGE_FILE","STENCIL_FILE"}))


def shelf(action):
    if action[0]=="FINISH":
        return "SURFACE"
    if action[0]=="PHYSICS" or action[1] in {"BRUSH","LOCAL"}:
        return "BRUSH"
    return action[1].removesuffix("_FILE")


def stored(scene):
    raw = scene.get(STORE)
    if not isinstance(raw,str) or len(raw)>1024*1024:
        return set()
    try:
        rows = json.loads(raw)
    except (ValueError,RecursionError):
        return set()
    if not isinstance(rows,list):
        return set()
    return {tuple(row) for row in rows if isinstance(row,list) and len(row) in (2,3)
            and all(isinstance(s,str) for s in row) and card(tuple(row))}


def target(action,images=None):
    # Keep transient session identifiers out of the file. On local assets
    # the flag follows the datablock through renaming and reopening.
    key = action[-1]
    if action[:2]==("ASSET","LOCAL"):
        return bpy.data.brushes.get((key,None)),FLAG
    if action[0]=="ASSET" and action[1].endswith("_FILE"):
        if images is None:
            item = next((i for i in bpy.data.images if str(i.session_uid)==key),None)
        else:
            item = images.get(key)
        return item,FLAG+"_"+shelf(action).lower()
    if action[0]=="FINISH" and key.startswith(("fill:","smart:")) and not key.startswith("smart:base:"):
        uid = key.split(":",1)[1]
        if images is None:
            item = next((m for m in bpy.data.materials if str(m.session_uid)==uid),None)
        else:
            item = images.get(uid)
        return item,FLAG
    return None,""


def marked(scene,action):
    owner,prop = target(action)
    if prop:
        return bool(owner and owner.get(prop))
    return action in stored(scene)


def toggle(scene,action):
    owner,prop = target(action)
    if prop:
        if owner is None or not owner.is_editable:
            raise ValueError("Choose an editable local asset")
        if owner.get(prop):
            del owner[prop]
            return False
        owner[prop] = True
        return True
    items = stored(scene)
    items.symmetric_difference_update({action})
    raw = json.dumps(sorted(items),separators=(",",":"))
    if len(raw)>1024*1024:
        raise ValueError("Remove a favorite before adding another")
    scene[STORE] = raw
    return action in items


def view(state,tab):
    return state.get(("view",tab),"")


def switch(state,tab,key):
    state[("view",tab)] = key if view(state,tab)!=key else ""
    state["shelf_"+tab] = 0


def remember(state,action):
    if not card(action):
        return
    tab = shelf(action)
    if state.get("finder"):
        state["finder"].pop("_catalog",None)
    key = ("recent",tab)
    state[key] = [action]+[a for a in state.get(key,()) if a!=action][:23]
    if view(state,tab)=="RECENT":
        state["shelf_"+tab] = 0


def arrange(scene,state,tab,entries):
    pinned = stored(scene)
    local = {}
    if tab in {"STENCIL","IMAGE"}:
        local = {str(i.session_uid):i for i in bpy.data.images}
    elif tab=="SURFACE":
        local = {str(m.session_uid):m for m in bpy.data.materials if m.asset_data}
    first,rest = [],[]
    for row in entries:
        action = row[2]
        owner,prop = target(action,local)
        if owner and prop and owner.get(prop):
            pinned.add(action)
        (first if action in pinned else rest).append(row)
    mode = view(state,tab)
    if mode=="FAVORITES":
        return first,pinned
    if mode=="RECENT":
        index = {row[2]:row for row in entries}
        return [index[i] for i in state.get(("recent",tab),()) if i in index],pinned
    return first+rest,pinned


def option(layout,ctx,action):
    label = "Remove from favorites" if marked(ctx.scene,action) else "Add to favorites"
    layout.operator("spp.favorite",text=label,icon="SOLO_ON").item = json.dumps(action)


def popup(context,mat,action):
    if action[:2]==("ASSET","MASK"):
        return bpy.ops.spp.smart_options("INVOKE_DEFAULT",key=action[2])

    def draw(menu,ctx):
        layout = menu.layout
        layout.operator_context = "INVOKE_DEFAULT"
        option(layout,ctx,action)
        key = action[-1]
        if action[0]=="FINISH" and mat:
            layout.separator()
            layered = key.startswith("smart:")
            for mode,title in (("PAINT","Paint material"),("FILL","Add material")):
                op = layout.operator("spp.smart_material" if layered else "spp.finish",text=title)
                if layered or key.startswith("fill:"):
                    op.asset = key
                else:
                    op.kind = key
                op.mode = mode
        elif action[0]=="ASSET" and action[1] in {"LOCAL","IMAGE_FILE","STENCIL_FILE"}:
            from . import letters, vector_assets
            source,_ = target(action)
            if source and vector_assets.vector(source):
                op = layout.operator("spp.vector_art",text="Vector options")
                op.use,op.source = shelf(action),vector_assets.source(source).name
            elif source and letters.values(source):
                op = layout.operator("spp.lettering",text="Create a new version")
                op.use,op.source = shelf(action),source.name

    context.window_manager.popup_menu(draw,title="Asset")


class SPP_OT_favorite(bpy.types.Operator):
    bl_idname = "spp.favorite"
    bl_label = "Favorite Asset"
    bl_description = "Pin this card at the start of matching shelf results"
    bl_options = {"UNDO","INTERNAL"}
    item: StringProperty(options={"SKIP_SAVE","HIDDEN"})

    def execute(self,ctx):
        from . import deck,interaction,palette
        try:
            if len(self.item)>8192:
                raise ValueError("Invalid shelf asset")
            value = json.loads(self.item)
            if not isinstance(value,list) or not all(isinstance(s,str) for s in value):
                raise ValueError("Invalid shelf asset")
            action = tuple(value)
            if not card(action):
                raise ValueError("Unknown shelf asset")
            tab = shelf(action)
            state = interaction.state(ctx)
            if not any(r[2]==action for r in palette.items(ctx,tab,True)):
                raise ValueError("This asset is no longer on the shelf")
            added = toggle(ctx.scene,action)
            if state.get("finder"):
                from . import asset_search
                state["finder"].pop("_catalog",None)
                asset_search.reset(state)
            elif added and view(state,tab)!="RECENT":
                state["shelf_"+tab] = 0
            deck.refresh(ctx)
        except (ValueError,TypeError,RuntimeError,RecursionError) as exc:
            self.report({"WARNING"},str(exc)[:160])
            return {"CANCELLED"}
        return {"FINISHED"}
