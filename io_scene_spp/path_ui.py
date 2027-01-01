"""Path strip, editable point overlay, and properties for the Painter workspace."""
from . import drawkit, path_layers as paths
from .drawkit import (PANEL, RAISED, FIELD, LINE, MUTED, INK, ACCENT, ALERT, DARK,
                      fade, srgb)


def button(p,box,cmd,tip,icon="",label="",*args,**kw):
    return p.button(box,("CURVE",cmd,*args),tip,icon,label,**kw)


def slider(p,box,action,title,value,maximum,tip):
    x,y,w,h = box
    over = p.hit(box,("CURVE",action),tip)
    p.rect(x,y,w,h,drawkit.HOVER if over else FIELD,4)
    px = max(1.,(w-2)*min(1.,value/maximum))
    p.rect(x+1,y+1,px,h-2,fade(ACCENT,.08),3)
    p.rect(x+2,y+h-2,max(1.,px-2),1.2,ACCENT,.6)
    if w>91:
        p.text(x+8,y+h/2,title,MUTED,12,w-53)
    fmt = f"{value*100:.2f}%" if action=="WIDTH" else f"{round(value*100)}%"
    p.text(x+w-7,y+h/2,fmt,INK,12,min(w-10,55),"RIGHT")


def apply_bar(p,s):
    w = p.w
    d = s.data
    p.hit((0,0,w,44))
    p.rect(0,0,w,44,PANEL)
    p.rect(0,43,w,1,LINE)
    btn = 82 if w>=470 else 34
    x = w-9-btn
    button(p,(x,7,btn,29),"APPLY","Apply the path    Enter","check","Apply" if btn>44 else "",
           accent=s.curve is not None and not s.error,bg=RAISED)
    button(p,(x-36,7,30,29),"CANCEL","Discard changes    Esc","close")
    lim = x-42
    x = 9
    if lim>=375:
        p.icon("path",x+11,22,ACCENT,20)
        p.text(x+29,22,"Mask path" if s.mask else "Edit path" if s.edit else "New path",INK,14,85)
        x += 107
    if lim-x>148:
        button(p,(x,8,24,28),"NEXT","Previous style","left","",-1,bg=RAISED,size=14)
        button(p,(x+26,8,93,28),"OPTIONS","Path settings    Right-click","",paths.LABELS[d["source"]],bg=RAISED)
        button(p,(x+121,8,24,28),"NEXT","Next style","right","",1,bg=RAISED,size=14)
        x += 154
    else:
        button(p,(x,8,max(20,min(lim-x-3,110)),28),"OPTIONS","Path settings","adjust",
               paths.LABELS[d["source"]] if lim-x>94 else "",bg=RAISED)
        return
    if lim-x>=132:
        slider(p,(x,8,124,28),"WIDTH","Width",d["width"],.16,"Drag to set the strip width    [   ]")
        x += 132
    if lim-x>=42:
        color = srgb(d["color"])
        if s.mask:
            color = INK if d["reveal"] else (0.,0.,0.,1.)
        if s.mask or d["source"]!="DECAL":
            button(p,(x,8,34,28),"INK" if s.mask else "OPTIONS",
                   "Switch between white and black" if s.mask else "Choose an ink color",bg=RAISED)
            p.rect(x+5,13,24,18,color,4)
            x += 43
    for cmd,icon,tip,on in (
            ("MIRROR","mirror","Mirror across X    L",d["symmetry"]),
            ("CLOSE","link","Open or close the path    C",d["closed"]),
            ("REVERSE","swap","Reverse direction    R",False),
            ("GUIDES","eye" if s.guides else "hidden","Show or hide guides    H",s.guides),
            ("HANDLES","path","Show custom handles    T",s.handles),
            ("CORNER","polygon","Toggle corner or smooth    Double-click a point",
                s.index>=0 and s.points[s.index].sharp),
            ("AUTO","smooth","Restore automatic tangents",False),
            ("DELETE","trash","Delete selected points    Delete",False)):
        if x+66>lim:
            break
        button(p,(x,7,31,29),cmd,tip,icon,active=on)
        x += 32
    if lim-x>32:
        button(p,(x,7,31,29),"OPTIONS","Path settings    Right-click","adjust",bg=RAISED)


