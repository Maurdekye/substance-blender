"""Shared base colors. A source is a solid fill, before its layer mask or blend."""
from colorsys import hls_to_rgb, hsv_to_rgb, rgb_to_hls, rgb_to_hsv

import bpy
from bpy.props import EnumProperty, IntProperty

from . import anchors, graph, project

_syncing = set()


def solid(layer):
    return (not layer.folder and layer.use_color and not layer.paint and
            not (layer.finish_tile and layer.finish_detail) and not layer.light_normals)


def encoded(x):
    return x*12.92 if x<=.0031308 else 1.055*x**(1/2.4)-.055


def linear(x):
    return x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4


def perceptive(layer):
    return layer.color_perceptive and solid(layer)


def adjusted(rgb,values,perceptive=False):
    if values is None:
        return tuple(rgb)
    hue,sat,val = values
    if perceptive:
        # Approximate the recorded perceptive filter on display-encoded swatches.
        # Preserve neutral settings exactly and interpolate toward black/white.
        if (hue,sat,val)==(.5,1.,1.):
            return tuple(rgb)
        h,l,s = rgb_to_hls(*map(encoded,rgb))
        rgb = hls_to_rgb((h+hue-.5)%1.,l,min(1.,s*sat))
        if val<=1.:
            return tuple(linear(x*val) for x in rgb)
        return tuple(linear(1-(1-x)*(2-val)) for x in rgb)
    h,s,v = rgb_to_hsv(*rgb)
    return hsv_to_rgb((h+hue-.5)%1.,min(1.,s*sat),min(1.,v*val))


def color(layer):
    return adjusted(layer.color,(layer.hue,layer.saturation,layer.value) if layer.adjust else None,
                    perceptive(layer))


def source(layer):
    if layer.color_link:
        try:
            src = anchors.resolve(layer.id_data,layer.color_link)[1]
            if not src.color_link and solid(src):
                return src
        except ValueError:
            pass
    return layer


def capture(row,record):
    """Support a direct uniform anchor and identity, single-channel references."""
    from . import effects
    actions = [a for a in project.direct_actions(record)
               if a.get("channelTypes",1)&1 and
               (a.get("enabled",True) or a.get("_class")=="DataActionFilterProcedural" and
                effects.settings(a.get("procedural") or {})[0]=="hsl_perceptive")]
    if row.folder or not actions or actions[0]["_class"]!="DataActionFill":
        return
    first = actions[0]
    chosen = [s for s in first.get("sources",()) if s.get("channelTypes",0)&1]
    if len(chosen)!=1 or chosen[0]["channelTypes"]!=1 or first.get("projection",0)!=0:
        return
    value = chosen[0]
    if value.get("opacity",1.)!=1.:
        return
    rest = actions[1:]
    if rest and rest[0]["_class"]=="DataActionFilterProcedural":
        effect,values = effects.settings(rest[0].get("procedural") or {})
        if effect!="hsl_perceptive":
            return
        if (value["_class"] in {"DataSourceUniform","DataSourceReference"}
                and (len(rest)==1 or len(rest)==2 and rest[1]["_class"]=="DataActionAnchor")
                and all(k in values for k in ("hue","saturation","luminosity"))):
            row["color_filter"] = str(rest[0]["uid"])
            if not rest[0].get("enabled",True):
                row["disabled_hsl"] = [values["hue"],2*values["saturation"],2*values["luminosity"]]
        rest = rest[1:]
    if value["_class"]=="DataSourceUniform":
        if len(rest)==1 and rest[0]["_class"]=="DataActionAnchor":
            row["color_anchor"] = str(rest[0]["uid"])
        return
    if value["_class"]!="DataSourceReference" or rest:
        return
    ref = value.get("reference") or {}
    pair = ref.get("source")
    if not pair or pair[1]!=0 or ref.get("bindings") or value.get("mode")!=2:
        return
    levels = value.get("levels") or {}
    if any(any(x!=v for x in levels.get(k,())) for k,v in
           (("inputMinimum",0.),("inputMaximum",1.),("gamma",1.),
            ("outputMinimum",0.),("outputMaximum",1.))):
        return
    row["color_reference"] = str(pair[0])


def resolve_rows(rows):
    table = {r["color_anchor"]:r for r in rows if "color_anchor" in r and "color" in r}
    for r in rows:
        src = table.get(r.get("color_reference"))
        if src is not None:
            r["color"] = list(adjusted(src["color"],src.get("hsv"),"color_filter" in src))
            r.fill = True


def bind(rows,layers):
    ids = {}
    for row,layer in zip(rows,layers):
        if "color_filter" in row:
            layer["spp_color_filter"] = row["color_filter"]
            layer.color_perceptive = True
            if "disabled_hsl" in row:
                layer.hue,layer.saturation,layer.value = row["disabled_hsl"]
                layer.adjust = False
        if "color_anchor" in row and solid(layer):
            ids[row["color_anchor"]] = anchors.key(layer)
            layer["spp_color_anchor"] = row["color_anchor"]
    for row,layer in zip(rows,layers):
        uid = row.get("color_reference")
        if uid in ids and solid(layer):
            layer.color_link = ids[uid]


