"""Cheap export guidance. Never load a source project or image while drawing."""
from dataclasses import dataclass
import json

import bpy

from . import color_write, detail, folders, geometry_masks, graph, modes, uv_tiles


def materials(mat,all_sets):
    selected = [mat]
    if all_sets:
        selected.extend(m for m in bpy.data.materials if m!=mat and m.spp_ready and
                        m.spp_report==mat.spp_report and m.users and m.spp_uid and m.spp_layers)
    return selected


def changed_controls(layer,tiled=False):
    """Catch edits to generated surfaces without hashing potentially large images."""
    raw = layer.get("spp_initial")
    if not isinstance(raw,str) or len(raw)>65536:
        return False
    try:
        original = json.loads(raw)
        if tiled and (original.get("geometry","")!=layer.geometry_rule or
                      original.get("geometry_on",True)!=layer.use_geometry):
            return True
        initial = original["adjustments"]
        for key,value in initial.items():
            if key in color_write.CONTROLS and layer.get("spp_color_filter") and not tiled:
                continue
            prop = layer.bl_rna.properties.get(key)
            if prop and prop.type!="POINTER":
                now = getattr(layer,key)
                if isinstance(value,list):
                    now = list(now)
                if now!=value:
                    return True
    except (AttributeError,ValueError,TypeError,KeyError,RecursionError):
        return False
    return False


@dataclass
class Plan:
    sets: int = 0
    layers: int = 0
    masks: int = 0
    materials: int = 0
    tiled: bool = False
    tiles: str = ""
    duplicate: bool = False
    edited: str = ""
    blends: int = 0
    combined: str = ""
    preview: bool = False


def check(selected):
    plan = Plan(sets=len(selected))
    plan.duplicate = len({uv_tiles.identity(m) for m in selected})!=plan.sets
    for mat in selected:
        seen = set()
        tiled = mat.get("spp_tile_count",0)>1
        plan.tiled |= tiled
        if tiled:
            tile = str(uv_tiles.number(uv_tiles.location(mat)))
            if tile not in plan.tiles.split(", "):
                plan.tiles = (plan.tiles+", " if plan.tiles else "")+tile
        layers = mat.spp_layers
        skip = 0
        for i,layer in enumerate(layers):
            if i<skip:
                continue
            uid = layer.get("spp_origin")
            label = (mat.spp_set+" / " if plan.sets>1 else "")+layer.name
            if layer.source=="REBUILD":
                if not layer.visible:
                    skip = folders.end(layers,i)
                elif (layer.mask or layer.geometry or layer.opacity!=1. or layer.adjust or
                      detail.preview_mode(layer)=="CUSTOM"):
                    plan.combined = plan.combined or label
                elif detail.preview_mode(layer)=="AUTO":
                    plan.preview = True
                continue
            if layer.source=="OTHER":
                plan.combined = plan.combined or label
            if layer.color_link:
                src = next((s for s in layers[i+1:] if s.anchor_id==layer.color_link),None)
                if (not src or src.adjust and src.get("spp_origin") and not src.get("spp_color_filter") or
                        layer.adjust and not layer.get("spp_color_filter")):
                    if tiled:
                        plan.combined = plan.combined or label
                    else:
                        plan.edited = plan.edited or label
            if layer.geometry_rule:
                try:
                    if not geometry_masks.matches_source(layer):
                        raw = layer.get("spp_initial","")
                        initial = json.loads(raw) if raw and len(raw)<=65536 else {}
                        if (initial.get("geometry","")!=layer.geometry_rule or
                                initial.get("geometry_on",True)!=layer.use_geometry):
                            plan.combined = plan.combined or label
                except (AttributeError,ValueError,TypeError,KeyError,RecursionError):
                    plan.combined = plan.combined or label
            if uid:
                if uid in seen or changed_controls(layer,tiled):
                    if tiled or layer.folder:
                        plan.combined = plan.combined or label
                    else:
                        plan.edited = plan.edited or label
                seen.add(uid)
            else:
                if tiled and layer.geometry_rule:
                    plan.combined = plan.combined or label
                plan.layers += 1
                if not layer.folder and (layer.adjust or layer.finish_tile and layer.finish_detail):
                    plan.materials += 1
                for key,*_ in graph.CHANNEL_INFO:
                    if not layer.folder and not getattr(layer,"use_"+key):
                        continue
                    mode = layer.blend if key=="color" else getattr(layer,"blend_"+key)
                    if layer.folder and not mat.node_tree.nodes.get(f"SPP {i} {key}"):
                        continue
                    adjustment = layer.folder and key=="color" and (layer.adjust or layer.light_normals)
                    if not adjustment and (mode in modes.LAYER.values() or mode=="MIX"):
                        continue
                    if not layer.folder and (key=="height" and mode=="ADD" or key=="normal" and mode=="RNM"):
                        continue
                    plan.edited = plan.edited or label
                    plan.blends += 1
            if layer.mask and layer.masks:
                plan.masks += 1
    return plan


def draw(layout,plan,mode):
    box = layout.box()
    if plan.duplicate:
        box.label(text="Duplicate texture sets",icon="ERROR")
        box.label(text="Export only the active set.")
        return
    title = "1 texture set" if plan.sets==1 else f"{plan.sets} texture sets"
    box.label(text=title,icon="MATERIAL")
    if plan.tiled:
        box.label(text="UV tiles • "+plan.tiles,icon="UV")
    if mode=="COMBINED":
        box.label(text="One fill per set")
        box.label(text="Originals kept underneath")
        return
    if plan.preview:
        box.label(text="Match stays in the preview",icon="INFO")
        box.label(text="Original effects stay in the layers")
    if plan.layers:
        box.label(text="1 new layer" if plan.layers==1 else f"{plan.layers} new layers",icon="RENDERLAYERS")
    if plan.materials:
        box.label(text="1 layer with baked inputs" if plan.materials==1 else
                  f"{plan.materials} layers with baked inputs",icon="TEXTURE")
    if plan.masks:
        box.label(text="1 mask saved as an image" if plan.masks==1 else
                  f"{plan.masks} masks saved as images")
    if plan.combined:
        box.label(text=plan.combined[:32],icon="ERROR")
        box.label(text="Use Combined appearance.")
    elif plan.edited and mode=="LAYERS":
        box.label(text=plan.edited[:32],icon="INFO")
        box.label(text="Try Bake edited layers.")
    elif mode=="EDITED":
        if plan.blends:
            box.label(text="Blends capture layers below",icon="INFO")
        else:
            box.label(text="Backups stay hidden",icon="INFO")
    else:
        box.label(text="Paint saved as images")