def points(p,ctx,s):
    if not s.points or not s.guides:
        return
    knots,valid,segs,spans,handles,show = s.project(ctx)
    scale = p.s
    def convert(pt):
        return float(pt[0])/scale,(p.pixels-float(pt[1]))/scale
    def shown(pt):
        x,y = convert(pt)
        return -10<=x<p.w+10 and 47<y<p.h-4
    def line(a,b,color):
        x,y = convert(a)
        u,v = convert(b)
        if 45<min(v,y) and max(v,y)<p.h+256 and min(x,u)>-256 and max(x,u)<p.w+256:
            p.lines.append((0,p.pixels,scale,((x,y,u,v),),color))
    if segs is not None:
        paths = []
        for a,b,ok in zip(segs,segs[1:],spans):
            if ok and (shown(a) or shown(b)):
                x,y = convert(a)
                u,v = convert(b)
                if min(y,v)>45:
                    paths.append((x,y,u,v))
        if paths:
            p.lines.append((0,p.pixels,scale,tuple(paths),fade(DARK,.58)))
            p.lines.append((0,p.pixels+scale,scale,tuple(paths),fade(ACCENT,.90)))
    if handles is not None:
        for i,(v,ok) in enumerate(zip(handles,show)):
            if not ok or not shown(v):
                continue
            line(knots[s.index],v,fade(INK,.86))
            x,y = convert(v)
            p.dot(x,y,5.,DARK)
            p.dot(x,y,3.5,ALERT if s.highlight==("HANDLE",i) else INK)
    for i,(k,ok) in enumerate(zip(knots,valid)):
        if not ok or not shown(k):
            continue
        x,y = convert(k)
        selected = i in s.picked
        hot = s.highlight==("POINT",i)
        r = 6.3 if selected or hot else 5.
        color = ALERT if hot else ACCENT if selected else INK
        if s.points[i].sharp:
            p.rect(x-r-1,y-r-1,2*r+2,2*r+2,DARK,1.6)
            p.rect(x-r+1,y-r+1,2*r-2,2*r-2,color,1.2)
        else:
            p.dot(x,y,r+1,DARK)
            p.dot(x,y,r-1,color)
        if i==0:
            p.dot(x,y,2.,DARK)
    if s.drag and s.drag[0]=="BOX" and s.drag_area==ctx.area.as_pointer():
        a,b = convert(s.drag[1]),convert(s.drag[3])
        x,y = min(a[0],b[0]),min(a[1],b[1])
        w,h = abs(a[0]-b[0]),abs(a[1]-b[1])
        p.rect(x,y,w,h,fade(ACCENT,.095))
        for xx,yy,ww,hh in ((x,y,w,1),(x,y+h,w,1),(x,y,1,h),(x+w,y,1,h)):
            p.rect(xx,yy,ww,hh,fade(ACCENT,.8))


def canvas(p,ctx,s):
    s.sync(ctx)
    p.hover = s.hover
    if s.curve is not None and not s.error:
        data = dict(s.data,opacity=s.data["opacity"]*s.gain)
        s.preview.draw(ctx,s.surface,s.curve,data,s.image,s.mask)
        if s.mirror is not None:
            s.second.depth = s.preview.depth
            s.second.draw(ctx,s.surface,s.mirror,dict(data,flip=not data["flip"]),s.image,s.mask)
    points(p,ctx,s)
    apply_bar(p,s)
    if p.h<170 or p.w<220:
        return
    y = p.h-46
    p.rect(13,y,70,32,fade(PANEL,.96),7)
    for i,(cmd,icon,tip,enabled) in enumerate((
            ("UNDO","undo","Undo a path edit    Ctrl Z",s.history),
            ("REDO","redo","Redo    Ctrl Shift Z",s.redo))):
        button(p,(15+33*i,y+2,32,28),cmd,tip,icon,fg=INK if enabled else drawkit.SUBTLE)
    if not s.points:
        hint = "Click the surface to place points   •   Shift for corners"
    elif len(s.points)==1:
        hint = "Place another point on the same surface"
    elif s.separate:
        hint = "Manual paint detected   •   Apply will keep the original and create a variation"
    elif s.handles:
        hint = "Drag handles   •   Alt to break   •   Ctrl to scale both"
    elif s.preview.disabled:
        hint = "Guides only   •   Apply to see the finished paint"
    else:
        hint = "Drag to move   •   Click the line to insert   •   Right-click for settings"
    if s.hover and s.hover.tip:
        hint = s.hover.tip
    message = s.message or s.error
    label = message or hint
    w = min(p.w-108,drawkit.measure(label,round(12*p.s))/p.s+22)
    p.rect(89,y,w,32,fade(PANEL,.96),7)
    p.text(100,y+16,label,ALERT if message else MUTED,12,w-20)


