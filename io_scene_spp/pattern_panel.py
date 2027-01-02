"""Compact generator controls shared by base masks and effect rows."""
from . import mask_tools, pattern_edit as edit, targets, tools
from .drawkit import ACCENT, ACTIVE, FIELD, HOVER, INK, MUTED, RAISED, fade


def title(item):
    d = edit.display(item)
    return mask_tools.LABELS.get(d["kind"]) if d else None


def field(p,x,y,w,key,d):
    dial = edit.DIALS[key]
    value = edit.read(d,key)
    label = dial.label
    units = dial.text(value)
    active = edit._current and getattr(edit._current,"key","")==key
    action = ("TUNE",key)
    hint = f"{label}    •    Drag to adjust    •    Shift for precision    •    Click to type"
    hover = p.hit((x,y,w,27),action,hint)
    p.rect(x,y,w,27,ACTIVE if active else HOVER if hover else FIELD,4)
    if key!="seed":
        f = dial.fraction(value)
        p.rect(x+1,y+1,(w-2)*f,25,fade(ACCENT,.11 if hover else .06),3)
        p.rect(x+3,y+25,max(0,(w-2)*f-4),1,fade(ACCENT,.9 if hover else .65),.5)
    reserve = min(w-10,max(34,8+7*len(units)))
    if w>reserve+31:
        p.text(x+8,y+13.5,label,MUTED,12,w-reserve-12)
    p.text(x+w-8,y+13.5,units,ACCENT if active else INK,12,reserve,"RIGHT")


def controls(p,ctx,mat,layer,item,y,limit):
    from . import interaction, interface, pattern_transform, smart_fields
    d = edit.display(item)
    if not d:
        return False
    kind = d["kind"]
    base = item==layer
    which = "BASE" if base else "ITEM"
    w = p.w
    col = (w-36)/2
    room = limit-y
    if room<28:
        return False
    state = interaction.state(ctx)
    if room<95 or w<223:
        p.button((15,y,w-30,27),("PATTERN",which),"Adjust the pattern or filter","adjust",
                 "Edit pattern",bg=RAISED)
        return True
    pages = [("SHAPE","Shape")]
    if edit.transformable(kind):
        pages.append(("TRI","3D") if "tri_blend" in d else ("UV","UV"))
    if kind in {"NOISE","FOLDS","STITCH","DOTS","TILES","STRIPES","STAR"} or edit.transformable(kind):
        pages.append(("TONE","Tone"))
    key = ("pattern_page",mat.session_uid,mat.spp_index,kind)
    tab = state.get(key,"SHAPE")
    if tab not in dict(pages):
        tab = "SHAPE"
    if len(pages)>1:
        width = w-30-(114 if w>=315 else 37)
        interface.segments(p,15,y,width,pages,tab,"TUNE_PAGE",26)
        if tab in {"SHAPE","TRI"} and kind in smart_fields.WRAP:
            p.button((21+width,y,w-36-width,26),("MASK_WRAP",),
                     "Blend three projections on the mesh to hide UV seams",
                     "box","Triplanar" if w>=315 else "",active="tri_blend" in d,bg=RAISED,size=15)
        elif tab=="UV":
            on = pattern_transform.active(ctx)
            p.button((21+width,y,w-36-width,26),("POSITION",),"Edit placement on the UV canvas",
                     "check" if on else "fit",("Done" if on else "Transform") if w>=315 else "",
                     active=on,bg=RAISED,size=14)
        else:
            p.button((21+width,y,w-36-width,26),("PATTERN",which),"All parameters in a dialog",
                     "adjust","Edit pattern" if w>=315 else "",bg=RAISED,size=14)
    else:
        p.button((15,y,col,26),("PATTERN",which),"All parameters in a dialog",
                 "adjust","Edit pattern",bg=RAISED,size=14)
        p.button((21+col,y,col,26),("POP","FX_ADD"),"Add a mask step","plus",
                 "Add effect",bg=RAISED,size=14)
    y += 32
    keys = edit.fields(kind,tab)
    for i in range(0,len(keys),2):
        if limit-y<28:
            return True
        pair = keys[i:i+2]
        for j,name in enumerate(pair):
            field(p,15+j*(col+6),y,w-30 if len(pair)==1 else col,name,d)
        y += 33
    if limit-y>=29:
        cell = (w-42)/3
        actions = [(("TOGGLE","spp_preview"),"Solo",mat.spp_preview,"View combined mask"),
                   (("TOGGLE","invert") if base else ("FX","INVERT"),"Invert",item.invert,
                    "Invert the whole mask" if base else "Invert this step"),
                   (("MENU","mask") if base else ("FX","BASE"),"Mask" if base else "Base mask",False,
                    "Mask settings" if base else "Select the base mask")]
        for j,(action,label,on,tip) in enumerate(actions):
            p.button((15+j*(cell+6),y,cell,27),action,tip,label=label,bg=RAISED,active=on)
        y += 34
    if limit-y>=29:
        if ctx.mode=="PAINT_TEXTURE" and targets.session(ctx,mat):
            interface.ink(p,ctx,y,tools.mode(ctx))
        else:
            p.button((15,y,col,27),("FX","PAINT"),"Brush on a separate transparent mask step",
                     "brush","Add paint",bg=RAISED,size=15)
            p.button((21+col,y,col,27),("FX","LEVELS"),"Remap the values underneath",
                     "levels","Add Levels",bg=RAISED,size=15)
    return True