def assign(layer,value):
    if max(abs(x-y) for x,y in zip(layer.color,value))<1.e-7:
        return False
    ptr = layer.as_pointer()
    _syncing.add(ptr)
    try:
        layer.color = value
    finally:
        _syncing.discard(ptr)
    return True


def changed(layer,context):
    if layer.as_pointer() in _syncing or not layer.id_data.spp_ready:
        return
    # A direct RNA edit of a consumer is an explicit local override. The
    # dedicated picker instead edits the linked source for the whole group.
    if layer.color_link:
        layer.color_link = ""
    graph.refresh(layer,context)
    propagate(layer)


def filter_changed(layer,context):
    graph.refresh(layer,context)
    if layer.id_data.spp_ready:
        propagate(layer)


def propagate(layer):
    if not layer.anchor_id or not solid(layer) or layer.color_link:
        return
    value = color(layer)
    mat = layer.id_data
    for i,other in enumerate(mat.spp_layers):
        if other.color_link==layer.anchor_id and assign(other,value):
            graph.update(mat,i,include_steps=False)


def sync(mat):
    sources = {l.anchor_id:l for l in mat.spp_layers if l.anchor_id and solid(l) and not l.color_link}
    for layer in mat.spp_layers:
        if not layer.color_link:
            continue
        src = sources.get(layer.color_link)
        if src is None or not solid(layer):
            layer.color_link = ""
        else:
            assign(layer,color(src))


def release(layer):
    if layer.anchor_id:
        for dst in layer.id_data.spp_layers:
            if dst.color_link==layer.anchor_id:
                dst.color_link = ""


def choices(mat,layer):
    if not solid(layer) or (layer.anchor_id and any(l.color_link==layer.anchor_id for l in mat.spp_layers)):
        return []
    return [(i,l) for i,l in enumerate(mat.spp_layers) if i>mat.spp_index and solid(l) and not l.color_link]


def link(mat,index):
    layer = graph.selected(mat)
    if not layer or not any(i==index for i,_ in choices(mat,layer)):
        raise ValueError("Choose an independent solid fill below this one")
    src = mat.spp_layers[index]
    layer.color_link = anchors.key(src)
    assign(layer,color(src))
    graph.update(mat,mat.spp_index,include_steps=False)


_names = []


def available(self,ctx):
    global _names
    mat = getattr(getattr(ctx,"active_object",None),"active_material",None)
    if mat is None or not getattr(mat,"spp_ready",False) or not graph.selected(mat):
        return []
    from collections import Counter
    from . import stack_tools
    items = choices(mat,graph.selected(mat))
    counts = Counter(l.name for _,l in items)
    _names = []
    for i,l in items:
        name = l.name
        if counts[name]>1:
            p = stack_tools.parent(mat.spp_layers,i)
            folder = mat.spp_layers[p].name+" / " if p>=0 else ""
            name = f"{folder}{name}  ·  {i+1}"
        _names.append((str(i),name,"Use this layer's fill color"))
    return _names


class SPP_OT_color_link(bpy.types.Operator):
    bl_idname = "spp.color_link"
    bl_label = "Link Base Color"
    bl_description = "Share a solid fill from another layer in this texture set"
    bl_options = {"UNDO","INTERNAL"}
    bl_property = "choice"
    action: EnumProperty(items=(("LINK","Link",""),("FREEZE","Make independent",""),
                                ("GO","Select source","")),options={"SKIP_SAVE"})
    index: IntProperty(default=-1,options={"SKIP_SAVE"})
    choice: EnumProperty(items=available,options={"SKIP_SAVE"})

    @classmethod
    def poll(cls,ctx):
        obj = ctx.active_object
        mat = obj.active_material if obj and obj.type=="MESH" else None
        return bool(mat and mat.spp_ready and graph.selected(mat))

    def invoke(self,ctx,event):
        if self.action=="LINK" and self.index<0:
            if not available(self,ctx):
                self.report({"INFO"},"Add an independent solid fill below this layer first")
                return {"CANCELLED"}
            # The search popup owns its own operator. This instance has no
            # modal handler and must be released when control passes to the UI.
            ctx.window_manager.invoke_search_popup(self)
            return {"INTERFACE"}
        return self.execute(ctx)

    def execute(self,ctx):
        from . import deck, targets
        mat = ctx.active_object.active_material
        layer = graph.selected(mat)
        try:
            if self.action=="LINK":
                link(mat,self.index if self.index>=0 else int(self.choice))
            elif self.action=="GO":
                i = self.index if self.index>=0 else anchors.resolve(mat,layer.color_link)[0]
                if not 0<=i<len(mat.spp_layers):
                    raise ValueError("The color source is no longer available")
                from . import stack_tools
                ancestor = stack_tools.parent(mat.spp_layers,i)
                while ancestor>=0:
                    mat.spp_layers[ancestor].folded = False
                    ancestor = stack_tools.parent(mat.spp_layers,ancestor)
                targets.select(ctx,mat,i,"CONTENT")
            else:
                layer.color_link = ""
            deck.refresh(ctx)
        except (ValueError,RuntimeError,IndexError) as exc:
            self.report({"WARNING"},str(exc))
            return {"CANCELLED"}
        return {"FINISHED"}