def dock(p,ctx,s,top):
    w,h = p.w,p.h-top-40
    p.hover = s.hover
    s.sync(ctx)
    d = s.data
    p.rect(0,top,w,h,PANEL)
    p.icon("path",23,top+22,ACCENT,18)
    n = len(s.points)
    p.text(40,top+22,f"{n} point" if n==1 else f"{n} points",INK,14,w-136)
    button(p,(w-98,top+8,84,28),"OPTIONS","All path settings","adjust","Settings",bg=RAISED)
    if h<135:
        return
    width = (w-36)/3.
    for j,(key,label,tip) in enumerate(paths.PATTERNS):
        y = top+45+(j//3)*29
        button(p,(14+(j%3)*(width+4),y,width,25),"SOURCE",tip,"",label,key,active=d["source"]==key,bg=RAISED)
    if h<171:
        return
    y = top+137
    slider(p,(14,y,w-28,26),"WIDTH","Stroke width",d["width"],.16,"Drag to adjust width • Shift for precision")
    if h>=202:
        y += 32
        if s.index>=0:
            text = "Pressure" if len(s.picked)>1 else f"Point {s.index+1} pressure"
            slider(p,(14,y,w-28,26),"PRESSURE",text,s.points[s.index].pressure,1.,
                   "Drag to taper selected points • Hold Ctrl to select several")
        else:
            p.text(15,y+13,"Click to add a point",MUTED,12,w-28)


def edit_button(p,y,w):
    button_box = (15,y,w-30,28)
    p.button(button_box,("PATH","EDIT"),"Reshape the selected path","path","Edit path",bg=RAISED,fg=ACCENT)


def settings(layout,opt,s):
    layout.use_property_split = True
    layout.use_property_decorate = False
    layout.prop(opt,"source")
    if opt.source=="TEXT":
        layout.prop(opt,"text")
    if opt.source=="BRUSH":
        layout.row(align=True).prop(opt,"stroke",expand=True)
    if s and s.mask:
        layout.prop(opt,"reveal",text="Reveal" if opt.reveal else "Hide",toggle=True)
    elif opt.source!="DECAL":
        layout.prop(opt,"color")
    layout.prop(opt,"width",slider=True)
    layout.prop(opt,"opacity",slider=True)
    layout.prop(opt,"feather",slider=True)
    if opt.source!="SOLID":
        if opt.stroke=="DABS":
            layout.prop(opt,"spacing")
        else:
            layout.prop(opt,"fit")
            if opt.fit=="COUNT":
                layout.prop(opt,"repeat")
            if opt.fit in {"NATURAL","ONCE","AUTO"}:
                layout.prop(opt,"aspect")
            if opt.fit not in {"ONCE","STRETCH"}:
                layout.prop(opt,"mirror")
        if opt.stroke=="DABS" or opt.fit in {"ONCE","NATURAL"}:
            layout.row(align=True).prop(opt,"align",expand=True)
        layout.prop(opt,"offset")
        layout.prop(opt,"flip")
    layout.prop(opt,"symmetry")
    layout.prop(opt,"closed")
    layout.prop(opt,"depth")
    layout.row(align=True).prop(opt,"pressure_width",toggle=True)
    layout.row(align=True).prop(opt,"pressure_flow",toggle=True)


def icon(kind):
    """Render each shelf card from the same source used for the path."""
    import numpy as np
    from . import path_raster, shapes
    side = 112
    if kind=="DECAL":
        patch = shapes.patch("PAD",side)
        patch[:,:,:3] *= patch[:,:,3:]
        return patch
    if kind=="BRUSH":
        mask = shapes.tip("SPRAY",*shapes.grid(side))
    elif kind=="TEXT":
        # Use our own simple type marker. A shelf draw must not change the font.
        x,y = shapes.grid(side)
        mask = np.maximum((abs(x)<.095)&(abs(y)<.63),(abs(x)<.5)&(abs(y-.53)<.1)).astype("f")
    else:
        data = paths.checked(dict(source=kind))
        tex = paths.texture(data)
        y,x = np.mgrid[0:1:224j,0:1:224j]
        arc = .49+.19*np.sin((x-.5)*np.pi*1.54)
        dy = .92*np.cos((x-.5)*np.pi*1.54)
        ratio = .14 if kind=="SOLID" else .37
        v = (y-arc)/(ratio*np.sqrt(1.+dy*dy))+.5
        u = x*3.2
        inside = (x>.05)&(x<.95)&(v>0.)&(v<1.)
        mask = np.zeros(x.shape,"f")
        mask[inside] = 1. if tex is None else path_raster.sample(tex,u[inside]%1.,v[inside])
        mask = mask.reshape(side,2,side,2).mean((1,3))
    return np.asarray([.82,.93,.91,1.],"f")*mask[:,:,None]


def shelf(p,ctx,s):
    from . import interface, palette
    w,h = p.w,p.h
    p.hover = s.hover
    p.hit((0,0,w,h))
    p.rect(0,0,w,h,drawkit.BG)
    p.rect(0,0,w,40,PANEL)
    tab = s.section
    x = 12
    for key,label in (("PATH","Path styles"),("BRUSH","Brushes"),("IMAGE","Decals")):
        width = min(102.,(w-28)/3)
        over = p.hit((x,0,width,40),("CURVE","TAB",key),"Show "+label.lower())
        if tab==key:
            p.rect(x+7,38,width-14,2,ACCENT,1)
        p.text(x+width/2,20,label,ACCENT if key==tab else INK if over else MUTED,13,width-4,"CENTER")
        x += width
    if w>x+192:
        instruction = "Click a card to try it on the path"
        if tab=="BRUSH":
            instruction = "Drawing tips   •   Click to try a brush"
        if s.hover and s.hover.tip:
            instruction = s.hover.tip
        p.text(x+16,20,instruction,MUTED,12,w-x-144)
        button(p,(w-115,6,99,28),"OPTIONS","Path settings","adjust","Settings",bg=RAISED)
    if h<65 or w<165:
        return
    if tab=="PATH":
        choices = [(label,("ribbon",key),("CURVE","SOURCE",key),key==s.data["source"],tip)
                   for key,label,tip in paths.PATTERNS]
    else:
        choices = []
        for label,image,action,on,tip in palette.entries(ctx,{},tab):
            if action[0]!="ASSET":
                continue
            _,kind,asset = action
            which = "DECAL" if tab=="IMAGE" else "BRUSH"
            if kind=="LOCAL":
                import bpy
                brush = bpy.data.brushes.get((asset,None))
                if not brush or brush.image_brush_type!="DRAW":
                    continue
                if s.data["source"]==which and not s.data["stock"] and brush.mask_texture:
                    on = (brush.mask_texture.type=="IMAGE" and
                          brush.mask_texture.image==s.image_source(ctx,which))
            elif kind=="IMAGE_FILE":
                on = (not s.data["stock"] and
                      str(getattr(s.image_source(ctx,which),"session_uid",None))==asset)
            else:
                on = s.data["stock"]==asset
            choices.append((label,image,("CURVE","ASSET",kind,asset),on and s.data["source"]==which,label))
    if not choices:
        p.text(18,64,"No drawing tips match the active brush filter",MUTED,12,w-35)
        button(p,(17,82,min(146,w-28),28),"CLEAR","Show all brushes","","All brushes",bg=RAISED)
        return
    card = min(148,h-56)
    columns = max(1,int((w-24)/max(85,min(112,card*.94))))
    pad = 36 if len(choices)>columns else 12
    count = max(1,min(len(choices),int((w-2*pad)/max(85,min(112,card*.94)))))
    space = min(158,(w-2*pad)/count)
    selected = next((i for i,row in enumerate(choices) if row[3]),None)
    first,visible = interface.window(s.pages,tab,choices,count,selected,(selected,len(choices)))
    s.limit = max(0,len(choices)-count)
    yy = 40+(h-40)/2
    if len(choices)>count:
        for xx,step,symbol in ((3,-count,"left"),(w-33,count,"right")):
            button(p,(xx,yy-16,29,32),"PAGE","More choices",symbol,"",step)
    label_height = 20 if card>54 else 0
    side = min(space-12,card-label_height-5)
    for i,(label,preview,action,on,tip) in enumerate(visible):
        x = pad+space*i+space/2
        box = (x-space*.5+4,yy-card*.5,space-8,card)
        hover = p.hit(box,action,tip)
        if on or hover:
            p.rect(*box,ACCENT if on else LINE,7)
        p.rect(box[0]+1,box[1]+1,box[2]-2,card-2,
               drawkit.ACTIVE if on else drawkit.HOVER if hover else PANEL,6)
        if preview and side>5:
            p.image(preview,x-side/2,yy-(side+label_height)/2,side,side)
        if label_height:
            p.text(x,box[1]+card-13,label,ACCENT if on else INK if hover else MUTED,12,space-16,"CENTER")
