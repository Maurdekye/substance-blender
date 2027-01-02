"""Create one editable folder, its own packed images and one undo step."""
from contextlib import contextmanager

import bpy
import numpy as np

from . import finishes, graph, mask_presets, mat_recipe, modes
from . import smart_masks, stack_tools, surface


def resolution(rows,requested,full=False):
    """Bound working memory across the group, including intermediate images."""
    count = sum(len({f[0] for f in row["fields"]}) for row in rows)
    for row in rows:
        if row["mask"]:
            count += sum(s["type"]=="pattern" or not i for i,s in enumerate(row["mask"]["rows"]))
    side = requested
    if not 16<=side<=4096:
        raise ValueError("Choose a material size up to 4096 px")
    budget = (128 if full else 48)*1024**2
    if not full:
        while count*side*side>budget and side>256:
            side //= 2
    if count*side*side>budget:
        raise ValueError("Too many images at this size. Choose Auto or a smaller texture size")
    return side


def channels(row,mesh,side):
    result = {}
    for key,mode,opacity,data in row["fields"]:
        b = mask_presets.evaluate(data,b"",side,mesh)
        if key=="height":
            b = 2*b-1.
        if key in mat_recipe.RGB:
            b = np.broadcast_to(b[:,:,None],(side,side,3))
        a = result.get(key,row["values"].get(key))
        if a is None:
            result[key] = b
        else:
            a = np.asarray(a,np.float32)
            result[key] = np.clip(a+opacity*(modes.values(mode,a,b)-a),-1. if key=="height" else 0.,1.)
    return result


def image(name,key,values):
    pixels = np.ones((*values.shape[:2],4),np.float32)
    pixels[:,:,:3] = values[:,:,None] if values.ndim==2 else values
    return graph.packed(name+" • "+key.title(),pixels,
                        color=key in {"color","glow"},floating=key=="height",alpha=key=="color")


@contextmanager
def prepared(obj,slot,mat,rows,mode,full=False):
    """Any unreadable mask or missing target leaves the current stack untouched."""
    size = int(mat.spp_size)
    side = resolution(rows,size,full)
    mesh = smart_masks.target(obj,slot)
    created = []
    plans = []
    try:
        for row in rows:
            maps = {}
            details = row["detail"]
            tiles = None
            if details:
                kind = details["kind"]
                tiles = surface.image(kind),surface.image(kind,True)
            for key,values in channels(row,mesh,side).items():
                maps[key] = image(row["name"],key,values)
                created.append(maps[key])
            mask = None
            if row["mask"]:
                mask = smart_masks.prepare(obj,slot,mat,None,row["mask"],b"",True,created,mesh=mesh,side=side)
            plans.append((maps,tiles,mask))
        brush = None
        if mode in {"PAINT","MASKED"}:
            brush = graph.make_image(rows[0]["name"]+" • Mask",size,0.)
            created.append(brush)
        yield plans,brush,side
    except Exception:
        for item in created:
            if not item.users:
                bpy.data.images.remove(item)
        raise


def configure(layer,row,plan,depth):
    layer.name = row["name"]
    layer.depth = depth+row["depth"]
    layer.folder = row["folder"]
    layer.visible = row["enabled"]
    layer.note = row["note"]
    maps,tiles,mask = plan
    if not layer.folder:
        for key in mat_recipe.CHANNELS:
            setattr(layer,"use_"+key,key in row["values"] or key in maps)
            if key in row["values"]:
                setattr(layer,key,row["values"][key])
            if key in maps:
                setattr(layer,"paint" if key=="color" else "map_"+key,maps[key])
        layer.blend_height = "ADD"
        layer.blend_normal = "RNM"
        detail = row["detail"]
        if detail:
            surface.set_finish(layer,detail["kind"],detail,tiles)
    if row["adjust"]:
        layer.adjust = True
        layer.hue,layer.saturation,layer.value = row["adjust"]
    for key,(mode,opacity) in row["blend"].items():
        setattr(layer,"opacity_"+key,opacity)
        setattr(layer,"blend" if key=="color" else "blend_"+key,mode)
    if mask:
        base,steps,layer.invert = mask
        layer.mask = base["image"]
        layer.mask_recipe = base.get("recipe","")
        smart_masks.append(layer,steps)
        layer.mask_index = max(0,len(layer.masks)-1)
        layer.use_mask = row["mask_on"]


