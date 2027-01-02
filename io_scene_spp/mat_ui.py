"""Local layered material cards in the Materials shelf."""
import bpy
import numpy as np
from bpy.props import EnumProperty, StringProperty

from . import mat_apply, mat_recipe, mat_starter, surface


def assets():
    return (m for m in bpy.data.materials if not m.library and m.asset_data and
            isinstance(m.get("spp_material_id"),str) and isinstance(m.get("spp_material_recipe"),str))


def create(rows,raw,token):
    from .preset_import import name_for
    card = bpy.data.materials.new(name_for(rows[0]["name"]))
    try:
        card["spp_material_id"] = token
        card["spp_material_recipe"] = raw
        card["spp_material_count"] = len(rows)-1
        card["spp_material_index"] = " ".join(dict.fromkeys(
            r["name"].casefold() for r in rows))[:4096]
        card.use_fake_user = True
        card.asset_mark()
        card.asset_data.description = "Smart material • apply as an editable folder from Materials"
        return card
    except Exception:
        bpy.data.materials.remove(card)
        raise


def key(mat):
    return "smart:"+str(mat.session_uid)


def lookup(asset):
    for mat in assets():
        if key(mat)==asset:
            return mat
    raise ValueError("Select a smart material from the shelf again")


def recipe(asset):
    if asset.startswith("smart:base:"):
        key = asset.removeprefix("smart:base:")
        if key not in mat_starter.STOCK:
            raise ValueError("Choose a built-in material again")
        return mat_starter.STOCK[key],asset
    card = lookup(asset)
    return mat_recipe.decode(card["spp_material_recipe"]),card["spp_material_id"]


def current(mat):
    if not mat or not 0<=mat.spp_index<len(mat.spp_layers):
        return None
    level = mat.spp_layers[mat.spp_index].depth+1
    for i in range(mat.spp_index,-1,-1):
        layer = mat.spp_layers[i]
        if layer.depth<level:
            if "spp_material_token" in layer:
                return layer["spp_material_token"]
            level = layer.depth
            if not level:
                break
    return None


def entries(query,category,mode,current):
    if not query and category not in {"ALL","LOCAL","SMART"}:
        return []
    cards = []
    words = query.casefold().split()
    for mat in assets():
        name = mat.name.removeprefix("Painter • ")
        if words:
            label = name.casefold()+" smart imported material folder "+str(mat.get("spp_material_index",""))
            if not all(word in label for word in words):
                continue
        asset = key(mat)
        n = mat.get("spp_material_count",0)
        tip = ("Paint" if mode=="PAINT" else "Add")+" "+name+f" • {n} rows • approximate"
        cards.append((name,("layers",asset),("FINISH",asset),current==mat["spp_material_id"],tip))
    if query or category!="LOCAL":
        for tag,rows in mat_starter.STOCK.items():
            name = rows[0]["name"]
            asset = "smart:base:"+tag
            if words:
                label = " ".join(r["name"] for r in rows).casefold()+" smart built-in material folder"
                if not all(word in label for word in words):
                    continue
            tip = ("Paint" if mode=="PAINT" else "Add")+" "+name+f" • {len(rows)-1} editable layers"
            cards.append((name,("layers",asset),("FINISH",asset),current==asset,tip))
    return cards


def preview(asset,side=112):
    try:
        rows,_ = recipe(asset)
        return mat_apply.swatch(rows,side)
    except (ArithmeticError,IndexError,KeyError,ValueError,MemoryError,TypeError,RuntimeError):
        return np.zeros((side,side,4),np.float32)


class SPP_OT_smart_material(bpy.types.Operator):
    bl_idname = "spp.smart_material"
    bl_label = "Add Smart Material"
    bl_description = "Add an editable folder. Brush paints the material through a new black mask"
    bl_options = {"UNDO"}
    asset: StringProperty(options={"SKIP_SAVE","HIDDEN"})
    mode: EnumProperty(items=surface.MODES+[("MASKED","Masked","Paint a black mask over the folder")],
                       options={"SKIP_SAVE"})

    @classmethod
    def poll(cls,ctx):
        from .studio import material
        return bool(material(ctx) and ctx.mode in {"OBJECT","PAINT_TEXTURE"})

    def execute(self,ctx):
        try:
            message = mat_apply.apply(ctx,self.asset,self.mode)
        except (MemoryError,ValueError,RuntimeError,IndexError,KeyError,TypeError) as exc:
            self.report({"WARNING"},str(exc)[:128] or "Try a smaller texture size")
            return {"CANCELLED"}
        self.report({"INFO"},message)
        return {"FINISHED"}
