"""Inline mask controls for the dedicated layer dock."""
from functools import lru_cache
import json
from math import log2

import bpy
from bpy.props import FloatProperty, EnumProperty

from . import anchors, deck, folders, graph, mask_history, mask_stack, stack_tools, targets, tools
from . import pattern_edit, pattern_panel
from .drawkit import (ACCENT, ACTIVE, ALERT, BG, FIELD, HOVER, INK, LINE, MUTED, PANEL,
                      RAISED, SUBTLE, fade, raw_chip, rgb)


ICONS = {"Color ID":"sample", "Levels":"levels", "Fill":"fill", "Paint":"brush", "Pattern":"magic", "Link":"link"}
SHADOW = rgb("08090c")
GRADIENT = tuple((i/47,)*3+(1.,) for i in range(48))


def rows(mat):
    """One scroll sequence for layers, effect tools and steps, ordered as drawn."""
    result = []
    for i,on in enumerate(folders.visibility(mat.spp_layers)):
        if not on:
            continue
        result.append(i)
        if mat.spp_index==i and mat.spp_target in {"MASK","EFFECT"}:
            layer = mat.spp_layers[i]
            if layer.mask:
                result.append((i,-1))
                result.extend((i,j) for j in reversed(range(len(layer.masks))))
    return result


def owner(entry):
    return entry if isinstance(entry,int) else entry[0]


def focus(mat,entries,capacity):
    idx = mat.spp_index
    layer = graph.selected(mat)
    title = entries.index(idx) if idx in entries else 0
    key = (mat.session_uid,idx,len(entries),mat.spp_target,capacity)
    if (layer and layer.folder and not layer.folded and layer.get("spp_material_token") and
            mat.spp_target=="CONTENT" and idx in entries):
        # Frame the selected folder with its contents, even near the bottom
        # of a long stack. Manual scrolling continues until selection changes.
        stop = folders.end(mat.spp_layers,idx)
        last = next((j for j in range(title+1,len(entries)) if owner(entries[j])>=stop),len(entries))-1
        return min(last,title+max(0,capacity-1)),key
    if (idx,-1) in entries and len(layer.masks)+2<=capacity:
        # Keep the whole short chain on screen as new steps are added at the top.
        return title+1+len(layer.masks),key
    if mat.spp_target=="EFFECT" and layer and (idx,layer.mask_index) in entries:
        return entries.index((idx,layer.mask_index)),key+(layer.mask_index,)
    if (idx,-1) in entries and capacity>=2:
        # Make room for the add buttons and at least one effect on a mask click.
        return title+1+int(bool(layer.masks) and capacity>=3),key
    return title,key


def strip(p,layer,y,step):
    mid = y+(step-2)*.5
    n = len(layer.masks)
    icons = [(("FX","PAINT"),"Add paint over this mask","brush"),
             (("FX","FILL"),"Add a live grayscale fill","fill"),
             (("FX","LEVELS"),"Add Levels to the mask","levels"),
             (("PATTERN","BORDER"),"Add a generator or texture filter","magic"),
             (("ID","ADD"),"Add color selection","sample"),
             (("POP","FX_ADD"),"Mask effects, filters and links","more")]
    if p.w<293:
        icons.pop(3)
    if p.w<248:
        icons.pop(3)
    cell = min(32.,(p.w-94)/len(icons))
    start = p.w-15-cell*len(icons)
    p.rect(33,y,p.w-44,step-2,PANEL,5)
    p.button((36,mid-14,start-38,28),("POP","FX_ADD"),"Add a mask effect",
             label=("Effects   "+str(n) if n else "Add effect") if p.w>239 else "Effects",
             fg=MUTED,text_size=12)
    for i,(action,tip,icon) in enumerate(icons):
        p.button((start+i*cell,mid-14,cell-1,28),action,tip,icon,size=16)


