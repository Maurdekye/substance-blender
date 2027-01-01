"""Compact fill properties, hit-tested mode strip and linked canvas feedback."""
import bpy

from . import graph, region_paint, region_tool, workspace
from .drawkit import (PANEL, BG, FIELD, HOVER, RAISED, LINE, MUTED, INK, ACCENT,
                      ACTIVE, ALERT, fade, rgb)

NAMES = {k:name for k,name,_ in region_tool.KINDS}
SHAPES = {k:name for k,name,_ in region_tool.SHAPES}


def command(ctx,action):
    opts = ctx.window_manager.spp_region
    op,key = action
    if op=="EXIT":
        region_tool.stop(ctx)
        return
    if s:=region_tool.active(ctx):
        s.sync(ctx)
    if op=="KIND":
        opts.kind = key
        opts.shape = "BOX"
    elif op=="SHAPE":
        opts.shape = key
    elif op=="VALUE":
        opts.reverse = False
        opts.value = float(key)
    elif op=="SWITCH" and key in {"visible","center","outline","antialias","reverse"}:
        setattr(opts,key,not getattr(opts,key))
    if s:=region_tool.active(ctx):
        s.clear()


def popup(layout,ctx,mat):
    opts = ctx.window_manager.spp_region
    layout.prop(opts,"shape",expand=True)
    if opts.shape=="BOX":
        layout.prop(opts,"kind")
        row = layout.row(align=True)
        row.prop(opts,"visible")
        row.prop(opts,"center")
    else:
        layout.label(text="Drag across quads. Alt extends both ways.")
        if opts.shape=="PATCH":
            layout.label(text="Hold Shift for the primary row.")
    row = layout.row(align=True)
    row.prop(opts,"outline")
    row.prop(opts,"antialias")
    layout.separator()
    layout.prop(ctx.tool_settings.image_paint,"use_symmetry_x",text="Mirror matching faces across X    L")
    layout.prop(opts,"blend")
    layout.prop(opts,"opacity",slider=True)
    try:
        target = region_paint.resolve(ctx,mat)
        if target.gray:
            layout.prop(opts,"value",slider=True)
            if region_tool.active(ctx):
                layout.operator("spp.tool",text="Invert grayscale    X").action="INVERT"
        else:
            layout.prop(region_paint.brush(ctx),"color",text="Ink")
            layout.prop(opts,"reverse",text="Reverse    X")
    except ValueError as exc:
        layout.label(text=str(exc),icon="INFO")
    layout.separator()
    if not region_tool.active(ctx):
        layout.operator("spp.tool",text="Start Polygon Fill",icon="UV_FACESEL").action="POLYGON"
    if workspace.viewport(ctx) and graph.selected(mat):
        box = layout.box()
        box.label(text="One-shot mask picker")
        box.prop(mat,"spp_pick_mode",text="")
        box.operator("spp.pick_mask",text="Pick on model",icon="EYEDROPPER").action="ADD"


def strip(p,ctx,mat,start,right):
    from .interface import bar, select, swatch_button
    opts = ctx.window_manager.spp_region
    try:
        target = region_paint.resolve(ctx,mat)
    except ValueError:
        target = None
    if target and start+39<=right:
        ink,erase = region_paint.ink(ctx,opts,target,opts.reverse)
        if erase:
            p.button((start,8,32,28),("REGION","SWITCH","reverse"),"Return to ink    X",
                     "erase",active=True)
        else:
            swatch_button(p,(start,9,32,26),("POP","POLYGON" if target.gray else "COLOR"),
                          (*ink,1.),"Fill value" if target.gray else "Choose fill color")
        start += 40
    if start+84<right:
        w = min(143,right-start-7)
        bar(p,start,8,w,"Opacity",opts.opacity,"region_opacity",height=28)
        start += w+7
    if start+108<right:
        name = opts.bl_rna.properties["blend"].enum_items[opts.blend].name
        w = min(125,right-start-7)
        select(p,start,8,w,("POP","POLYGON"),name,"Fill blending and edge settings")
        start += w+7
    for cmd,tip,icon,on in ((("REGION","SWITCH","outline"),"Show region edges","polygon",opts.outline),
                            (("POP","POLYGON"),"Fill options    Right-click","adjust",False),
                            (("TOOL","MIRROR"),"Mirror matching faces across X    L","mirror",
                             ctx.tool_settings.image_paint.use_symmetry_x)):
        if start+34 <= right:
            p.button((start,7,31,30),cmd,tip,icon,active=on,size=18)
            start += 35
    if target and start+83<right:
        p.text(start+6,22,target.label,MUTED,12,right-start-13)


