"""Build a transient preview of one unlit material channel for the 2D canvas.

Only data is passed to the renderer. Images remain Blender's paint targets.
The graph is rebuilt from the layer properties each time so brush strokes,
folder edits and undo never need another persistent copy of the artwork.
"""
from dataclasses import dataclass
from math import cos, sin

from . import anchors, detail, folders, graph, modes, stack_tools, surface, pattern_edit

WHITE = (1.,1.,1.,1.)
BLENDS = tuple(k for k,*_ in graph.MODES + modes.EXTRA) + ("WHITEOUT","RNM","INVERSE")
KINDS = ("LAYER","MASK","ADJUST","LIGHT","TILE","CORRECT","INVERT","ALPHA","PRINT")
TILES = ("color","rough","height","normal","ao","ink")
CHANNELS = {k:(flag,default) for k,_,flag,default,*_ in graph.CHANNEL_INFO}
MAX_PASSES = 640


@dataclass(eq=False)
class Pass:
    kind: str
    inputs: tuple
    mode: str = "MIX"
    amount: float = 1.
    params: tuple = ()


def color(v):
    return (float(v),)*3+(1.,) if isinstance(v,(float,int)) else (*v,1.)


def enabled(context):
    return (context.workspace.get("_spp_combined_uv",True)
            and not context.scene.spp_paint.quick and not context.space_data.use_image_pin)


def wire(context):
    sp = context.space_data
    if not sp.overlay.show_overlays or not sp.uv_editor.show_uv:
        return "OFF"
    return context.workspace.get("_spp_uv_style","ISLANDS") if enabled(context) else "WIRE"


def next_wire(context):
    if wire(context)=="OFF":
        return "ISLANDS" if enabled(context) else "WIRE"
    return "WIRE" if wire(context)=="ISLANDS" else "OFF"


def channel(mat):
    if mat.spp_preview:
        return "MASK"
    return mat.spp_layer_channel if mat.spp_display_channel == "LIT" else mat.spp_display_channel


def tile(layer, key):
    image = layer.finish_normal if key == "normal" else layer.finish_tile
    u,v = layer.finish_offset
    a,b = layer.finish_scale
    density = layer.finish_density
    angle = layer.finish_rotation
    base = tuple(layer.color)
    extra = (*layer.finish_tint,layer.finish_variation)
    if key == "height":
        base = (layer.height, layer.finish_amplitude, 0.)
    elif key == "normal":
        base = tuple(layer.normal)
    elif key == "rough":
        base = (layer.rough, layer.finish_spread, 0.)
    elif key == "ao":
        base = (layer.ao, layer.finish_ao, 0.)
    from . import finishes
    if key=="color" and layer.finish in finishes.PRINTS:
        tile = Pass("TILE",(image,),params=((a*density,b*density,u+.5,v+.5),
            (cos(angle),sin(angle),TILES.index("ink"),0.)))
        return Pass("PRINT",(tile,),params=((*base,layer.finish_mix),(*layer.print_a,0.),
                                            (*layer.print_b,0.),extra))
    return Pass("TILE",(image,),params=(
        (a*density,b*density,u+.5,v+.5),
        (cos(angle),sin(angle),TILES.index(key),layer.finish_normal_mix),
        (*base,layer.finish_mix),extra))


def adjust(layer, field):
    if layer.adjust:
        from . import color_links
        if color_links.perceptive(layer):
            return color(color_links.color(layer))
        field = Pass("ADJUST",(field,),params=((layer.hue-.5,layer.saturation,layer.value,0.),))
    if layer.folder and layer.light_normals and layer.light_enable and layer.light_amount:
        yaw = layer.light_yaw-.85
        tilt = layer.light_tilt+.83
        c = cos(tilt)
        field = Pass("LIGHT",(field,layer.light_normals,layer.light_ao or WHITE),
                     amount=layer.light_amount,params=(
                         (c*sin(yaw),sin(tilt),c*cos(yaw),layer.light_reflection),
                         (2.**layer.light_exposure,layer.light_occlusion,0.,0.)))
    return field