def insert(mat,rows,token,plans,brush,*,at=None):
    """Build the graph once, regardless of the number of layers and masks."""
    layers = mat.spp_layers
    old = mat.spp_index,mat.spp_layer_channel,mat.spp_target,mat.spp_preview
    index = mat.spp_index if at is None else at
    active = layers[index] if 0<=index<len(layers) else None
    # Repeated clicks create sibling materials. An ordinary open folder is a
    # deliberate container. A drop on a specific row always inserts above it.
    inside = bool(at is None and active and active.folder and not active.folded
                  and not active.get("spp_material_token"))
    pos = index+int(inside) if active else 0
    depth = active.depth+int(inside) if active else 0
    start = len(layers)
    moved = 0
    mat.spp_ready = False
    try:
        for row,plan in zip(rows,plans,strict=True):
            configure(layers.add(),row,plan,depth)
        root = layers[start]
        root["spp_material_token"] = token
        if brush:
            if root.mask:
                # A second, independent gate preserves a preset's own group mask.
                root.coverage = brush
            else:
                root.mask = brush
                root.use_mask = True
        for i in range(len(rows)):
            layers.move(start+i,pos+i)
            moved += 1
        mat.spp_index = pos
        mat.spp_target = ("STROKES" if layers[pos].coverage else "MASK") if brush else "CONTENT"
        mat.spp_layer_channel = "color"
        mat.spp_preview = False
        mat.spp_ready = True
        graph.build(mat)
    except Exception:
        mat.spp_ready = False
        for _ in range(moved):
            layers.remove(pos)
        while len(layers)>start:
            layers.remove(len(layers)-1)
        mat.spp_index,mat.spp_layer_channel,mat.spp_target,mat.spp_preview = old
        mat.spp_ready = True
        if moved:
            graph.build(mat)
        raise
    finally:
        mat.spp_ready = True
    stack_tools.clear_marks(mat)
    return pos


def apply(ctx,asset,mode,*,dest=None):
    from . import drop, mat_ui, studio, targets, ui
    if mode=="REPLACE":
        raise ValueError("Choose Fill or Brush to add a layered material")
    obj = dest.obj if dest else ctx.active_object
    slot = dest.slot if dest else obj.active_material_index
    mat = dest.mat if dest else studio.material(ctx)
    if not mat or not obj or not mat.is_editable or not obj.data.uv_layers.active:
        raise ValueError("Choose an editable texture set with UVs")
    if mode in {"PAINT","MASKED"} and (not obj.data.is_editable or
            len(obj.material_slots)>1 and obj.data.users>1):
        raise ValueError("Mask painting needs editable, single-user faces")
    rows,token = mat_ui.recipe(asset)
    full = ctx.window_manager.spp_material_full
    with prepared(obj,slot,mat,rows,mode,full) as (plans,brush,side):
        if dest:
            drop.choose(ctx,dest)
        ui.end_paint(ctx)
        row = dest.row if dest and dest.row>=0 else None
        pos = insert(mat,rows,token,plans,brush,at=row)
    studio.focus(ctx,"MASK" if brush and mat.spp_target=="MASK" else "LAYER")
    try:
        targets.select(ctx,mat,pos,mat.spp_target,paint=bool(brush))
    except (ValueError,RuntimeError) as exc:
        # The folder is already complete. Preserve its undo step.
        return "Added folder • "+str(exc)[:104]
    info = [f"{len(rows)-1} rows in {rows[0]['name']}"]
    if side!=int(mat.spp_size):
        info.append(f"Detail at {side} px")
    if any(r["note"] for r in rows):
        info.append("Approximate • see layer notes")
    return " • ".join(info)


def swatch(rows,side):
    """Small, independently shaded sample. Include group masks and per-channel blends."""
    patch = mask_presets.Patch(side)
    z = np.zeros((side,side),np.float32)
    c = np.zeros((side,side,3),np.float32)
    previous = {}
    fields = dict(color=c+.28,rough=z+.5,metal=z.copy(),height=z.copy(),ao=z+1.)
    for i in range(len(rows)-1,-1,-1):
        row = rows[i]
        depth = row["depth"]
        if depth and depth not in previous:
            previous[depth] = fields.copy()
        if row["folder"]:
            source,fields = fields,previous.pop(depth+1,fields).copy()
        else:
            source = dict(row["values"],**channels(row,patch,side))
            detail = row["detail"]
            if detail:
                tile = finishes.texture(detail["kind"],side)
                bump,rough,accent = (tile[:,:,j]-.5 for j in range(3))
                if "color" in source:
                    tint = np.asarray(source["color"],np.float32)
                    accent = (accent+.5)[:,:,None]
                    if detail["dyes"]:
                        colored = finishes.printed(accent[:,:,0],(tint,*detail["dyes"],detail["accent"]))
                    else:
                        colored = tint*(1-accent)+np.array(detail["accent"],np.float32)*accent
                    source["color"] = colored*(1.+2*detail["variation"]*bump[:,:,None])
                if "rough" in source:
                    source["rough"] += detail["spread"]*rough
                source["height"] = source.get("height",0.)+detail["amplitude"]*bump
        if not row["enabled"]:
            continue
        a = z+1.
        if row["mask"] and row["mask_on"]:
            a = mask_presets.evaluate(row["mask"],b"",side,patch)
        for key in fields.keys()&source.keys():
            mode,weight = row["blend"].get(key,("MIX",1.))
            b = np.asarray(source[key],np.float32)
            t = a[:,:,None] if key=="color" else a
            old = fields[key]
            fields[key] = np.clip(old+t*weight*(modes.values(mode,old,b)-old),
                                  -1. if key=="height" else 0.,1.)
    tile = np.zeros((side,side,4),np.float32)
    tile[:,:,0] = .5+fields["height"]*.43
    tile[:,:,1] = .5
    return finishes.preview("CANVAS",side,dict(color=fields["color"]*fields["ao"][:,:,None],
                             rough=fields["rough"],metal=fields["metal"]),tile=tile)