def controls(p,ctx,mat,top):
    from .interface import segments, bar, select, swatch_button
    s = region_tool.active(ctx)
    opts = ctx.window_manager.spp_region
    kind = opts.kind
    shape = s.shape(opts)
    w = p.w
    usable = w-28
    y = top+21
    p.icon("polygon",23,y,ACCENT,18)
    p.text(40,y,"Polygon Fill",INK,15,w-116)
    p.button((w-70,y-13,56,26),("POP","POLYGON"),"Fill and mask picker options",label="More",bg=RAISED)
    y += 20
    segments(p,14,y,usable,(("BOX","Box"),("LOOP","Loop"),("PATCH","Patch")),shape,"FILL_SHAPE")
    y += 34
    if p.h-y<69:
        return
    if shape=="BOX":
        if kind in {"TRIANGLE","POLYGON","MESH","ISLAND"} and w>=242:
            segments(p,14,y,usable,(("TRIANGLE","Tri" if w<320 else "Triangle"),("POLYGON","Polygon"),
                     ("MESH","Mesh"),("ISLAND","Island")),kind,"FILL_KIND")
        else:
            select(p,14,y,usable,("POP","POLYGON"),NAMES[kind],"Select a fill mode","polygon",True)
    else:
        p.text(15,y+14,"Drag for bands  ·  Alt extends" if shape=="LOOP" else
               "Shift for a row  ·  Alt extends",MUTED,12,usable)
    y += 34
    if p.h-y<68:
        return
    if shape=="BOX":
        col = (usable-42)/2
        p.button((14,y,col,27),("REGION","SWITCH","visible"),"Front faces only or through the model",
                 label="Visible" if opts.visible else "Through",bg=RAISED,active=opts.visible)
        p.button((20+col,y,col,27),("REGION","SWITCH","center"),"Require each face center inside the box",
                 label="Center" if opts.center else "Touch",bg=RAISED,active=opts.center)
        p.button((w-44,y,30,27),("REGION","SWITCH","outline"),"Show region edges","polygon",
                 bg=RAISED,active=opts.outline)
    else:
        p.button((14,y,usable,27),("REGION","SWITCH","outline"),"Show region edges","polygon",
                 "Quad edges",bg=RAISED,active=opts.outline)
    y += 35
    try:
        target = region_paint.resolve(ctx,mat)
    except ValueError as exc:
        p.text(14,y+13,str(exc),ALERT,12,usable)
        return
    if p.h-y<69:
        return
    col = (usable-6)/2
    if target.gray:
        on = (opts.value>=.5)!=opts.reverse
        for j,(v,label,c) in enumerate(((1,"Reveal",INK),(0,"Hide",rgb("08090c")))):
            x = 14+j*(col+6)
            chosen = on if v else not on
            hover = p.hit((x,y,col,27),("REGION","VALUE",v),label+"    X to swap")
            p.rect(x,y,col,27,HOVER if hover else ACTIVE if chosen else RAISED,5)
            p.dot(x+16,y+13.5,6.3,LINE)
            p.dot(x+16,y+13.5,5.5,c)
            p.text(x+30,y+13.5,label,ACCENT if chosen else INK,12,col-33)
    else:
        swatch_button(p,(14,y,col,27),("POP","COLOR"),(*region_paint.brush(ctx).color,1.),"Choose fill color")
        p.button((20+col,y,col,27),("REGION","SWITCH","reverse"),"Switch fill source    X",
                 label="Erase" if target.alpha else "Secondary",active=opts.reverse,bg=RAISED)
    y += 34
    if p.h-y>=67:
        if target.gray:
            bar(p,14,y,usable,"Grayscale",opts.value,"region_value")
        else:
            bar(p,14,y,usable,"Opacity",opts.opacity,"region_opacity")


def marquee(p,ctx,s):
    g = s.gesture
    if not g or g.region!=ctx.region.as_pointer() or not g.drag or g.shape!="BOX":
        return
    x,x1 = sorted((g.start[0]/p.s,g.end[0]/p.s))
    y,y1 = sorted((p.h-g.start[1]/p.s,p.h-g.end[1]/p.s))
    c = ALERT if s.subtract(ctx.window_manager.spp_region) else ACCENT
    p.rect(x,y,x1-x,y1-y,fade(c,.065))
    for edge in (x,x1):
        p.rect(edge,y,1,y1-y,c)
    for edge in (y,y1):
        p.rect(x,edge,x1-x,1,c)
    for xx in (x,x1):
        for yy in (y,y1):
            p.rect(xx-2,yy-2,5,5,c,1)


def status(p,ctx,mat,s,room):
    from .drawkit import measure
    options = ctx.window_manager.spp_region
    shape = s.shape(options)
    title = NAMES[options.kind] if shape=="BOX" else SHAPES[shape]
    try:
        target = region_paint.resolve(ctx,mat)
        value,erase = region_paint.ink(ctx,options,target,s.reverse if s.pointer else options.reverse)
        verb = ("Erase" if erase else "Hide" if target.gray and value[0]<.5 else
                "Reveal" if target.gray else "Paint")
        label = f"{verb}   /   {target.label}"
    except ValueError as exc:
        label = str(exc)
    if ctx.tool_settings.image_paint.use_symmetry_x:
        title += "   +X"
    note = s.message
    if not note:
        if len(s.ids):
            note = f"{len(s.ids):,} tri" if not s.gesture else f"{len(s.ids):,} tri  ·  A to add"
        else:
            note = "Click or drag" if shape=="BOX" else "Point near a quad edge"
    y = p.h-45
    if room<102:
        return
    text = title+"    ·    "+label
    width = min(room,58+measure(text,round(12*p.s))/p.s)
    hover = p.hit((15,y,width,29),("REGION","EXIT",0),"Exit Polygon Fill    Esc")
    p.rect(15,y,width,29,HOVER if hover else fade(PANEL,.97),7)
    p.dot(30,y+14.5,3.4,ALERT if s.subtract(options) else ACCENT)
    p.text(42,y+14.5,"Exit Polygon Fill" if hover else text,INK,12,width-55)
    p.icon("close",width-1,y+14.5,MUTED,13)
    available = room-width-8
    if available>92:
        span = min(available,22+measure(note,round(12*p.s))/p.s)
        p.rect(23+width,y,span,29,fade(BG,.86),7)
        p.text(34+width,y+14.5,note,ALERT if s.message else MUTED,12,span-20)
    elif s.message and p.h>300:
        p.rect(15,y-34,room,29,fade(BG,.95),7)
        p.text(25,y-20,note,ALERT,12,room-20)