def swatch(p,item,x,mid,on,live):
    image = pattern_edit.preview(item,item.image)
    p.rect(x,mid-12,24,24,ACCENT if on else LINE,4)
    p.rect(x+1.5,mid-10.5,21,21,BG,3)
    if item.solid:
        p.rect(x+3,mid-9,18,18,(item.value,)*3+(1.,),2)
    elif image:
        p.rect(x+3,mid-9,18,18,SHADOW,2)
        p.image(raw_chip(image),x+3,mid-9,18,18)
        if image==live and live.has_data and live.source in {"GENERATED","FILE"}:
            p.canvas(live,"mask",x+3,mid-9,18)
    else:
        p.icon(ICONS[mask_stack.kind(item)],x+12,mid,ACCENT if on else MUTED,16)
    if item.invert:
        p.dot(x+22,mid+8,4.7,BG)
        p.dot(x+22,mid+8,3.2,ACCENT)


def row(p,mat,state,idx,j,y,step,live):
    layer = mat.spp_layers[idx]
    mid = y+(step-2)*.5
    p.rect(23,y-3,1,(step-2)*.5+3 if j==0 else step+1,LINE)
    p.rect(23,mid,8,1,LINE)
    if j<0:
        strip(p,layer,y,step)
        return
    item = layer.masks[j]
    w = p.w
    source,target,after = state.get("fx_drag",(-1,-1,False))
    selected = mat.spp_target=="EFFECT" and layer.mask_index==j
    hint = item.name+"   •   Drag to move, double-click to rename"
    hover = p.hit((33,y,w-44,step-2),("EFFECT",j),hint)
    carry = state.get("carry")
    if carry and carry.dest and carry.dest.mat==mat and carry.dest.effect==j:
        p.rect(33,y,w-44,step-2,ACCENT,5)
        p.rect(35,y+2,w-48,step-6,ACTIVE,3)
    elif selected or j==source or hover:
        p.rect(33,y,w-44,step-2,HOVER if hover and not selected else ACTIVE,5)
    if selected:
        p.rect(33,y+6,2,step-14,ACCENT,1)
    if j==target:
        line = y-1+(step if after else 0)
        p.dot(36,line,3.4,ACCENT)
        p.rect(36,line-1,w-48,2,ACCENT)
    eye = "eye" if item.visible else "hidden"
    p.button((37,mid-13,24,26),("FX","VISIBLE",j),"Toggle this effect",eye,
             fg=MUTED if item.visible else SUBTLE,size=15)
    swatch(p,item,66,mid,selected,live)
    right = w-18
    if w>=215:
        hovered = p.hit((w-62,mid-12,48,24),("SLIDE","fx_opacity",j),"Effect opacity    Drag to change")
        if hovered:
            p.rect(w-62,mid-12,48,24,HOVER,4)
        p.text(right,mid,f"{item.opacity:.0%}",MUTED if item.visible else SUBTLE,11,45,"RIGHT")
        right -= 53
    if w>=320:
        label = blend_name(item)
        p.text(right,mid,label,MUTED if selected else SUBTLE,11,74,"RIGHT")
        right -= 80
    p.text(99,mid,item.name or mask_stack.kind(item),INK if item.visible else SUBTLE,13,right-99)


def blend_name(item):
    mode = item.bl_rna.properties["blend"].enum_items.get(item.blend)
    return mode.name if mode else "Blend"


def ramp_positions(item,line):
    if line=="INPUT":
        midpoint = item.black+(.5**item.gamma)*(item.white-item.black)
        return (("black",item.black),("white",item.white),("gamma",midpoint))
    return (("floor",item.floor),("ceiling",item.ceiling))


def ramp_value(item,prop,fraction):
    f = max(0.,min(1.,fraction))
    if prop=="gamma":
        t = (f-item.black)/max(.00001,item.white-item.black)
        return max(.01,min(20.,-log2(max(.000001,t))))
    if prop=="black":
        return max(0.,min(item.white-.0001,f))
    if prop=="white":
        return min(1.,max(item.black+.0001,f))
    return f


