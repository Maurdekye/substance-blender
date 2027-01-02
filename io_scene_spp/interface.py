"""Responsive controls for the dedicated Painter canvas, layer stack and shelf."""
import bpy

from . import geometry_ui, unified, uv_tiles, symmetry, source_view
import numpy as np

from . import particle_tool, particle_ui
from . import path_layers, path_tool, path_ui, region_tool, region_ui, effect_ui, mask_stack, mask_history, pattern_edit, pattern_panel
from . import pattern_transform, brush_panel
from . import deck, finishes, folders, graph, sets, stack_tools, studio, targets, tools, workspace
from .drawkit import (BG, PANEL, RAISED, FIELD, LINE, SUBTLE, MUTED, INK, ACCENT,
                      ACTIVE, HOVER, ALERT, DARK, rgb, fade, srgb, raw_chip)


CHANNELS = {key: label for key, label, *_ in graph.CHANNEL_INFO}
NAMES = {"LIT": "Material", "MESH": "Mesh map", "STROKES": "Coverage", **CHANNELS}
ROLES = {"MASK": "Mask", "STROKES": "Material strokes", "CHANNEL": "Channel strokes", "EFFECT": "Mask paint"}
ICONS = {"PAINT":"brush", "ERASE":"erase", "PROJECT":"project", "POLYGON":"polygon",
         "SMEAR":"smear", "CLONE":"clone", "BLUR":"blur", "BUCKET":"fill"}
KEYS = {"PAINT":"1", "ERASE":"2", "PROJECT":"3", "POLYGON":"4", "SMEAR":"5", "CLONE":"6"}
SHELVES = (("SURFACE","Materials"), ("BRUSH","Brushes"), ("MASK","Masks"), ("STENCIL","Stencils"), ("IMAGE","Decals"))
MODES = (("FILL","Fill"), ("PAINT","Brush"), ("REPLACE","Replace"))


def subject(context):
    mat = studio.material(context)
    layer = graph.selected(mat) if mat else None
    return (context.screen.session_uid,
            context.active_object.session_uid if context.active_object else 0,
            mat.session_uid if mat else 0, len(mat.spp_layers) if mat else 0,
            mat.spp_index if mat else -1, layer.as_pointer() if layer else 0,
            mat.spp_target if mat else "", len(layer.masks) if layer else 0,
            layer.mask_index if layer else -1)


def brush_prop(context, name):
    paint = context.tool_settings.image_paint
    return unified.owner(paint,name)


def paint_color(context):
    owner = brush_prop(context, "color")
    return tuple(owner.color) + (1.,) if owner else INK


def brush_chip(ctx):
    mat = studio.material(ctx)
    color = paint_color(ctx)
    if not mat or ctx.scene.spp_paint.quick or targets.current(mat)[2]:
        return color
    return srgb(color) if mat.spp_layer_channel in {"color","glow"} else color


def value_label(val, units="%"):
    if units == "%":
        return f"{round(val*100)}%"
    if units == "x":
        return f"{val:.2f}×"
    return f"{round(val)}{units}"


def bar(p, x, y, w, name, val, prop, units="%", fraction=None, height=27, color=ACCENT):
    if w < 36:
        return
    f = val if fraction is None else fraction
    hover = p.hit((x,y,w,height), ("SLIDE",prop), f"{name}    Drag to adjust  •  Shift for precision")
    p.rect(x, y, w, height, HOVER if hover else FIELD, 4)
    level = round(max(0.,min(1.,f))*(w-2))
    if level:
        p.rect(x+1, y+1, level, height-2, fade(color,.13 if hover else .065), 3)
    p.rect(x+3, y+height-2, max(0,level-4), 1, fade(color,.88 if hover else .64), .5)
    if w >= 78:
        p.text(x+8,y+height/2, name, MUTED, 12, w-56)
    p.text(x+w-8,y+height/2, value_label(val,units), INK, 12, min(w-10,55), "RIGHT")


def select(p, x, y, w, action, title, tip, icon="", active=False, height=27):
    if w < 35:
        return
    hover = p.hit((x,y,w,height), action, tip)
    p.rect(x, y, w, height, HOVER if hover else ACTIVE if active else FIELD, 5)
    color = ACCENT if active else INK if hover else MUTED
    if icon and w >= 88:
        p.icon(icon,x+16,y+height*.5,color,16)
        offset = 30
    else:
        offset = 9
    p.text(x+offset,y+height*.5,title,color,12,w-offset-22)
    p.icon("down",x+w-12,y+height*.5,color,13)


def segments(p, x, y, w, items, current, prefix, height=28):
    p.rect(x,y,w,height,FIELD,6)
    cell = (w-4)/len(items)
    for i, (key,label) in enumerate(items):
        active = key == current
        p.button((x+2+cell*i,y+2,cell,height-4),(prefix,key),label,label=label,
                 bg=HOVER if active else None, fg=INK if active else MUTED)


def swatch_button(p, box, action, color, tip):
    x, y, w, h = box
    hover = p.hit(box, action, tip)
    p.rect(x,y,w,h,ACCENT if hover else LINE,5)
    p.rect(x+1,y+1,w-2,h-2,color,4)


def brush_button(p,context,mat,start):
    # The white paint value on a material layer only controls coverage.
    # Show the actual material at brush size instead, with a coverage dot.
    if mat.spp_target=="STROKES" and not context.scene.spp_paint.quick and brush_panel.eligible(context):
        from . import ink_panel
        values,keys = ink_panel.fields(context,mat)
        data = ink_panel.payload({k:values[k] for k in keys})
        tip = "Brush material   •   Right-click for stroke coverage"
        p.button((start,7,32,30),("BR_INK","CHIP"),tip,bg=FIELD)
        p.image(("ink_ball",data),start+3,9,26,26)
        p.dot(start+27,32,5,BG)
        p.dot(start+27,32,3.6,brush_chip(context))
    else:
        swatch_button(p,(start,9,32,26),("POP","COLOR"),brush_chip(context),"Brush color")