class Stack:
    def __init__(self,mat):
        self.mat = mat
        self.layers = mat.spp_layers
        self.masks = {}
        self.solo = stack_tools.solo_bounds(mat)
        from . import path_tool
        self.hidden = path_tool.hidden(mat)

    def mask(self,index,parents=()):
        if index in self.masks:
            return self.masks[index]
        if index in parents or len(parents) > 32:
            raise ValueError("Circular or deep mask reference")
        layer = self.layers[index]
        value = pattern_edit.preview(layer,layer.mask)
        if not value:
            return WHITE
        for j,item in enumerate(layer.masks):
            if self.hidden==(index,j) or not item.visible or item.opacity <= 0:
                continue
            if item.live:
                source = WHITE
            elif item.solid:
                source = color(item.value)
            elif item.anchor:
                j,_ = anchors.resolve(self.mat,item.anchor)
                source = self.mask(j,parents+(index,))
            elif item.image:
                source = pattern_edit.preview(item,item.image)
            else:
                continue
            value = Pass("MASK",(value,source),item.blend,item.opacity,(
                (float(item.live),float(item.invert),float(bool(item.image and item.use_alpha)),item.gamma),
                (item.black,max(item.black+1e-5,item.white),item.floor,item.ceiling)))
        if layer.invert:
            value = Pass("INVERT",(value,))
        self.masks[index] = value
        return value

    def build(self,key,*,folder=None):
        """Return the visible channel, or a folder input before its mask and opacity."""
        if folder is not None and (not 0<=folder<len(self.layers)
                                   or not self.layers[folder].folder or key not in CHANNELS):
            raise ValueError("Choose a folder and material channel")
        mat = self.mat
        layer = graph.selected(mat)
        if key == "MASK" and layer and layer.mask:
            return self.mask(mat.spp_index)
        if key == "MESH" and mat.spp_mesh_index < len(mat.spp_mesh_maps):
            return mat.spp_mesh_maps[mat.spp_mesh_index].image
        if key == "STROKES" and layer:
            if self.hidden==(mat.spp_index,-1):
                return color(0.)
            image = getattr(layer,"cover_"+mat.spp_layer_channel,None) or layer.coverage
            if image:
                return image
            if layer.paint:
                return Pass("ALPHA",(layer.paint,))
        if key not in CHANNELS:
            return None
        flag,default = CHANNELS[key]
        base = graph.get_image(mat,flag)
        field = base or color(mat.spp_diffuse if key=="color" else default)
        starts = {}
        for i,layer in enumerate(self.layers):
            if layer.folder:
                starts.setdefault(folders.end(self.layers,i)-1,[]).append(i)
        below = {}
        for i in reversed(range(len(self.layers))):
            for start in starts.get(i,()):
                below[start] = field
                if self.layers[start].source == "REBUILD":
                    field = color(graph.backdrop(self.layers[start],key,default))
            layer = self.layers[i]
            prior = below[i] if layer.folder else field
            if i==folder:
                return adjust(layer,field) if key=="color" else field
            amount = layer.opacity*getattr(layer,"opacity_"+key)
            if not amount or self.hidden==(i,-1) or not stack_tools.is_visible(layer,i,self.solo):
                field = prior
                continue
            mode = graph.mode(layer,key)
            if layer.folder:
                if field is prior and not (key=="color" and (layer.light_normals or layer.adjust)):
                    continue
                upper = adjust(layer,field) if key=="color" else field
                if layer.source=="REBUILD" and layer.retain_detail and base:
                    ref = getattr(layer,detail.baseline(key))
                    strength = getattr(layer,detail.strength(key))
                    if ref and strength:
                        upper = Pass("CORRECT",(upper,base,ref),amount=strength,
                                     params=((float(key not in {"height","glow"}),
                                              float(layer.follow_edits),detail.FADE_START,detail.FADE_END),))
            elif not getattr(layer,"use_"+key):
                continue
            else:
                image = layer.paint if key=="color" else getattr(layer,"map_"+key)
                if surface.generated(layer,key):
                    upper = tile(layer,key)
                else:
                    upper = image or color(getattr(layer,key))
                if key=="color":
                    upper = adjust(layer,upper)
                if key=="normal":
                    mode = layer.blend_normal
            mask = self.mask(i) if layer.mask and layer.use_mask else WHITE
            coverage = layer.coverage if layer.coverage and layer.use_coverage else WHITE
            if layer.geometry and layer.use_geometry:
                coverage = (layer.geometry if coverage is WHITE else
                            Pass("MASK",(coverage,layer.geometry),"MULTIPLY",1.))
            channel_cover = getattr(layer,"cover_"+key,None) if not layer.folder else None
            gate = channel_cover or layer.paint or WHITE
            if (amount >= 1 and mode=="MIX" and mask is WHITE and
                    coverage is WHITE and gate is WHITE):
                field = upper
            else:
                field = Pass("LAYER",(prior,upper,mask,coverage,gate),mode,amount,
                             ((float(bool(channel_cover)),0.,0.,0.),))
        return field


def schedule(field):
    """Order shared masks and folders once, recycling intermediate texture slots."""
    tasks = []
    seen = set()
    pending = [(field,False)]
    while pending:
        item,ready = pending.pop()
        if not isinstance(item,Pass) or item in seen:
            continue
        if ready:
            seen.add(item)
            tasks.append(item)
            if len(tasks) > MAX_PASSES:
                raise ValueError("Stack too large for the live 2D preview")
        else:
            pending.append((item,True))
            pending.extend((v,False) for v in reversed(item.inputs))
    last = {v:i for i,op in enumerate(tasks) for v in op.inputs if isinstance(v,Pass)}
    assignments = {}
    free = []
    count = 0
    for i,op in enumerate(tasks):
        if free:
            assignments[op] = free.pop()
        else:
            assignments[op] = count
            count += 1
        for src in set(v for v in op.inputs if isinstance(v,Pass)):
            if last[src]==i:
                free.append(assignments[src])
    return tasks,assignments,count