def ramp(p,item,line,y):
    w = p.w-34
    values = ramp_positions(item,line)
    text = "Input" if line=="INPUT" else "Output"
    numbers = f"{values[0][1]:.2f}     {values[1][1]:.2f}"
    if line=="INPUT":
        numbers = f"{item.black:.2f}     γ {item.gamma:.2f}     {item.white:.2f}"
    p.hit((13,y,w+8,16),("POP","FX_VALUES"),"Enter precise levels")
    p.text(15,y+7,text,MUTED,12,w-140)
    p.text(p.w-15,y+7,numbers,INK,11,w-30,"RIGHT")
    x = 17
    mid = y+29
    hover = p.hit((x-5,mid-11,w+10,22),("RAMP",line),"Drag a handle   •   Shift for precision   •   Right-click for values")
    p.rect(x-1,mid-4,w+2,8,LINE,3)
    for i,c in enumerate(GRADIENT):
        p.rect(x+i*w/len(GRADIENT),mid-3,w/len(GRADIENT)+.35,6,c)
    for (_,f),color in zip(values,(SHADOW,INK,SUBTLE)):
        at = x+w*f
        p.dot(at,mid,7,FIELD)
        p.dot(at,mid,5.8,ACCENT if hover else MUTED)
        p.dot(at,mid,4.5,color)


class SPP_OT_ramp(bpy.types.Operator):
    bl_idname = "spp.ramp"
    bl_label = "Adjust Mask Levels"
    bl_options = {"UNDO","INTERNAL","BLOCKING"}
    line: EnumProperty(items=[("INPUT","Input",""),("OUTPUT","Output","")],options={"SKIP_SAVE"})
    left: FloatProperty(options={"SKIP_SAVE"})
    width: FloatProperty(min=1.,options={"SKIP_SAVE"})

    def owner(self,ctx):
        from . import studio
        mat = studio.material(ctx)
        return mask_stack.active(graph.selected(mat)) if mat and mat.spp_target=="EFFECT" else None

    def invoke(self,ctx,event):
        from . import interface
        item = self.owner(ctx)
        if not item or not item.live:
            return {"CANCELLED"}
        self.identity = interface.subject(ctx)
        x = (event.mouse_region_x-self.left)/self.width
        self.prop,self.base = min(ramp_positions(item,self.line),key=lambda pair:abs(pair[1]-x))
        self.original = getattr(item,self.prop)
        self.fraction = self.base
        self.origin = event.mouse_x
        self.precise = event.shift
        if not self.precise and abs(x-self.base)*self.width>7*ctx.preferences.system.ui_scale:
            self.base = self.fraction = x
            setattr(item,self.prop,ramp_value(item,self.prop,x))
            deck.refresh(ctx)
        ctx.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def modal(self,ctx,event):
        from . import interface
        if interface.subject(ctx)!=self.identity:
            return {"CANCELLED"}
        item = self.owner(ctx)
        if not item:
            return {"CANCELLED"}
        if event.type in {"RIGHTMOUSE","ESC","WINDOW_DEACTIVATE"}:
            setattr(item,self.prop,self.original)
            deck.refresh(ctx)
            return {"CANCELLED"}
        if event.type=="LEFTMOUSE" and event.value=="RELEASE":
            return {"FINISHED"}
        if event.type=="MOUSEMOVE":
            if self.precise!=event.shift:
                self.base,self.origin,self.precise = self.fraction,event.mouse_x,event.shift
            self.fraction = self.base+(event.mouse_x-self.origin)/self.width*(.1 if self.precise else 1.)
            setattr(item,self.prop,ramp_value(item,self.prop,self.fraction))
            deck.refresh(ctx)
        return {"RUNNING_MODAL"}