def viewbar(p, context, mat):
    w = p.w
    image = context.area.type == "IMAGE_EDITOR"
    both = sum(a.type in {"VIEW_3D","IMAGE_EDITOR"} for a in context.screen.areas) > 1
    here = "SPLIT" if both else "IMAGE" if image else "MODEL"
    p.hit((0,0,w,44))
    p.rect(0,0,w,44,PANEL)
    p.rect(0,43,w,1,BG)
    settings = context.tool_settings.image_paint
    polygon = mat and region_tool.active(context)
    particles = mat and particle_tool.active(context)
    painting = bool(not polygon and not particles and mat and context.mode == "PAINT_TEXTURE" and settings.canvas and settings.brush)
    if w < 190:
        p.button((10,7,w-20,29),("POP","VIEW"),"View options","split","Views")
        return
    start = 13
    if image:
        from . import sheet
        if both or not painting:
            if w > 320:
                p.icon("grid",22,22,MUTED,17)
                p.text(39,22,"2D",INK,13,25)
                start = 67
        else:
            brush_button(p,context,mat,start)
            start += 40
        style = sheet.wire(context)
        tip = {"OFF":"Hide UVs","WIRE":"Show all UV edges","ISLANDS":"Show UV island outlines"}
        label = {"OFF":"UVs off","WIRE":"Wire","ISLANDS":"Islands"}
        width = 89 if w > 314 else 31
        p.button((start,8,width,28), "UV", tip[sheet.next_wire(context)], "polygon",
                 label.get(style,"UVs") if width>32 else "",active=style!="OFF")
        start += width+10
    elif polygon or particles:
        start = 13
    elif painting:
        brush_button(p,context,mat,start)
        start += 40
    else:
        item = mask_stack.active(graph.selected(mat)) if mat and mat.spp_target=="EFFECT" else None
        if item:
            p.icon(effect_ui.ICONS[mask_stack.kind(item)],23,22,ACCENT,17)
            label = item.name+"   ·   "+graph.selected(mat).name
        else:
            p.icon("box",23,22,MUTED,18)
            label = context.active_object.name if context.active_object else "3D view"
        p.text(41,22,label,INK,13,min(214,w*.23))
        start = min(214,w*.23)+54

    right = w - 11
    view_w = 141 if w > 360 else 102
    if right-start >= view_w+40:
        right -= 32
        p.button((right,7,31,29),("FRAME",),"Frame the model and image    F","fit", size=18)
        right -= view_w+6
        segments(p,right,7,view_w,(("MODEL","3D"),("SPLIT","Split"),("IMAGE","2D")),here,"VIEW",30)
    else:
        right -= 40
        p.button((right,7,34,29),("POP","VIEW"),"Switch views","split")
    state = context.scene.spp_paint
    if (mat and context.mode=="PAINT_TEXTURE" and (not image or not both) and right-start>41
            and (state.hide_excluded or next(geometry_ui.masks.paint_rules(mat),None))):
        right -= 36
        p.button((right,7,31,29),("GEOM","HIDE"),
                 "Show excluded parts" if state.hide_excluded else "Hide excluded parts to paint underneath",
                 "solo",active=state.hide_excluded,size=17)
    if mat and (right-start > 345 or (not painting and not polygon and not particles and right-start > 140)):
        right -= 144
        name = sheet.channel(mat) if image and sheet.enabled(context) else mat.spp_display_channel
        select(p,right,7,132,("POP","DISPLAY"),"Mask" if mat.spp_preview else
               NAMES.get(name,"Material"),"Preview channel   C   •   Material   M",
               "sphere",mat.spp_preview or mat.spp_display_channel != "LIT",30)

    if particles and not (image and both):
        particle_ui.strip(p,context,start,right)
    elif polygon and not (image and both):
        region_ui.strip(p,context,mat,start,right)
    elif image and (both or not painting):
        target = context.space_data.image
        if mat and mat.spp_target=="EFFECT":
            active = graph.selected(mat)
            item = mask_stack.active(active)
            if sheet.enabled(context):
                label = active.name if active else "Layer stack"
            else:
                label = item.name if item and item.image else "Base mask"
        else:
            label = target.name if target else "Layer stack" if mat and sheet.enabled(context) else "Choose a layer"
        p.text(start,22,label,MUTED,12,right-start-8)
    elif painting:
        size = brush_prop(context, "size").size
        from . import gestures
        strength = gestures.flow(context.tool_settings.image_paint)
        spacing = settings.brush.spacing
        fields = [("Size",size,"size"," px",size/300),("Flow",strength,"strength","%",strength),
                  ("Spacing",spacing*.01,"spacing","%",spacing/100)]
        count = min(3, max(0,int((right-start-36)/111)))
        width = min(141, (right-start-36)/max(1,count))
        for name,val,prop,unit,f in fields[:count]:
            bar(p,start,8,width-7,name,val,prop,unit,f,28)
            start += width
        for action,tip,icon,on in ((("POP","BRUSH"),"Brush settings    Right-click","adjust",
                                 brush_panel.state(context).get("brush_host")==context.area.as_pointer()),
                                   (("TOOL","MIRROR"),symmetry.tip(context),"mirror",bool(symmetry.active(context)))):
            if start+33 <= right:
                p.button((start,7,31,30),action,tip,icon,active=on,size=18)
                start += 35
    elif mat:
        if right-start >= 118:
            p.button((start,7,107,30),("TOOL","PAINT"),"Paint on a new layer or resume the current target",
                     "brush","Paint",bg=RAISED)
            start += 118
        if right-start >= 180:
            p.text(start,22,mat.spp_set,MUTED,12,right-start-10)


def uvbar(p, context, state, mat):
    from . import sheet
    if p.w < 192 or p.h < 162:
        return
    active = "STACK" if sheet.enabled(context) and not state.get("uv_note") else "TARGET"
    has_view = workspace.viewport(context)
    top = p.h-48
    left = p.w-166
    p.hit((left-6,top-5,156,38))
    p.rect(left-6,top-5,156,38,PANEL,7)
    segments(p,left,top,144,(("STACK","Stack"),("TARGET","Target")),active,"SHEET",28)
    if has_view and p.w>310:
        if state.get("uv_note"):
            label = "Target only"
        elif active=="STACK":
            key = sheet.channel(mat)
            label = "Mask" if key=="MASK" else NAMES.get(key,"Base Color")
        else:
            label = ROLES.get(mat.spp_target,"Paint target")
            if mat.spp_target=="EFFECT" and not targets.current(mat)[0]:
                label = "Base mask"
        w = min(p.w-200,122)
        if active=="STACK":
            p.button((14,top,w,28),("POP","DISPLAY"),"Choose a preview channel",label=label,bg=PANEL)
        else:
            p.hit((14,top,w,28),(),state.get("uv_note",""))
            p.rect(14,top,w,28,fade(PANEL,.96),5)
            p.text(14+w/2,top+14,label,ALERT if state.get("uv_note") else MUTED,12,w-16,"CENTER")


def canvas(p, context, state):
    if state.get("path"):
        path_tool.strip(context,p,state["path"])
        return
    mat = studio.material(context)
    polygon = mat and region_tool.active(context)
    particles = mat and particle_tool.active(context)
    if particles and context.area.type in particle_tool.CANVAS:
        particle_tool.overlay(context)
    if polygon:
        region_ui.marquee(p,context,polygon)
    if mat and context.area.type=="IMAGE_EDITOR":
        pattern_transform.handles(p,context,mat)
    viewbar(p,context,mat)
    if s:=geometry_ui.active(context):
        geometry_ui.strip(p,context,mat,s)
        return
    if not mat or p.h < 172:
        return
    if context.area.type == "IMAGE_EDITOR":
        pattern_transform.bar(p,context,mat)
        uvbar(p,context,state,mat)
        if workspace.viewport(context):
            if particles:
                particle_ui.status(p,context,particles,p.w-198)
            else:
                brush_panel.status(p,context,mat)
            return
    enabled = context.window_manager.spp_keys
    from . import material_picker
    active = "PICK" if material_picker.active(context) else tools.mode(context)
    all_tools = [(("TOOL",k), name + ("    " + KEYS[k] if enabled and k in KEYS else ""),
                  ICONS[k],k==active) for k,name,_,_ in tools.TOOLS]
    all_tools.insert(2,(("PATH",),"Paint along path  •  Right-click for settings","path",False))
    all_tools.insert(3,(("PHYSICS","TOGGLE"),"Particle brushes  •  Right-click for settings",
                        "particles",bool(particles)))
    all_tools += [(("PICK",),"Pick material    P   •   Shift P for all channels","sample",active=="PICK"),
                  (("QUICK",),"Edit quick mask    U","mask",context.scene.spp_paint.quick),
                  (("TAB","STENCIL"),"Choose a stencil","stencil",state.get("tab")=="STENCIL")]
    size = min(36, max(25,(p.h-144)/len(all_tools)))
    if p.h < 145+25*len(all_tools):
        count = max(1,int((p.h-120)/size)-1)
        all_tools = all_tools[:count]+[(("POP","BRUSH"),"More tools","more",False)]
    top, left = 61, 15
    h = 10 + size*len(all_tools) + 12
    p.hit((left,top,44,h))
    p.rect(left-1,top+2,46,h+1,fade(BG,.35),10)
    p.rect(left,top,44,h,fade(PANEL,.985),9)
    y = top+5
    for j,(action,tip,icon,on) in enumerate(all_tools):
        if j in (5,9):
            p.rect(left+9,y+2,26,1,LINE)
            y += 6
        p.button((left+5,y,34,size-1),action,tip,icon,active=on,size=min(20,size*.60))
        if on:
            p.rect(left,y+8,2,size-16,ACCENT,1)
        y += size

    if not particles:
        brush_panel.status(p,context,mat)
    room = p.w-(198 if context.area.type=="IMAGE_EDITOR" else 35)
    if room > 64 and p.h > 250:
        if particles:
            particle_ui.status(p,context,particles,room)
        elif polygon:
            region_ui.status(p,context,mat,polygon,room)
        elif mat.spp_preview or mat.spp_display_channel != "LIT":
            p.button((15,p.h-45,min(152,room),29),("TOOL","MATERIAL"),"Return to material    M",
                     "sphere","Show material" if room>126 else "",bg=PANEL,fg=ACCENT)
        elif context.mode == "PAINT_TEXTURE" and targets.session(context,mat) and graph.selected(mat):
            layer = graph.selected(mat)
            role = "Quick mask" if context.scene.spp_paint.quick else ROLES.get(
                mat.spp_target,CHANNELS.get(mat.spp_layer_channel,"Paint"))
            w = min(270,room,86+len(role + layer.name)*6.4)
            box = (15,p.h-45,w,29)
            hov = p.hit(box,("END",),"Finish painting and return to Object Mode")
            p.rect(*box,HOVER if hov else fade(PANEL,.96),7)
            p.dot(30,p.h-30,3.3,ACCENT)
            if w > 92:
                p.text(42,p.h-30,"Done painting" if hov else role + "   /   "+layer.name,
                       INK if hov else MUTED,12,w-54)
            p.icon("check",w-1,p.h-30,ACCENT,15)


