"""Path editing state shared between 3D and UV views. No live RNA references."""
from copy import deepcopy

import bpy
import numpy as np

from . import graph, path_curve as curves, path_layers as paths, path_preview, path_surface, studio


def key(ctx):
    from . import interface
    return interface.subject(ctx)+(ctx.active_object.active_material_index if ctx.active_object else -1,)


def region_at(ctx,event):
    from . import deck
    for area in ctx.screen.areas:
        if area.type not in {"VIEW_3D","IMAGE_EDITOR"} and deck.kind(area) not in {deck.DOCK,deck.SHELF}:
            continue
        for r in area.regions:
            if r.type!="WINDOW":
                continue
            x,y = event.mouse_x-r.x,event.mouse_y-r.y
            if 0<=x<r.width and 0<=y<r.height:
                return area,r,(x,y)
    return None,None,None


def controls(surface,points,index,closed):
    p,a,b = curves.controls(surface,points,closed)
    return np.stack((a[index],b[index]))-p[index]


def nearest(xy,vertices,valid,radius):
    if len(vertices):
        delta = np.where(valid,curves.length(vertices-xy),np.inf)
        k = int(delta.argmin())
        if delta[k]<=radius:
            return k


class Editor:
    def __init__(self,ctx,edit):
        self.identity = key(ctx)
        self.edit = edit
        self.surface = path_surface.capture(ctx)
        self.points = []
        self.picked = set()
        self.index = -1
        self.sources = {}
        self.section = "PATH"
        self.pages = {}
        self.last_source = None
        self.message = self.error = ""
        self.history,self.redo = [],[]
        self.drag = None
        self.guides = True
        self.handles = False
        self.hover = self.highlight = None
        self.source_key = self.geom_key = self.curve = self.image = None
        self.preview = path_preview.Preview()
        self.mirror = None
        self.second = path_preview.Preview()
        self.maps = {}
        self.separate = False
        self.hidden = None
        self.gain = 1.
        mat = studio.material(ctx)
        self.mask = paths.on_mask(mat)
        options = ctx.window_manager.spp_path
        if edit:
            self.points,data,image = paths.load_path(mat,self.surface)
            self.separate = not paths.unchanged(paths.selected(mat),self.mask)
            self.select(len(self.points)-1)
            if image:
                self.sources[data["source"]] = image.session_uid
            paths.restore(options,data)
        else:
            options.closed = False
            options.symmetry = ctx.tool_settings.image_paint.use_symmetry_x
            layer = graph.selected(mat)
            if not self.mask and ctx.mode=="PAINT_TEXTURE" and not options.is_property_set("color"):
                from . import unified
                ink = unified.owner(ctx.tool_settings.image_paint,"color")
                if ink:
                    options.color = tuple(ink.color)
            if self.mask and layer.mask and not mat.spp_target=="EFFECT":
                # Start with contrasting ink on a plain white or black mask.
                options.reveal = not layer.mask.get("spp_white_mask",False)
        self.defaults(ctx)
        self.sync(ctx)

    def select(self,index,extend=False):
        if index<0:
            self.index,self.picked = -1,set()
            return
        if extend and index in self.picked:
            self.picked.remove(index)
            self.index = max(self.picked,default=-1)
            return
        self.index = index
        if not extend:
            self.picked.clear()
        self.picked.add(index)

    def snapshot(self,ctx):
        return (deepcopy(self.points),self.index,set(self.picked),
                paths.values(ctx.window_manager.spp_path),self.sources.copy())

    def changed(self,ctx,before):
        now = self.snapshot(ctx)
        if before and (before[0]!=now[0] or before[3:]!=now[3:]):
            self.history.append(before)
            self.history = self.history[-64:]
            self.redo.clear()
        self.sync(ctx)

    def undo(self,ctx,redo=False):
        stack,target = (self.redo,self.history) if redo else (self.history,self.redo)
        if not stack:
            return
        target.append(self.snapshot(ctx))
        self.points,self.index,self.picked,config,self.sources = stack.pop()
        paths.restore(ctx.window_manager.spp_path,config)
        self.sync(ctx)

    def image_source(self,ctx,source):
        if source in self.sources:
            return next((im for im in bpy.data.images if im.session_uid==self.sources[source]),None)
        return paths.source_image(ctx,source)

    def defaults(self,ctx):
        opts = ctx.window_manager.spp_path
        if opts.source in {"DECAL","BRUSH"} and not opts.stock and not self.image_source(ctx,opts.source):
            opts.stock = "PAD" if opts.source=="DECAL" else "DASH"

    def choose(self,ctx,kind,key):
        from . import palette, shapes
        opts = ctx.window_manager.spp_path
        which = "BRUSH" if kind in {"BRUSH","LOCAL"} else "DECAL"
        before = self.snapshot(ctx)
        image = None
        if kind=="IMAGE_FILE":
            image = palette.user_image(studio.material(ctx),key)
            if not min(image.size) or max(image.size)>4096:
                raise ValueError("Paths use graphics up to 4096 px per side")
        elif kind=="LOCAL":
            brush = bpy.data.brushes.get((key,None))
            if not (brush and brush.mask_texture and brush.mask_texture.type=="IMAGE"
                    and brush.mask_texture.image and brush.image_brush_type=="DRAW"):
                raise ValueError("Choose a drawing tip to paint along a path")
            image = brush.mask_texture.image
        opts.source = which
        if kind=="BRUSH":
            opts.stock = key
            opts.spacing = shapes.TIPS[key][1]
        elif kind=="IMAGE":
            opts.stock = key
        elif kind=="LOCAL":
            opts.spacing = max(.02,min(5.,brush.spacing/100.))
            opts.stroke = "RIBBON" if brush.get("spp_preset_kind")=="Ribbon stamp" else "DABS"
        if image:
            self.sources[which] = image.session_uid
        else:
            self.sources.pop(which,None)
        self.changed(ctx,before)
        self.section = which if which=="BRUSH" else "IMAGE"

    def sync(self,ctx):
        data = paths.checked(paths.values(ctx.window_manager.spp_path))
        self.data = data
        self.error = ""
        if data["source"]!=self.last_source:
            self.section = {"BRUSH":"BRUSH","DECAL":"IMAGE"}.get(data["source"],"PATH")
            self.last_source = data["source"]
        image = self.image_source(ctx,data["source"]) if not data["stock"] else None
        source_key = (data["source"],data["stock"],data["text"],image.session_uid if image else None)
        if self.source_key!=source_key:
            self.image = None
            self.source_error = ""
            try:
                self.image = paths.texture(data,image,self.mask)
            except (ValueError,RuntimeError) as exc:
                self.source_error = str(exc)
            self.source_key = source_key
        self.error = self.source_error
        key = (tuple((k.face,k.weights,k.sharp,k.incoming,k.outgoing,k.pressure) for k in self.points),
               data["closed"],data["width"],data["symmetry"])
        if self.geom_key!=key:
            self.geom_error = ""
            self.curve = self.mirror = None
            self.geom_key = key
            if len(self.points)>1:
                try:
                    self.curve = curves.build(self.surface,self.points,data["closed"],
                                              max(.002,min(.012,data["width"]*.35)))
                    if data["symmetry"]:
                        self.mirror = self.surface.reflect(self.curve,data["width"])
                except ValueError as exc:
                    self.geom_error = str(exc)
        self.error = self.error or self.geom_error

    def project(self,ctx):
        """2D coordinates in region pixels. Break the guide across UV seams."""
        surface = self.surface
        points = self.points
        if not points:
            return
        flat = ctx.area.type=="IMAGE_EDITOR"
        xyz = np.stack([surface.position(k) for k in points])
        uv = np.stack([surface.flat(k) for k in points])
        knots,show = surface.screen(ctx,xyz,uv)
        segs = spans = handles = valid = None
        if self.curve:
            c = self.curve
            segs,visible = surface.screen(ctx,c.xyz,c.uv)
            spans = visible[1:]&visible[:-1]
            if flat:
                ids = surface.islands()[c.faces]
                spans &= ids[1:]==ids[:-1]
            if self.index>=0 and self.handles:
                i = self.index
                vectors = controls(surface,points,i,c.closed)
                offsets = surface.flat_vector(points[i].face,vectors)
                handles,valid = surface.screen(ctx,xyz[i]+vectors,uv[i]+offsets)
                if not c.closed:
                    valid[0] &= i!=0
                    valid[1] &= i!=len(points)-1
        return knots,show,segs,spans,handles,valid

    def near(self,ctx,xy):
        if not self.guides or not self.points:
            return
        pts,valid,segs,spans,handles,show = self.project(ctx)
        scale = ctx.preferences.system.ui_scale
        if handles is not None:
            which = nearest(xy,handles,show,8*scale)
            if which is not None:
                return "HANDLE",which
        point = nearest(xy,pts,valid,10*scale)
        if point is not None:
            return "POINT",point
        if segs is not None:
            edges = np.diff(segs,axis=0)
            denom = np.maximum(1.e-10,curves.dot(edges,edges))
            t = np.clip(curves.dot(xy-segs[:-1],edges)/denom,0.,1.)
            pos = segs[:-1]+edges*t[:,None]
            i = nearest(xy,pos,spans,6*scale)
            if i is not None:
                return "SPAN",int(self.curve.owners[i]),i,float(t[i])

    def part(self):
        return int(self.surface.part[self.points[0].face]) if self.points else None

    def click(self,ctx,xy,shift=False,ctrl=False,double=False):
        """Select or insert a knot. Do not mutate a Blender image during this operation."""
        self.message = ""
        opts = ctx.window_manager.spp_path
        near = self.near(ctx,xy)
        old = self.snapshot(ctx)
        if near and near[0]=="HANDLE":
            self.drag = ("HANDLE",xy,old,near[1])
            return
        if near and near[0]=="POINT":
            index = near[1]
            if double:
                self.select(index)
                self.change(ctx,"CORNER")
                return
            if ctrl:
                self.select(index,True)
                return
            if (not self.edit and not opts.closed and index==0 and
                    self.index==len(self.points)-1 and len(self.points)>2):
                self.drag = ("CLOSE",xy,old,None)
            else:
                self.drag = ("MOVE",xy,old,None)
            if index in self.picked:
                self.index = index
            else:
                self.select(index)
            return
        if ctrl:
            self.drag = ("BOX",xy,old,xy)
            return
        if len(self.points)>=curves.MAX_KNOTS:
            raise ValueError("A path holds up to 256 points")
        if opts.closed and not near:
            raise ValueError("Click the line to add a point or open the path")
        knot = self.surface.pick(ctx,xy,self.part())
        if knot is None:
            raise ValueError("Click on this texture set, on the same connected surface")
        knot.sharp = bool(shift)
        n = len(self.points)
        if near and near[0]=="SPAN":
            i = near[1]+1
            c = self.curve
            k,t = near[2:]
            knot.pressure = float(c.pressure[k]*(1.-t)+c.pressure[k+1]*t)
        else:
            i = 0 if self.index==0 and n>1 else n
        self.points.insert(i,knot)
        self.select(i)
        self.guides = True
        self.drag = ("ADD",xy,old,None)
        self.sync(ctx)

    def move(self,ctx,xy,alt,ctrl,shift):
        if not self.drag:
            return
        mode,start,old,arg = self.drag
        if mode=="BOX":
            self.drag = (mode,start,old,xy)
            if self.points:
                pts,valid,*_ = self.project(ctx)
                ids = np.flatnonzero((pts>=np.minimum(start,xy)).all(1)&
                                     (pts<=np.maximum(start,xy)).all(1)&valid)
                self.picked = set(int(i) for i in ids)
                self.index = max(self.picked,default=-1)
            return
        if mode=="CLOSE":
            if np.linalg.norm(np.subtract(xy,start))<5*ctx.preferences.system.ui_scale:
                return
            self.drag = ("MOVE",start,old,None)
        i = self.index
        p = self.points[i]
        surface = self.surface
        if mode=="HANDLE":
            v = surface.tangent_offset(ctx,xy,p)
            length = float(np.linalg.norm(v))
            if length>2.:
                v *= 2./length
                length = 2.
            orig = old[0]
            prev = controls(surface,orig,i,self.data["closed"])@surface.axes(p).T
            handles = [tuple(x) for x in prev]
            handles[arg] = tuple(v)
            p.sharp = orig[i].sharp or alt
            if not p.sharp and length>1.e-7:
                size = np.linalg.norm(prev[1-arg])
                if ctrl:
                    size *= length/max(1.e-7,np.linalg.norm(prev[arg]))
                handles[1-arg] = tuple(-v*(min(2.,size)/length))
            p.incoming,p.outgoing = handles
        else:
            point = surface.pick(ctx,xy,self.part())
            if not point:
                self.message = "Stay on the same connected surface"
                return
            if mode!="ADD" and len(self.picked)>1:
                delta = surface.position(point)-surface.position(old[0][i])
                for other in self.picked-{i}:
                    k = surface.nearest(surface.position(old[0][other])+delta,self.part())
                    self.points[other].face,self.points[other].weights = k.face,k.weights
            p.face,p.weights = point.face,point.weights
        self.message = ""
        self.sync(ctx)

    def release(self,ctx):
        if not self.drag:
            return
        mode,_,old,_ = self.drag
        self.drag = None
        if mode=="CLOSE":
            ctx.window_manager.spp_path.closed = True
        if mode!="BOX":
            self.changed(ctx,old)

    def change(self,ctx,action,value=None):
        opts = ctx.window_manager.spp_path
        old = self.snapshot(ctx)
        self.message = ""
        if action=="UNDO" or action=="REDO":
            self.undo(ctx,action=="REDO")
            return
        if action=="DELETE":
            if self.picked:
                self.points = [p for i,p in enumerate(self.points) if i not in self.picked]
                self.select(min(self.index,len(self.points)-1))
                if len(self.points)<3:
                    opts.closed = False
        elif action=="ALL":
            self.picked = set(range(len(self.points)))
            self.index = max(self.picked,default=-1)
        elif action=="CLOSE":
            if len(self.points)<3 and not opts.closed:
                raise ValueError("Place three points to close the path")
            opts.closed = not opts.closed
        elif action=="MIRROR":
            opts.symmetry = not opts.symmetry
        elif action=="REVERSE":
            self.points.reverse()
            n = len(self.points)
            for p in self.points:
                p.incoming,p.outgoing = p.outgoing,p.incoming
            if self.index>=0:
                self.index = n-1-self.index
                self.picked = {n-1-i for i in self.picked}
        elif action in {"CORNER","AUTO","PRESSURE"}:
            if self.index<0:
                raise ValueError("Select a point first")
            sharp = not self.points[self.index].sharp
            for i in self.picked:
                p = self.points[i]
                if action=="PRESSURE":
                    p.pressure = min(1.,max(0.,value))
                else:
                    p.sharp = sharp if action=="CORNER" else False
                    p.incoming = p.outgoing = ()
        elif action=="GUIDES":
            self.guides = not self.guides
        elif action=="HANDLES":
            self.handles = not self.handles
            self.guides = True
        elif action=="SOURCE":
            opts.source = value
            self.defaults(ctx)
        elif action=="NEXT":
            names = list(paths.LABELS)
            opts.source = names[(names.index(opts.source)+value)%len(names)]
            self.defaults(ctx)
        elif action=="INK":
            opts.reveal = not opts.reveal
        elif action=="WIDTH":
            opts.width = max(.0001,min(1.,value))
        else:
            raise ValueError("Unknown path command")
        self.changed(ctx,old)

    def commit(self,ctx):
        self.sync(ctx)
        if self.error:
            raise ValueError(self.error)
        if self.curve is None:
            raise ValueError("Place two points first")
        if key(ctx)!=self.identity:
            raise ValueError("The selected layer or surface changed")
        surface = path_surface.capture(ctx)
        if surface.key!=self.surface.key or not np.allclose(surface.co,self.surface.co):
            raise ValueError("The surface changed. Reopen the path to refresh")
        image = self.image_source(ctx,self.data["source"])
        return paths.commit(ctx,surface,self.points,self.data,image,self.edit)