def controls(p,ctx,mat,layer,item,top):
    from . import interface
    w,h = p.w,p.h-top-40
    title = mask_stack.kind(item)
    y = top+7
    p.icon(ICONS[title],24,y+14,ACCENT,17)
    buttons = [(("FX","UP"),"Move up    Alt ↑","up"),
               (("FX","DOWN"),"Move down    Alt ↓","down"),
               (("FX","DUPLICATE"),"Duplicate effect    Ctrl D","duplicate"),
               (("FX","DELETE"),"Delete this effect","trash"),
               (("POP","FX_VALUES"),"Effect settings","more")]
    if w<279:
        buttons = buttons[2:]
    if w<216:
        buttons = buttons[-1:]
    x = w-12-28*len(buttons)
    p.text(41,y+14,pattern_panel.title(item) or title,INK,15,x-43)
    for j,(action,tip,icon) in enumerate(buttons):
        if (icon=="up" and layer.mask_index==len(layer.masks)-1) or (icon=="down" and not layer.mask_index):
            p.icon(icon,x+j*28+13,y+14,LINE,15)
        else:
            p.button((x+j*28,y,27,28),action,tip,icon,size=15)
    y = top+42
    col = (w-37)/2
    interface.select(p,15,y,col,("POP","FX_BLEND"),blend_name(item),"How this step combines with the mask below")
    interface.bar(p,22+col,y,col,"Opacity",item.opacity,"fx_opacity")
    if h<112:
        return
    y += 36
    if item.id_image:
        from . import id_ui
        id_ui.controls(p,item,y,top+h)
        return
    if item.recipe and pattern_panel.controls(p,ctx,mat,layer,item,y,top+h):
        return
    if item.live and h>=201:
        ramp(p,item,"INPUT",y)
        ramp(p,item,"OUTPUT",y+44)
        y += 89
    elif item.solid:
        value = item.value
        p.rect(15,y,27,27,LINE,5)
        p.rect(16,y+1,25,25,(value,)*3+(1.,),4)
        interface.bar(p,49,y,w-64,"Grayscale",value,"fx_value")
        y += 36
    elif item.anchor:
        try:
            label = anchors.resolve(mat,item.anchor)[1].name
            p.button((15,y,w-30,27),("FX","GO"),"Go to linked mask","link",label,bg=RAISED)
        except ValueError:
            p.text(15,y+14,"Source missing",ALERT,12,w-30)
        y += 36
    elif item.image:
        paint = targets.session(ctx,mat) and ctx.mode=="PAINT_TEXTURE" and tools.mode(ctx)
        interface.ink(p,ctx,y,paint)
        y += 36
    if top+h-y >= 30:
        cell = (w-42)/3
        actions = [(("TOGGLE","spp_preview"),"Solo",mat.spp_preview,"View combined mask"),
                   (("FX","INVERT"),"Invert",item.invert,"Invert this step before blending"),
                   ((("FX","RESET"),"Reset",False,"Reset input, gamma and output")
                    if item.live and h>=201 else
                    (("POP","FX_VALUES"),"Levels",False,"Edit input and output values") if item.live else
                    (("FX","VISIBLE",layer.mask_index),"Visible",item.visible,"Toggle this effect"))]
        for j,(action,label,on,tip) in enumerate(actions):
            p.button((15+j*(cell+6),y,cell,27),action,tip,label=label,bg=RAISED,active=on)
        y += 36
    if top+h-y >= 30:
        if item.solid or item.anchor or item.live:
            p.button((15,y,col,27),("FX","FREEZE"),"Make this effect a paintable image","brush",
                     "Make paintable",bg=RAISED,size=15)
        elif item.recipe:
            p.button((15,y,col,27),("PATTERN","ITEM"),"Change the generated mask and keep a hidden copy",
                     "adjust","Edit pattern",bg=RAISED,size=15)
        else:
            p.button((15,y,col,27),("POP","BRUSH"),"Brush and stencil settings","brush","Brush",bg=RAISED,size=15)
        p.button((22+col,y,col,27),("FX","BASE"),"Paint underneath these effects","mask","Base mask",bg=RAISED,size=15)


def add(layout,layer):
    row = layout.row(align=True)
    for action,text,icon in (("PAINT","Paint","BRUSH_DATA"),("FILL","Fill","SHADING_SOLID"),
                              ("LEVELS","Levels","FCURVE")):
        row.operator("spp.effect",text=text,icon=icon).action = action
    row = layout.row(align=True)
    for kind,label,icon in (("BORDER","Generator","TEXTURE"),("BLUR","Filter","MODIFIER")):
        op = row.operator("spp.make_mask",text=label,icon=icon)
        op.kind = kind
        op.select_result = True
    layout.operator("spp.pick_id",text="Color selection",icon="EYEDROPPER")
    layout.operator("spp.effect",text="Invert base below effects",icon="ARROW_LEFTRIGHT").action = "BACKGROUND"
    source = mask_history.find_source(layer)
    if source:
        layout.operator("spp.effect",text="Unpack original mask",icon="PACKAGE").action = "UNPACK"
        count = len(json.loads(source[1].mask_breaks or "[]"))
        if count>sum(step[0]=="stroke" for step in json.loads(source[1].mask_plan)):
            op = layout.operator("spp.effect",text=f"Separate {count} paint actions",icon="BRUSH_DATA")
            op.action,op.individual = "UNPACK",True
    if "EFFECT" in stack_tools._clipboard:
        layout.operator("spp.effect",text="Paste effect",icon="PASTEDOWN").action = "PASTE"
    choices = [src for src in layer.id_data.spp_layers if src.mask and src!=layer]
    if choices:
        layout.operator("spp.options",text="Link another mask",icon="LINKED").section = "FX_LINK"
    layout.separator()
    layout.operator("spp.smart_save",text="Create smart mask",icon="ADD")
    layout.operator("spp.options",text="All mask settings",icon="PREFERENCES").section = "MASK"