def window(state, key, items, count, selected=None, changed=None):
    """Keep the selection in view on change while allowing manual scrolling."""
    count = max(1,count)
    total = len(items)
    start = state.get(key,0)
    if selected is not None and state.get(key+"_selected") != changed:
        if selected < start:
            start = selected
        elif selected >= start+count:
            start = selected-count+1
        state[key+"_selected"] = changed
    start = state[key] = min(max(0,start),max(0,total-count))
    return start, items[start:start+count]


def scrollbar(p, x, y, height, total, first, count, key):
    if total <= count:
        return
    h = min(height, max(14,height*count/total))
    yy = y+(height-h)*first/(total-count)
    hover = p.hit((x-6,y,11,height),("SCROLL",key,y,height,h,total-count),"Scroll")
    p.rect(x-2,y,3,height,FIELD,1.5)
    p.rect(x-2,yy,3,h,MUTED if hover else LINE,1.5)


def chip(p, layer, key, x, y, size, on, mask=False, live=None):
    frame = ACCENT if on else ALERT if mask and not layer.use_mask else LINE
    p.rect(x,y,size,size,frame,5)
    gap = 2 if on else 1
    p.rect(x+gap,y+gap,size-2*gap,size-2*gap,BG,4)
    img = layer.mask if mask else layer.paint if key == "color" else getattr(layer,"map_"+key)
    enabled = mask or getattr(layer,"use_"+key)
    if not mask and layer.folder:
        p.icon("folder",x+size*.5,y+size*.5,ACCENT if on else MUTED,18)
        return
    if not enabled:
        p.dot(x+size*.5,y+size*.5,2.5,SUBTLE)
        return
    if live and live.has_data and live.source in {"GENERATED","FILE"}:
        p.canvas(live,"mask" if mask or live!=img else key,x+3,y+3,size-6)
    image = raw_chip(img)
    if mask and not on and (layer.masks or layer.invert):
        from . import thumbs
        image = thumbs.mask_summary(layer) or image
    if not mask and key=="color" and layer.stamp and layer.source in {"DECAL","UV_DECAL"}:
        from . import thumbs
        image = thumbs.asset_key(layer.stamp) or image
    if not image and not img and key == "color" and layer.finish_detail and layer.finish in finishes.FINISHES:
        image = ("material", layer.finish)
    if image:
        p.image(image,x+3,y+3,size-6,size-6)
    elif not img:
        v = getattr(layer,key)
        color = srgb(v) if key in {"color","glow"} else (
            tuple(v)+(1.,) if key == "normal" else ((v+1)*.5 if key == "height" else v,)*3+(1.,))
        p.rect(x+3,y+3,size-6,size-6,color,3)
        if key=="color" and layer.path_recipe:
            p.icon("path",x+size*.5,y+size*.5,DARK if sum(color[:3])>1.3 else INK,18)
    elif mask:
        p.rect(x+3,y+3,size-6,size-6,INK if img.get("spp_white_mask") else rgb("07090c"),3)
    else:
        p.icon("brush",x+size*.5,y+size*.5,MUTED,16)
    if mask and not layer.use_mask:
        p.icon("close",x+size*.5,y+size*.5,ALERT,19)


def project_row(p, context):
    w = p.w
    p.rect(0,0,w,47,PANEL)
    if w >= 299:
        p.button((9,8,109,31),("MENU","project"),"Project menu and workspace settings",
                 "layers","Painter",size=20,text_size=15,fg=ACCENT)
        p.icon("down",116,24,MUTED,13)
    else:
        p.button((8,8,30,31),("MENU","project"),"Project menu","layers",fg=ACCENT)
    if w > 192:
        p.button((w-181,8,31,31),"OPEN","Open a Painter project","open",size=18)
        p.button((w-147,8,31,31),"SAVE","Save as a Blender file    Ctrl-click for .spp","save",size=17)
    if w > 148:
        p.button((w-108,8,68,31),("TOOL","EXPORT"),"Export texture maps    Ctrl Shift E",
                 label="Export",accent=True,text_size=13)
        p.button((w-38,8,26,31),("MENU","export"),"Save a Painter project, Blender scene or texture maps",
                 "down",accent=True,size=14)
    p.rect(0,46,w,1,BG)


def tile_switch(p,obj,mat,idx):
    """Keep neighboring tiles one click away even with a collapsed set list."""
    if not mat or uv_tiles.ATTR not in mat:
        return 0
    choices = []
    for i,slot in enumerate(obj.material_slots):
        m = slot.material
        if m and m.spp_report==mat.spp_report and m.spp_uid==mat.spp_uid and uv_tiles.ATTR in m:
            choices.append((uv_tiles.number(uv_tiles.location(m)),i,m.get("spp_tile_label","")))
    if len(choices)<=1:
        return 0
    choices.sort()
    if len(choices)>4:
        pos = next((j for j,(_,i,_) in enumerate(choices) if i==idx),0)
        start = min(max(0,pos-1),len(choices)-4)
        choices = choices[start:start+4]
    y = 86
    p.rect(0,y,p.w,34,PANEL)
    start = 65 if p.w>=267 else 11
    if start>11:
        p.text(16,y+13,"Tiles",MUTED,12,46)
    width = (p.w-start-10)/len(choices)
    for j,(number,i,label) in enumerate(choices):
        p.button((start+j*width,y,width-4,25),("SET","SELECT",i),
                 (str(number)+"   •   "+label).rstrip(" •"),label=str(number),text_size=12,
                 bg=FIELD,active=i==idx)
    return 34