def field(row,layer):
    row.prop(source(layer),"color",text="")
    if solid(layer):
        op = row.operator("spp.color_link",text="",icon="LINKED" if layer.color_link else "UNLINKED")
        op.action = "FREEZE" if layer.color_link else "LINK"


def draw(layout,layer,picker):
    src = source(layer)
    if src!=layer:
        row = layout.row(align=True)
        row.operator("spp.color_link",text=src.name,icon="LINKED").action = "GO"
        row.operator("spp.color_link",text="Detach",icon="UNLINKED").action = "FREEZE"
    picker(layout,src,"color")
    if src!=layer:
        layout.label(text="Changes all linked fills")
    if choices(layer.id_data,layer):
        layout.operator("spp.color_link",text="Change source" if src!=layer else "Link to fill below",icon="LINKED")


def shared(mat):
    """Visible even with the source folder folded."""
    counts = {}
    for l in mat.spp_layers:
        if l.color_link:
            counts[l.color_link] = counts.get(l.color_link,0)+1
    if not counts:
        return []
    return [(i,l,counts[l.anchor_id]) for i,l in enumerate(mat.spp_layers) if l.anchor_id in counts]


def tray(p,state,mat,y):
    from . import interface
    from .drawkit import PANEL, LINE, ACCENT, MUTED, srgb
    if p.h-y<287 or p.w<235:
        return y
    items = shared(mat)
    if not items:
        return y
    p.rect(0,y,p.w,39,PANEL)
    p.rect(0,y+38,p.w,1,LINE)
    p.icon("link",23,y+19,MUTED,15)
    p.text(39,y+19,"Shared",MUTED,12,60)
    owner = graph.selected(mat)
    current = (owner.color_link or owner.anchor_id) if owner else ""
    focus = next((i for i,(_,l,_) in enumerate(items) if l.anchor_id==current),None)
    count = max(2,int((p.w-106)/34))
    many = len(items)>count
    if many:
        count = max(1,int((p.w-155)/34))
    x = 96
    if many:
        x += 22
    first,page = interface.window(state,"shared",items,count,focus,(mat.session_uid,current))
    p.scroll((90,y,p.w-93,37),"shared",first,len(items),count)
    if many:
        if first>0:
            p.button((90,y+6,22,26),("SWATCH","BACK"),"Previous colors","left",size=14)
        if first+count<len(items):
            p.button((p.w-33,y+6,22,26),("SWATCH","NEXT"),"More colors","right",size=14)
    width = min(54,(p.w-x-(37 if many else 15))/len(page))
    for i,l,n in page:
        if l.anchor_id==current:
            p.rect(x-2,y+5,width-2,28,ACCENT,5)
        title = l.name+"   •   "+str(n)+(" shared fill" if n==1 else " shared fills")
        interface.swatch_button(p,(x,y+7,width-6,24),("SWATCH","EDIT",i),srgb(color(l)),
                                title+"   •   Shift-click to select   •   Right-click to link")
        x += width
    return y+39


def pick(layout,mat,index,picker):
    if not 0<=index<len(mat.spp_layers):
        return
    owner = mat.spp_layers[index]
    linked = [l for l in mat.spp_layers if owner.anchor_id and l.color_link==owner.anchor_id]
    layout.label(text=owner.name,icon="LINKED")
    picker(layout,owner,"color")
    if owner.adjust:
        row = layout.column(align=True)
        row.prop(owner,"hue",slider=True)
        row.prop(owner,"saturation",slider=True)
        row.prop(owner,"value",text="Lightness" if perceptive(owner) else "Value",slider=True)
    layout.separator()
    layout.label(text=f"Used by {len(linked)} "+("fill" if len(linked)==1 else "fills"))
    for linked_layer in linked[:5]:
        layout.label(text=linked_layer.name,icon="LAYER_ACTIVE")
    if len(linked)>5:
        layout.label(text=f"and {len(linked)-5} more")
    button = layout.operator("spp.color_link",text="Select source",icon="VIEWZOOM")
    button.action = "GO"
    button.index = index
    layer = graph.selected(mat)
    if layer and layer.color_link!=owner.anchor_id and any(i==index for i,_ in choices(mat,layer)):
        layout.operator("spp.color_link",text="Link selected fill",icon="LINKED").index = index


def command(ctx,args,event,state):
    cmd = args[0]
    if cmd in {"NEXT","BACK"}:
        state["shared"] = max(0,state.get("shared",0)+(1 if cmd=="NEXT" else -1))
        from . import deck
        deck.refresh(ctx)
        return
    if event.shift:
        return bpy.ops.spp.color_link("EXEC_DEFAULT",True,action="GO",index=args[1])
    if event.type=="RIGHTMOUSE":
        return bpy.ops.spp.color_link("EXEC_DEFAULT",True,action="LINK",index=args[1])
    return bpy.ops.spp.options("INVOKE_DEFAULT",section="SWATCH_"+str(args[1]))