def popup(layout,ctx,section,layer):
    mat = layer.id_data
    if section=="FX_ADD":
        add(layout,layer)
        return
    if section=="FX_LINK":
        layout.operator("spp.link_search",text="Find by layer name",icon="VIEWZOOM")
        count = 0
        for i,source in enumerate(mat.spp_layers):
            if not source.mask or source==layer:
                continue
            op = layout.operator("spp.effect",text=source.name,icon="LINKED")
            op.action,op.destination = "LINK",i
            count += 1
            if count==10:
                break
        return
    item = mask_stack.active(layer)
    if not item:
        layout.label(text="Select an effect first")
        return
    if section!="FX_BLEND":
        layout.prop(item,"name",text="")
        if section=="FX_NAME":
            return
    layout.prop(item,"blend",text="Blend")
    layout.prop(item,"opacity",slider=True,text="Opacity")
    if section=="FX_BLEND":
        return
    row = layout.row(align=True)
    row.prop(item,"visible",toggle=True)
    row.prop(item,"invert",toggle=True)
    row.prop(mat,"spp_preview",text="Solo mask",toggle=True)
    if item.live:
        for key in ("black","gamma","white","floor","ceiling"):
            layout.prop(item,key,slider=True)
        layout.operator("spp.effect",text="Reset Levels").action = "RESET"
    elif item.solid:
        layout.prop(item,"value",slider=True)
    elif item.anchor:
        layout.operator("spp.effect",text="Go to source",icon="LINKED").action = "GO"
    if item.id_image:
        from . import id_ui
        id_ui.properties(layout,item)
    if not item.image or item.id_image:
        layout.operator("spp.effect",text="Make paintable",icon="BRUSH_DATA").action = "FREEZE"
    else:
        if item.image.depth in {32,64,128}:
            layout.prop(item,"use_alpha")
        if item.recipe:
            op = layout.operator("spp.make_mask",text="Edit pattern as a copy",icon="TEXTURE")
            op.target = "ITEM"
            op.select_result = True
    row = layout.row(align=True)
    for name,label in (("COPY","Copy"),("CUT","Cut"),("DUPLICATE","Duplicate"),("DELETE","Remove")):
        row.operator("spp.effect",text=label).action = name
    row = layout.row(align=True)
    row.operator("spp.effect",text="Edit base mask",icon="MOD_MASK").action = "BASE"
    row.operator("spp.options",text="Add effect",icon="ADD").section = "FX_ADD"


# Blender retains pointers into a dynamic enum until the search popup closes.
@lru_cache(maxsize=4)
def _link_items(labels):
    return [(str(i),f"{i+1}    {name}","",i) for i,name in labels]


def sources(_,ctx):
    from . import studio
    mat = studio.material(ctx) if ctx else None
    if not mat:
        return []
    return _link_items(tuple((i,source.name) for i,source in enumerate(mat.spp_layers)
                             if source.mask and i!=mat.spp_index))


class SPP_OT_link_search(bpy.types.Operator):
    bl_idname = "spp.link_search"
    bl_label = "Find Mask to Link"
    bl_property = "source"
    bl_options = {"INTERNAL"}
    source: EnumProperty(items=sources,options={"SKIP_SAVE"})

    def invoke(self,ctx,event):
        ctx.window_manager.invoke_search_popup(self)
        return {"FINISHED"}

    def execute(self,ctx):
        return bpy.ops.spp.effect("EXEC_DEFAULT",True,action="LINK",destination=int(self.source))


CLASSES = (SPP_OT_ramp,SPP_OT_link_search)