def texture_sets(p,context,state,obj):
    w = p.w
    count = len(obj.material_slots)
    idx = obj.active_material_index
    hidden, solo = sets.state(obj)
    carry = state.get("carry")
    dest = carry.dest if carry else None
    open_list = obj.spp_show_sets
    p.rect(0,47,w,39,PANEL)
    p.button((8,52,24,28),"SETS","Collapse or expand texture sets","down" if open_list else "right",size=14)
    p.hit((32,50,w-142,31),"SETS","Collapse or expand texture sets")
    current = obj.active_material
    title = "Texture sets" if open_list else ((current.spp_set or current.name) if current else obj.name)
    p.text(36,66,title,INK,14,w-149)
    if open_list and w > 249:
        p.text(129,66,str(count),SUBTLE,12,35)
    p.button((w-100,52,27,27),("SET","SOLO",idx),"Isolate this texture set    Alt Q","solo",active=solo>=0)
    p.button((w-71,52,27,27),("SET","ALL",idx),"Show all texture sets","eye",active=bool(hidden))
    p.button((w-41,52,27,27),("POP","MAPS"),"Resolution, mesh maps and assignments","adjust")
    offset = tile_switch(p,obj,current,idx)
    if not open_list:
        return 89+offset
    rows = int(min(5, max(1,(p.h-537-offset)//73)))
    step = 29
    first, visible = window(state,"sets",range(count),rows,idx,(obj.session_uid,idx))
    top = 86+offset
    height = len(visible)*step
    p.scroll((0,top,w,height),"sets",first,count,rows)
    p.rect(0,top,w,height+7,PANEL)
    for j,slot in enumerate(visible):
        y = top+j*step
        mat = obj.material_slots[slot].material
        active = slot == idx
        name = mat.spp_set if mat and mat.spp_ready and mat.spp_set else mat.name if mat else "Empty slot"
        on = slot==solo if solo>=0 else slot not in hidden
        hover = p.hit((10,y,w-21,step-1),("SET","SELECT",slot),name+"    Select texture set")
        landing = dest and dest.obj==obj and dest.slot==slot
        if landing:
            p.rect(10,y,w-21,step-1,ACCENT,5)
            p.rect(12,y+2,w-25,step-5,ACTIVE,4)
        elif hover or active:
            p.rect(10,y,w-21,step-1,HOVER if hover else ACTIVE,5)
        p.button((12,y,28,step-1),("SET","VISIBLE",slot),"Visibility   •   Alt-click to isolate",
                 "eye" if on else "hidden",size=15,fg=MUTED if on else SUBTLE)
        col = ACCENT if active or landing else INK if on else SUBTLE
        if mat and uv_tiles.ATTR in mat:
            p.text(43,y+14,str(uv_tiles.number(uv_tiles.location(mat))),col,11,38)
            label = mat.get("spp_tile_label") or mat.get("spp_set_base") or name
            p.text(86,y+14,label,col,13,w-163)
        else:
            p.icon("box",54,y+14,col,15)
            p.text(70,y+14,name,col,13,w-147)
        if slot in obj.get("_spp_bad_uv",()) or not obj.data.uv_layers.active:
            p.button((w-75,y+2,59,23),("REPAIR",slot),"Prepare a separate paint UV map for this set",
                     label="Fix UVs",bg=FIELD,fg=ALERT,text_size=11)
        elif mat and mat.spp_ready:
            p.text(w-23,y+14,mat.spp_size,ACCENT if active else SUBTLE,11,45,"RIGHT")
        else:
            p.text(w-23,y+14,"Set up",MUTED,11,48,"RIGHT")
    scrollbar(p,w-6,top,height,count,first,rows,"sets")
    return top+height+10


def stack_header(p,ctx,mat,layer,y):
    w = p.w
    p.rect(0,y,w,80,PANEL)
    p.text(15,y+21,"Layers",INK,15,62)
    buttons = [(("ADD","PAINT"),"New paint layer","brush"), (("ADD","FILL"),"New fill layer","fill"),
               (("ADD","FOLDER"),"New folder","folder"),
               (("MENU","mask") if layer and layer.mask else ("ADD","BLACK"),"Mask options   •   Ctrl for color selection" if layer and layer.mask
                else "Black mask   •   Shift for white   •   Ctrl to pick IDs   •   Right-click for options","mask"),
               (("STACK","DUPLICATE"),"Duplicate selection    Ctrl D","duplicate"),
               (("STACK","DELETE"),"Remove selected layers","trash"),
               (("MENU","layer"),"More layer actions","more")]
    if mat.spp_target=="EFFECT" and layer and mask_stack.active(layer):
        buttons[4:6] = [(("FX","DUPLICATE"),"Duplicate this mask effect    Ctrl D","duplicate"),
                        (("FX","DELETE"),"Remove this mask effect","trash")]
    if w < 279:
        buttons = buttons[:2]+buttons[3:4]+buttons[-1:]
    if not layer:
        buttons = buttons[:3]+buttons[-1:]
    cell = max(22,min(32,(w-90)/len(buttons)))
    for i,(action,tip,icon) in enumerate(buttons):
        p.button((w-10-cell*(len(buttons)-i),y+6,cell-1,30),action,tip,icon,size=17)
    k = mat.spp_layer_channel
    cx = int((w-36)*.323)
    select(p,13,y+43,cx,("POP","CHANNEL"),CHANNELS.get(k,"Base Color"),"Select layer channel")
    if layer:
        ident = "blend" if k == "color" else "blend_"+k
        if not (layer.folder and k=="normal") and hasattr(layer,ident):
            mode = layer.bl_rna.properties[ident].enum_items.get(getattr(layer,ident))
            select(p,18+cx,y+43,cx,("POP","BLEND"),mode.name if mode else "Blend","Blend mode")
        value = getattr(layer,"opacity_"+k)
        bar(p,23+cx*2,y+43,w-36-cx*2,"Opacity",value,"opacity_"+k)
    else:
        p.button((19+cx,y+43,w-32-cx,27),("ADD","PAINT"),"Add your first paint layer","brush","Start painting",bg=RAISED)
    return y+80


def layers(p,ctx,state,mat,top,limit):
    w = p.w
    h = limit-top
    p.rect(0,top,w,h,BG)
    visible = effect_ui.rows(mat)
    original = source_view.entries(state,mat)
    count = len(visible)+len(original)
    if count == 0:
        p.text(w/2,top+29,"Ready to paint",INK,15,w-40,"CENTER")
        if h>75:
            p.text(w/2,top+52,"Add a layer or choose a material below.",MUTED,12,w-30,"CENTER")
        return
    idx = mat.spp_index
    step = 40 if h>172 else 34
    rows = max(1,int((h-8)/step))
    selected,change = effect_ui.focus(mat,visible,rows)
    if state.get("layers_selected")!=change and idx in visible:
        start = visible.index(idx)
        if selected-start<rows and start<state.get("layers",0):
            state["layers"] = start
    first, entries = window(state,"layers",visible+original,rows,selected,change)
    p.scroll((0,top,w,h),"layers",first,count,rows)
    key = mat.spp_layer_channel
    solo = stack_tools.solo_bounds(mat)
    live = (ctx.tool_settings.image_paint.canvas if ctx.mode=="PAINT_TEXTURE"
            and targets.session(ctx,mat) and not ctx.scene.spp_paint.quick else None)
    drag_from,drag_to,zone,message = state.get("drag",(-1,-1,"",""))
    carry = state.get("carry")
    if carry and carry.dest and carry.dest.mat==mat and carry.dest.row>=0 and carry.dest.effect<0:
        drag_to,zone = carry.dest.row,"INSIDE"
    for j,i in enumerate(entries):
        y = top+4+j*step
        if isinstance(i,tuple):
            effect_ui.row(p,mat,state,*i,y,step,live)
            continue
        if i<0:
            source_view.draw(p,mat,state,i,y,step)
            continue
        layer = mat.spp_layers[i]
        mid = y+(step-2)/2
        selected = i == idx
        on = stack_tools.is_visible(layer,i,solo)
        mask = selected and mat.spp_target in {"MASK","EFFECT"}
        note = layer.note if layer.note else "Drag to move or double-click to rename"
        hover = p.hit((8,y,w-17,step-2),("ROW",i),layer.name+"   •   "+note)
        if selected or hover or layer.marked or i==drag_from:
            p.rect(8,y,w-18,step-2,ACTIVE if selected or i==drag_from else HOVER if hover else RAISED,5)
        if i==drag_to:
            if zone in {"INSIDE","MASK"}:
                p.rect(8,y,w-18,step-2,ACCENT,5)
                p.rect(10,y+2,w-22,step-6,ACTIVE,4)
            elif zone == "INVALID":
                p.rect(8,y,w-18,step-2,fade(ALERT,.24),5)
            else:
                stop = folders.end(mat.spp_layers,i)-1 if zone=="AFTER" else i
                # A drop after an expanded group moves past its entire branch.
                stop_row = max(k for k,row in enumerate(entries) if 0<=effect_ui.owner(row)<=stop)
                line = top+3+step*(stop_row+(zone=="AFTER"))
                start = 15+min(6,layer.depth)*10
                p.dot(start,line,3.5,ACCENT)
                p.rect(start,line-1,w-12-start,2,ACCENT,1)
        if selected:
            p.rect(8,y+5,2,step-12,ACCENT,1)
        eye = "solo" if solo and solo[0] == i else "eye" if on else "hidden"
        p.button((12,mid-13,26,26),("EYE",i),"Visibility   •   Alt-click to isolate",eye,
                 fg=MUTED if on else SUBTLE, size=16)
        x = 42 + min(6,layer.depth)*10
        if layer.folder:
            p.button((x-3,mid-13,17,26),("FOLD",i),"Expand or collapse folder",
                     "right" if layer.folded else "down",size=14)
            x += 16
        side = min(30,step-6)
        chip(p,layer,key,x,mid-side/2,side,selected and not mask,
             live=live if selected and not mask else None)
        p.hit((x-1,mid-step/2,side+3,step),("TARGET",i,"CONTENT"),"Select layer contents")
        x += side+5
        if layer.mask:
            chip(p,layer,key,x,mid-side/2,side,mask,True,live if mask and mat.spp_target=="MASK" else None)
            if layer.masks:
                p.rect(x+4,mid+side/2+1,side-8,1.5,ACCENT if mask else SUBTLE,1)
            if mask and (layer.masks or layer.invert):
                p.mask(mat,x+3,mid-side/2+3,side-6)
            p.hit((x-1,mid-step/2,side+3,step),("TARGET",i,"MASK"),
                  "Paint mask   •   Drag to copy   •   Alt to isolate   •   Shift to disable")
            x += side+5
        x += 4
        right = w-20
        if layer.source=="REBUILD" and right-x>135:
            right = source_view.detail_button(p,mat,layer,i,right,mid)
        if layer.source!="REBUILD" and (layer.geometry_rule or hover or selected) and right-x>51:
            right = geometry_ui.row_icon(p,ctx,layer,i,right,mid)
        if layer.color_link and right-x>84:
            p.icon("link",right-7,mid,ACCENT if selected else MUTED,14)
            right -= 22
        if layer.marked:
            p.icon("check",right-6,mid,ACCENT,14)
            right -= 20
        if layer.opacity < .999:
            p.text(right,mid,value_label(layer.opacity),SUBTLE if not selected else MUTED,11,45,"RIGHT")
            right -= 42
        if layer.masks or (mask and w>249):
            p.button((right-20,mid-13,25,26),("FX_OPEN",i),
                     "Collapse effects" if mask else "Show mask effects",
                     "down" if mask else "right",size=14,fg=ACCENT if mask else MUTED)
            right -= 22
        elif layer.adjust:
            p.text(right,mid,"fx",ACCENT if selected else SUBTLE,12,18,"RIGHT")
            right -= 23
        if i==drag_to and zone in {"INSIDE","MASK"} and right-x>90:
            p.text(right,mid,"Inside" if zone=="INSIDE" else "Copy mask",ACCENT,12,73,"RIGHT")
            right -= 78
        p.text(x,mid,layer.name,INK if selected or on else SUBTLE,13,right-x)
    scrollbar(p,w-6,top+6,h-12,count,first,rows,"layers")

def ink(p,context,y,painting,left=15,width=None):
    pad,col = left,((width if width is not None else p.w-30)-8)/2
    on = painting and min(paint_color(context)[:3]) > .5
    for j,(key,label,c) in enumerate((("WHITE","Reveal",INK),("BLACK","Hide",rgb("08090c")))):
        x = pad+j*(col+8)
        is_on = bool(painting and (on if j==0 else not on))
        hover = p.hit((x,y,col,29),("INK",key),label+" with the brush    X to swap")
        p.rect(x,y,col,29,HOVER if hover else ACTIVE if is_on else RAISED,5)
        p.dot(x+17,y+14,6.4,LINE)
        p.dot(x+17,y+14,5.7,c)
        p.text(x+32,y+14,label,ACCENT if is_on else INK,13,col-35)


def controls(p, context, mat, layer, top):
    w, h = p.w, p.h-top-40
    p.rect(0,top,w,h,PANEL)
    if s:=geometry_ui.active(context):
        geometry_ui.controls(p,context,mat,top,s)
        return
    if path_tool.active(context):
        path_ui.dock(p,context,path_tool.active(context),top)
        return
    if particle_tool.active(context):
        particle_ui.dock(p,context,top)
        return
    if region_tool.active(context):
        region_ui.controls(p,context,mat,top)
        return
    if not layer:
        p.text(17,top+23,"Project",INK,15,w-45)
        p.button((15,top+48,w-30,32),("POP","SOURCE"),"Imported layers and source images",
                 "layers","Original layers",bg=RAISED)
        return
    target = mat.spp_target
    mask = target in {"MASK","EFFECT"}
    if target=="EFFECT" and path_layers.selected(mat) and h>=145:
        path_ui.edit_button(p,top+5,w)
        top += 34
        h -= 34
    if target=="EFFECT" and not context.scene.spp_paint.quick:
        item = mask_stack.active(layer)
        if item:
            effect_ui.controls(p,context,mat,layer,item,top)
            return
    painting = targets.session(context,mat) and context.mode=="PAINT_TEXTURE" and tools.mode(context)
    title = ("Quick mask" if context.scene.spp_paint.quick else "Path" if path_layers.selected(mat) else ROLES.get(target) or
             ("Folder" if layer.folder else "Decal" if layer.stamp else
              "Paint" if layer.paint else "Fill"))
    prop = "MASK" if mask else "LAYER"
    p.text(15,top+22,title,INK,15,w*.41)
    if w>240:
        p.button((w-157,top+8,27,27),("EDIT","UP"),"Move layer up","up",size=16)
        p.button((w-130,top+8,27,27),("EDIT","DOWN"),"Move layer down","down",size=16)
        p.button((w-101,top+8,27,27),("POP","NAME"),"Rename layer","pen",size=15)
    p.button((w-70,top+8,55,27),("POP",prop),"All "+prop.lower()+" settings",label="More",bg=RAISED)
    y = top+47
    pad, col = 15, (w-38)/2
    bar(p,pad,y,w-30,"Layer opacity",layer.opacity,"opacity")
    y += 36
    if h < 112:
        return
    if path_layers.selected(mat) and target!="EFFECT":
        path_ui.edit_button(p,y,w)
        y += 35
    if (target=="MASK" and not context.scene.spp_paint.quick and
            pattern_panel.controls(p,context,mat,layer,layer,y,top+h)):
        return
    if mask or target in {"CHANNEL","STROKES"} or context.scene.spp_paint.quick:
        ink(p,context,y,painting)
        y += 39
        if mask and top+h-y > 30:
            cell = (w-42)/3
            for i,(key,name,active) in enumerate((("spp_preview","Solo",mat.spp_preview),
                                                   ("invert","Invert",layer.invert),
                                                   ("use_mask","Enabled",layer.use_mask))):
                p.button((pad+i*(cell+6),y,cell,27),("TOGGLE",key),name+" mask",label=name,active=active,bg=RAISED)
            y += 37
        if top+h-y > 33:
            if mask:
                if mask_history.find_source(layer):
                    p.button((pad,y,col,28),("FX","UNPACK"),"Separate original mask steps and retain a hidden backup",
                             "layers","Unpack mask",bg=RAISED)
                else:
                    p.button((pad,y,col,28),("POP","FX_ADD"),"Generators, effects and mask links",
                             "plus","Add effect",bg=RAISED)
                p.button((pad+col+8,y,col,28),("MENU","mask"),"Mask actions","mask","Mask",bg=RAISED)
            else:
                if target=="STROKES" and painting and brush_panel.eligible(context) and w>=241:
                    p.button((pad,y,col,29),("BR_INK","OPEN"),"Set the next stroke’s material",
                             "sphere","Material",bg=RAISED)
                    p.button((pad+col+8,y,col,29),("POP","LAYER"),"Change the current layer",
                             "layers","Channels",bg=RAISED)
                else:
                    p.button((pad,y,w-30,29),("POP","LAYER"),"Edit the channels painted together",
                             "layers","Material channels",bg=RAISED)
        return
    if layer.folder:
        p.button((pad,y,w-30,29),("POP","LAYER"),"Lighting and saved detail","sphere","Folder properties",bg=RAISED)
        if top+h-y>74:
            p.button((pad,y+38,w-30,29),("MENU","mask"),"Choose mask operation","mask","Mask options",bg=RAISED)
        return
    if layer.stamp and layer.source in {"DECAL","LUMA","ALPHA","UV_DECAL"}:
        space = "in the UV view" if layer.source=="UV_DECAL" else "on the model"
        p.button((pad,y,w-30,29),"REPOSITION","Move "+space+". Keep the old pixels in a hidden layer",
                 "project","Reposition as copy",bg=RAISED)
        if top+h-y>70:
            p.button((pad,y+38,col,28),("TARGET",mat.spp_index,"CONTENT"),"Paint over this placement",
                     "brush","Paint",bg=RAISED)
            p.button((pad+col+8,y+38,col,28),("MENU","mask"),"Mask options","mask","Mask",bg=RAISED)
        if top+h-y>106:
            p.button((pad,y+75,w-30,28),("POP","LAYER"),"Adjust the projector box",
                     "adjust","Placement settings",bg=RAISED)
        return
    if layer.fill_image and "spp_vector_settings" in layer.fill_image and layer.fill_settings:
        p.button((pad,y,w-30,29),("VECTOR_EDIT",),"Choose the artboard, crop or individual paths",
                 "adjust","Edit vector artwork",bg=RAISED)
        y += 37
        if top+h-y<32:
            return
    if layer.paint and painting:
        swatch_button(p,(pad,y,col-38,27),("POP","COLOR"),brush_chip(context),"Brush color")
        p.button((pad+col-34,y,32,27),("TOOL","INVERT"),"Swap colors    X","swap")
        p.button((pad+col+8,y,col,27),("POP","BRUSH"),"Edit brush and stencil","adjust","Brush",bg=RAISED)
        y += 36
        if top+h-y > 34:
            p.button((pad,y,col,27),("TOOL","LAZY"),"Stabilize the stroke    D",label="Stabilizer",bg=RAISED,
                     active=context.tool_settings.image_paint.brush.use_smooth_stroke)
            p.button((pad+col+8,y,col,27),("TOOL","MIRROR"),symmetry.tip(context),"mirror","Mirror "+symmetry.label(context),bg=RAISED,
                     active=bool(symmetry.active(context)))
            y += 36
        if top+h-y > 33:
            if brush_panel.eligible(context) and w>=241:
                p.button((pad,y,col,28),("BR_INK","OPEN"),"Choose the material for new strokes",
                         "sphere","Material",bg=RAISED)
                p.button((pad+col+8,y,col,28),("POP","LAYER"),"Channel controls and layer adjustments",
                         "layers","Channels",bg=RAISED)
            else:
                p.button((pad,y,w-30,28),("POP","LAYER"),"Channel controls and layer adjustments",
                         "layers","Channels",bg=RAISED)
        return
    if layer.use_color and not layer.paint:
        if layer.color_link:
            from . import color_links
            label = color_links.source(layer).name
            p.button((pad,y,col,26),("LINK","GO"),"Select source   •   Right-click to make independent","link",label,fg=ACCENT,text_size=12)
            tip = "Edit all fills linked to "+label
        else:
            from . import color_links
            if color_links.choices(mat,layer):
                p.button((pad,y,col,26),("LINK","LINK"),"Link to a solid fill below","link","Base color",fg=MUTED,text_size=12)
                tip = "Change color or link to another fill"
            else:
                p.text(pad,y+13,"Base color",MUTED,12,col-12)
                tip = "Change color"
        swatch_button(p,(pad+col+8,y,col,26),("POP","BASE"),srgb(layer.color),tip)
    else:
        p.button((pad,y,w-30,27),("POP","LAYER"),"Enable or paint a channel","layers","Edit channels",bg=RAISED)
    y += 35
    if top+h-y > 35:
        for j,(key,name) in enumerate((("rough","Roughness"),("metal","Metallic"))):
            x = pad+j*(col+8)
            on = getattr(layer,"use_"+key)
            if on and not getattr(layer,"map_"+key):
                bar(p,x,y,col,name,getattr(layer,key),key)
            else:
                p.button((x,y,col,28),("POP","LAYER") if on else ("TOGGLE","use_"+key),
                         "Edit channel" if on else "Enable "+name,"image" if on else "plus",name,bg=RAISED,size=14)
        y += 36
    if top+h-y > 33:
        if layer.finish_detail and layer.finish in finishes.FINISHES:
            bar(p,pad,y,col,"Scale",layer.finish_density,"finish_density","x",layer.finish_density/6)
            p.button((pad+col+8,y,col,28),("POP","SURFACE"),"Change mapping and surface detail",
                     "adjust",finishes.FINISHES[layer.finish].label,bg=RAISED)
        else:
            p.button((pad,y,col,28),("MENU","mask"),"Mask actions","mask","Mask",bg=RAISED)
            p.button((pad+col+8,y,col,28),("POP","LAYER"),"All channels and effects",
                     "layers","Channels",bg=RAISED)


def dock(p, context, state):
    w,h = p.w,p.h
    p.hit((0,0,w,h))
    p.rect(0,0,w,h,BG)
    if w < 180 or h < 290:
        p.button((5,8,w-10,30),("MENU","project"),"Painter project menu","layers","Painter",bg=PANEL)
        p.text(11,58,"Widen the panel",MUTED,12,w-20)
        return
    project_row(p, context)
    obj = context.active_object
    mesh = obj and obj.type == "MESH"
    y = texture_sets(p,context,state,obj) if mesh and obj.material_slots and h>420 else 50
    mat = studio.material(context)
    if not mat:
        p.text(19,y+35,"Start painting",INK,18,w-36)
        p.text(19,y+67,"Open a project or select a UV mesh.",MUTED,13,w-36)
        p.button((18,y+94,w-36,36),"OPEN","Work from an .spp copy","open","Open .spp",accent=True)
        if mesh:
            if not obj.data.uv_layers.active or obj.active_material_index in obj.get("_spp_bad_uv",()):
                p.button((18,y+142,w-36,36),("REPAIR",obj.active_material_index),
                         "Use another map or unwrap this set for painting","grid","Prepare paint UVs",bg=RAISED)
            else:
                p.button((18,y+142,w-36,36),"NEW","Assign a new material to the active slot",
                         "brush","Paint selected mesh",bg=RAISED)
            if h-y > 240:
                p.button((18,y+192,w-36,30),("POP","MAPS"),"Assign an imported set to this slot",
                         "layers","Use existing set",bg=PANEL)
        return
    layer = graph.selected(mat)
    from . import color_links
    top = color_links.tray(p,state,mat,stack_header(p,context,mat,layer,y))
    footer = h-40
    maximum = 245 if (h>=716 and pattern_edit.config(pattern_edit.owner(mat)) and
                      not context.scene.spp_paint.quick and not region_tool.active(context)) else 209
    if s:=geometry_ui.active(context):
        maximum = min(340,max(180,88+27*len(s.names)))
    controls_h = min(maximum, max(0, footer-top-95))
    if controls_h < 87:
        controls_h = 0
    elif controls_h > 127 and h>640:
        controls_h = min(maximum,footer-top-127)
    bottom = footer-controls_h
    layers(p,context,state,mat,top,bottom)
    if controls_h:
        controls(p,context,mat,layer,bottom)
    p.rect(0,footer,w,40,PANEL)
    p.rect(0,footer,w,1,LINE)
    if pattern_edit._current and pattern_edit._current.mat==mat:
        size = pattern_edit._current.preview_size
        p.icon("magic",24,footer+20,ACCENT,17)
        p.text(42,footer+20,f"Preview {size} px    •    Esc to cancel",ACCENT,12,w-54)
        return
    if "fx_drag" in state and layer:
        _,index,after = state["fx_drag"]
        if 0<=index<len(layer.masks):
            p.icon("layers",24,footer+20,ACCENT,17)
            p.text(42,footer+20,("Below" if after else "Above")+"   ·   "+layer.masks[index].name,ACCENT,12,w-54)
        return
    if "drag" in state:
        source,target,zone,why = state["drag"]
        verb = {"BEFORE":"Above", "AFTER":"Below", "INSIDE":"Inside", "MASK":"Copy mask"}.get(zone,"")
        label = why or f"{verb}  ·  {mat.spp_layers[target].name}"
        p.icon("layers",24,footer+20,ALERT if why else ACCENT,17)
        p.text(42,footer+20,label,ALERT if why else ACCENT,12,w-54)
        return
    cell = (w-18)/3
    for j,(key,label,icon) in enumerate((("SOURCE","Source","layers"),("MAPS","Maps","box"),("VIEW","View","adjust"))):
        p.button((9+j*cell,footer+6,cell-2,27),("POP",key),label+" settings",icon,label,size=15)


def brush_header(p,context,x):
    """Keep the most useful actions on narrow shelves. Right-click Brushes to search."""
    wm = context.window_manager
    active = wm.spp_brush_category!="ALL" or bool(wm.spp_brush_search.strip())
    actions = [(("PRESET_IMPORT",),"Import Painter tool presets (.sppr)","open","Import",90)]
    if brush_panel.eligible(context):
        actions.append((("BR_OP","SAVE"),"Save your tip and stroke settings","save","Save brush",108))
    actions.append((("LETTERING","BRUSH"),"Make a text brush","type","Text",73))
    actions.append((("POP","BRUSH"),"More brush controls","adjust","Settings",96))
    cursor = p.w-14
    room = cursor-x
    if room<37:
        return
    search = room>=82 or active
    remaining = room-(42 if search else 0)
    detailed = remaining>=sum(a[-1]+8 for a in actions)
    for action,tip,icon,label,width in actions:
        width = width if detailed else 33
        if remaining<width:
            break
        cursor -= width
        p.button((cursor,6,width,29),action,tip,icon,label if detailed else "",bg=RAISED,size=15)
        cursor -= 8
        remaining -= width+8
    if not search:
        return
    title = wm.spp_brush_search or {"ALL":"All brushes","SAVED":"Saved",
        "IMPORTED":"Imported","STARTER":"Built-in","PHYSICS":"Particles"}[wm.spp_brush_category]
    width = min(190,cursor-x-3)
    if active and width>=126:
        cursor -= 28
        p.button((cursor,6,27,29),("BRUSH_CLEAR",),"Show all brushes","close",size=14)
        width -= 28
    if width>=85:
        select(p,cursor-width,6,width,("BRUSH_FILTER",),title,"Find a brush","search",active,29)
    elif width>=30:
        p.button((cursor-31,6,31,29),("BRUSH_FILTER",),"Find a brush","search",active=active,bg=FIELD)


def shelf(p, context, state):
    from . import asset_search, favorites, palette
    w,h = p.w,p.h
    p.hit((0,0,w,h))
    p.rect(0,0,w,h,BG)
    tab = state.get("tab","SURFACE")
    if w < 228 or h < 75:
        p.button((8,8,w-16,28),("POP","ASSETS"),"Open the asset shelf","grid","Assets",bg=PANEL)
        return
    p.rect(0,0,w,41,PANEL)
    find = state.get("finder")
    entries,pinned = palette.browse(context,state,tab)
    if find:
        asset_search.header(p,find,len(entries))
        if not entries:
            asset_search.empty(p,find)
            return
    else:
        shelf_header(p,context,state,tab)
        if not entries:
            empty_shelf(p,context,state,tab)
            return
    available = h-41
    min_w = max(82,min(110,available*.76))
    can_scroll = len(entries)*min_w > w-26
    side = 37 if can_scroll else 12
    n = max(1,int((w-side*2)/min_w))
    n = min(len(entries),n)
    spacing = min(150,(w-side*2)/n)
    key = asset_search.KEY if find else "shelf_"+tab
    selected = min(find["index"],len(entries)-1) if find and find.get("focus") else None
    start,items = window(state,key,entries,n,selected,selected)
    p.scroll((0,39,w,h-39),key,start,len(entries),n)
    yy = 41+available*.5
    if can_scroll:
        for x,d,name,on in ((6,-1,"left",start>0),(w-33,1,"right",start+n<len(entries))):
            p.button((x,yy-16,27,32),("PAGE",key,d*n,len(entries)-n),"Page through assets",name,
                     fg=INK if on else SUBTLE)
    card = min(152,available-18)
    show_name = card >= 64
    y = yy-card*.5
    size = min(spacing-18,card-(25 if show_name else 6))
    for i,(name,preview,action,active,tip) in enumerate(items):
        x = side+i*spacing
        center = x+spacing*.5
        box = (x+3,y,spacing-6,card)
        if find:
            tab = favorites.shelf(action)
        instruction = "Drag onto model or UVs" if tab=="IMAGE" else "Drag onto model, set or layer"
        if tab=="SURFACE":
            instruction = ("Drag to add a folder   •   Ctrl to paint its mask" if preview and preview[0]=="layers"
                           else "Drag to apply   •   Ctrl for a masked fill")
        elif tab=="MASK":
            instruction = "Drag to merge   •   Ctrl to replace   •   Right-click for options"
        hover = p.hit(box,action,tip+"    •    "+instruction)
        star = ("FAVORITE",*action)
        over_star = p.hover and p.hover.action==star
        hover = hover or over_star
        choice = i+start==selected
        if choice or active or hover:
            p.rect(*box,ACCENT if active or choice else LINE,7)
        p.rect(x+4,y+1,spacing-8,card-2,ACTIVE if active else HOVER if hover else PANEL,6)
        if size>=10:
            bottom = y+(.5*(card-size-(18 if show_name else 0)))
            if preview:
                p.image(preview,center-size*.5,bottom,size,size)
            else:
                p.icon("image",center,bottom+size*.5,MUTED,25)
        if find and find["group"]=="ALL" and size>35:
            p.rect(x+7,y+5,20,18,PANEL,5)
            p.icon(asset_search.ICONS[tab],x+17,y+14,ACCENT if active or choice else INK,14)
        elif preview and preview[0]=="layers" and size>35:
            p.rect(x+7,y+5,20,18,PANEL,5)
            p.icon("layers",x+17,y+14,ACCENT if active else INK,14)
        saved = action in pinned
        if card>=28 and (saved or hover):
            sx = x+spacing-28
            over = p.hit((sx,y+1,25,24),star,"Remove from favorites" if saved else "Add to favorites")
            p.rect(sx+2,y+3,21,20,HOVER if over else PANEL,5)
            p.icon("favorite",sx+12.5,y+13,INK if over else rgb("ffd488") if saved else MUTED,15)
        if show_name:
            p.text(center,y+card-13,name,INK if hover else ACCENT if active else MUTED,12,spacing-11,"CENTER")


def shelf_header(p,context,state,tab):
    from . import favorites
    w = p.w
    wm = context.window_manager
    focus = favorites.view(state,tab)
    p.button((6,6,29,29),("FIND","EDIT"),"Search all assets    •    Ctrl F    •    Right-click for saved searches","search",size=16)
    x = 37
    compact = w<455
    for mode,icon,title in (("FAVORITES","favorite","Favorites"),("RECENT","recent","Recently used")):
        if compact and mode=="RECENT":
            continue
        if compact and focus=="RECENT":
            icon = "recent"
            mode = "RECENT"
        tip = "Show all assets" if focus==mode else "Show "+title.lower()
        if compact:
            tip += "    •    Right-click for recently used"
        p.button((x,6,29,29),("SHELF_VIEW",mode),tip,icon,active=focus==mode,size=16)
        x += 31
    p.rect(x+3,11,1,19,LINE)
    x += 8
    x0 = x
    for key,title in SHELVES:
        tw = min(91,(w-x0-6)/len(SHELVES))
        active = tab == key
        hover = p.hit((x,1,tw,40),("TAB",key),title)
        if active:
            p.rect(x+8,39,tw-16,2,ACCENT,1)
        if tw<56:
            symbol = {"SURFACE":"fill","BRUSH":"brush","MASK":"mask","STENCIL":"stencil","IMAGE":"image"}[key]
            p.icon(symbol,x+tw*.5,20,ACCENT if active else INK if hover else MUTED,17)
        else:
            p.text(x+tw*.5,20,title,ACCENT if active else INK if hover else MUTED,13 if tw>73 else 11,tw-5,"CENTER")
        x += tw
    mode = wm.spp_finish_mode
    if tab == "SURFACE":
        grouped = wm.spp_finish_category=="SMART" and not wm.spp_finish_search
        if w-x > 208:
            segments(p,w-205,6,191,MODES[:2] if grouped else MODES,mode,"MODE",29)
        if w-x > 382:
            select(p,w-367,7,151,("POP","FILTER"),wm.spp_finish_search or
                   {"ALL":"All materials","FABRIC":"Fabric","SKIN":"Leather","TECH":"Hard","LOCAL":"Imported","SMART":"Smart materials"}[wm.spp_finish_category],
                   "Filter materials","search",height=27)
        space = w-x-(375 if w-x>382 else 212 if w-x>208 else 12)
        if space>36:
            smart = space>74
            wide = space>196
            if smart:
                p.button((x+6,6,94 if wide else 30,29),("SMART_SHELF",),
                         "All materials" if grouped else "Show smart materials","layers",
                         "Smart" if wide else "",active=grouped,bg=RAISED)
                x += 100 if wide else 36
            p.button((x+6,6,84 if wide else 30,29),("PRESET_IMPORT",),
                     "Import smart materials (.spsm) and tools (.sppr)","open","Import" if wide else "",bg=RAISED)
    elif tab=="MASK":
        from . import smart_ui
        smart_ui.header(p,context,x)
    elif tab=="BRUSH":
        brush_header(p,context,x)
    elif tab != "BRUSH" and w-x > 116:
        p.button((w-124,6,107,29),("LOAD",tab),"Import an image, SVG or PDF-compatible AI artwork","open","Import",bg=RAISED)
    if tab == "IMAGE" and w-x > 615:
        p.text(x+12,20,"Drag a decal to the model or UVs",MUTED,12,w-x-350)
    if tab in {"IMAGE","STENCIL"} and w-x>327:
        p.button((w-325,6,71,29),("LETTERING",tab),"Create lettering","type","Text",bg=RAISED,size=15)
    if tab not in {"SURFACE","MASK","BRUSH"} and w-x > 250:
        p.button((w-245,6,111,29),("POP","STAMPS" if tab!="BRUSH" else "BRUSH"),
                 "More asset controls","adjust","Settings",bg=RAISED)


def empty_shelf(p,context,state,tab):
    from . import favorites
    w = p.w
    h = p.h
    focus = favorites.view(state,tab)
    if focus:
        label = "No favorites here" if focus=="FAVORITES" else "Nothing used here yet"
        p.text(19,41+(h-41)/2,label,MUTED,12,w-140)
        p.button((w-110,41+(h-41)/2-13,94,26),("SHELF_VIEW",focus),
                 "Return to the shelf","grid","Show all",bg=RAISED)
        return
    if tab=="MASK":
        p.text(21,66,"No matching masks",MUTED,13,w-36)
        p.button((18,84,min(w*.45,128),26),("MASK_CLEAR",),"Show all masks",label="All masks",bg=RAISED)
        p.button((min(w*.45,128)+28,84,min(w*.4,132),26),("SMART_IMPORT",),"Import .spmsk or .sbmask",
                 "open","Import",bg=RAISED)
        return
    if tab=="BRUSH":
        p.text(21,66,"No matching brushes",MUTED,13,w-36)
        p.button((18,84,min(w*.45,128),26),("BRUSH_CLEAR",),"Show all brushes",label="All brushes",bg=RAISED)
        p.button((min(w*.45,128)+28,84,min(w*.4,132),26),("PRESET_IMPORT",),"Import Painter brushes",
                 "open","Import",bg=RAISED)
        return
    p.text(21,77,"No matching assets",MUTED,13,w-36)
    p.button((18,93,min(w-36,180),26),("POP","FILTER") if tab=="SURFACE" else ("LOAD",tab),
             "Asset options",label="Filter" if tab=="SURFACE" else "Import image",bg=RAISED)
    return


def swatch(tag,data):
    if tag=="ink_ball":
        from . import ink_panel
        return ink_panel.swatch(data)
    from . import palette
    return palette.preview(tag,data)


def render(p, context, state, kind):
    if kind == deck.DOCK:
        dock(p, context, state)
    elif kind == deck.SHELF:
        if state.get("path"):
            path_ui.shelf(p,context,state["path"])
        else:
            shelf(p, context, state)
    else:
        canvas(p, context, state)
