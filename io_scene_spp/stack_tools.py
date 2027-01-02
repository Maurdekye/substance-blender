"""Layer selection, grouping and an independent, in-memory Painter clipboard."""
from dataclasses import dataclass
import uuid

import bpy
from bpy.app.handlers import persistent
from bpy.props import EnumProperty, IntProperty
import numpy as np

from . import anchors, folders, graph, patterns, projection, workspace

# Intentionally independent of the operating system clipboard. No Blender RNA
# pointers survive an undo or file load in these copies.
_clipboard = {}
_LIMIT = 512 * 1024 * 1024
_MASK = {"mask", "mask_index", "mask_recipe", "use_mask", "invert"}
_SKIP = {"projector", "marked", "show_links"}
_CONTENT_SKIP = _SKIP | _MASK | {"name", "folder", "depth", "folded", "anchor_id", "visible",
                                  "opacity", "show_controls", "reference", "match", "retain_detail",
                                  "light_normals", "light_ao", "geometry_rule", "geometry",
                                  "geometry_count", "geometry_total", "use_geometry"}
_CONTENT_SKIP.update(prefix + key for key, *_ in graph.CHANNEL_INFO[1:] for prefix in ("reference_", "match_"))


@persistent
def clear_clipboard(_=None):
    _clipboard.clear()


def parent(layers, index):
    depth = layers[index].depth
    if depth:
        return next((i for i in range(index-1, -1, -1) if layers[i].depth < depth), -1)
    return -1


def clear_marks(mat):
    for layer in mat.spp_layers:
        if layer.marked:
            layer.marked = False


def mark(mat, index, interval=False):
    layers = mat.spp_layers
    start = mat.spp_index
    if not 0 <= index < len(layers) or not 0 <= start < len(layers):
        raise ValueError("Select a layer")
    if parent(layers, start) != parent(layers, index):
        raise ValueError("Choose layers in the same folder")
    if interval:
        clear_marks(mat)
        for i in range(min(start, index), max(start, index)+1):
            if layers[i].depth == layers[start].depth:
                layers[i].marked = True
    else:
        if not any(l.marked for l in layers) and start != index:
            layers[start].marked = True
        layers[index].marked = not layers[index].marked


def roots(mat):
    layers = mat.spp_layers
    selected = [i for i, l in enumerate(layers) if l.marked]
    if not selected and graph.selected(mat):
        selected = [mat.spp_index]
    if not selected:
        raise ValueError("Select a layer or folder first")
    if len({parent(layers, i) for i in selected}) != 1:
        raise ValueError("Select layers in one folder")
    return selected


def branch(mat):
    layers = mat.spp_layers
    indices = [i for r in roots(mat) for i in range(r, folders.end(layers, r))]
    if any(layers[i].source == "REBUILD" for i in indices):
        raise ValueError("Choose individual layers inside the reconstructed folder")
    return indices


def group(mat):
    layers = mat.spp_layers
    items = branch(mat)
    start = items[0]
    depth = layers[start].depth
    clear_marks(mat)
    mat.spp_ready = False
    try:
        # Move complete branches together. Earlier moves leave indices of
        # untouched later branches unchanged.
        for n, i in enumerate(items):
            if i != start+n:
                layers.move(i, start+n)
            layers[start+n].depth += 1
        layer = layers.add()
        layer.name = "Group"
        layer.depth = depth
        layer.folder = True
        layers.move(len(layers)-1, start)
        mat.spp_index = start
        mat.spp_target = "CONTENT"
        mat.spp_preview = False
    finally:
        mat.spp_ready = True
    graph.build(mat)


def solo_bounds(mat):
    if not mat.spp_solo:
        return None
    layers = mat.spp_layers
    index = next((i for i, l in enumerate(layers) if l.anchor_id == mat.spp_solo), -1)
    if index < 0:
        return None
    start = index
    parents = set()
    while index >= 0:
        parents.add(index)
        index = parent(layers, index)
    return start, folders.end(layers, start), parents


def is_visible(layer, i, solo):
    if solo is None:
        return layer.visible
    start, end, parents = solo
    return i in parents or (start < i < end and layer.visible)


def solo(mat, i):
    key = anchors.key(mat.spp_layers[i])
    mat.spp_solo = key if key != mat.spp_solo else ""
    graph.update(mat)


@dataclass
class Pixels:
    name: str
    rgba: np.ndarray
    color: bool
    floating: bool
    alpha: bool
    alpha_mode: str = "STRAIGHT"
    white: bool = False

    def image(self):
        values = self.rgba if self.floating else self.rgba.astype(np.float32) / 255
        image = graph.packed(self.name + " copy", values, color=self.color,
                             floating=self.floating, alpha=self.alpha)
        image.alpha_mode = self.alpha_mode
        if self.white:
            image["spp_white_mask"] = True
        return image


class Capture:
    def __init__(self):
        self.used = 0
        self.images = {}

    def reserve(self, count):
        self.used += count
        if self.used > _LIMIT:
            raise ValueError("Selection exceeds the 512 MiB clipboard limit. Copy smaller groups")

    def store(self, image):
        if not image:
            return None
        key = image.as_pointer()
        if key not in self.images:
            w, h = image.size
            self.reserve(w * h * (16 if image.is_float else 4))
            a = projection.rgba(image)
            if not image.is_float:
                a = np.rint(np.clip(a, 0, 1)*255).astype(np.uint8)
            self.images[key] = Pixels(image.name, a, image.colorspace_settings.name == "sRGB", image.is_float,
                                      image.depth in {32, 64, 128}, image.alpha_mode,
                                      bool(image.get("spp_white_mask", False)))
        return self.images[key]

    def props(self, row, skip=(), only=None):
        result = {}
        for prop in row.bl_rna.properties:
            key = prop.identifier
            if prop.is_readonly or prop.type == "COLLECTION" or key in skip or (only is not None and key not in only):
                continue
            value = getattr(row, key)
            if prop.type == "POINTER":
                if value and not isinstance(value, bpy.types.Image):
                    continue
                value = self.store(value)
            elif getattr(prop, "is_array", False):
                value = tuple(value)
            result[key] = value
        return result

    def mask(self, layer, anchors_in_copy):
        result = []
        for step in layer.masks:
            data = self.props(step)
            if step.anchor and step.anchor not in anchors_in_copy:
                # External mask links are evaluated now, before a cut or source edit.
                self.reserve(layer.mask.size[0]*layer.mask.size[1]*4)
                value = patterns.mask_pixels(anchors.value(layer, step, set()))
                px = np.rint(np.clip(value, 0, 1)*255).astype(np.uint8)
                data["image"] = Pixels(step.name, px, False, False, False)
                data["anchor"] = ""
            result.append(data)
        return result


def mask_data(layer):
    if not layer.mask:
        raise ValueError("This layer has no mask")
    capture = Capture()
    return [(capture.props(layer, only=_MASK), capture.mask(layer, set()))]


def copy(mat, kind):
    capture = Capture()
    layer = graph.selected(mat)
    if not layer:
        raise ValueError("Select a layer to copy")
    if kind == "MASK":
        rows = mask_data(layer)
    elif kind == "CONTENT":
        if layer.folder:
            raise ValueError("Select paint or fill content")
        rows = [(capture.props(layer, skip=_CONTENT_SKIP), [])]
    else:
        items = [mat.spp_layers[i] for i in branch(mat)]
        available = {l.anchor_id for l in items if l.anchor_id}
        rows = [(capture.props(l, skip=_SKIP), capture.mask(l, available)) for l in items]
    _clipboard[kind] = (mat.session_uid, rows)
    return len(rows)


def release(kind):
    _clipboard.pop(kind, None)


def restore(row, values, links, images):
    for key, value in values.items():
        if key in {"anchor_id", "anchor", "color_link"} and value:
            value = links.get(value, "")
        if isinstance(value, Pixels):
            if id(value) not in images:
                images[id(value)] = value.image()
            value = images[id(value)]
        setattr(row, key, value)


def paste(mat, kind):
    if kind not in _clipboard:
        raise ValueError("Copy " + {"MASK": "a mask", "CONTENT": "layer content", "LAYER": "a layer"}[kind] + " first")
    source, rows = _clipboard[kind]
    return paste_data(mat,kind,source,rows,mat.spp_index)


def paste_data(mat,kind,source,rows,destination):
    layers = mat.spp_layers
    target = layers[destination] if 0<=destination<len(layers) else None
    if kind != "LAYER" and not target:
        raise ValueError("Select a destination first")
    if kind == "CONTENT" and target.folder:
        raise ValueError("Select a paint layer or fill")
    links = {l["anchor_id"]: uuid.uuid4().hex for l, _ in rows if l.get("anchor_id")}
    start = len(layers)
    created = {}
    # Materialize every image before modifying the destination, so a memory
    # error cannot remove the user's current mask or content.
    try:
        for data, steps in rows:
            for record in [data, *steps]:
                for value in record.values():
                    if isinstance(value, Pixels) and id(value) not in created:
                        created[id(value)] = value.image()
    except Exception:
        for im in created.values():
            if not im.users:
                bpy.data.images.remove(im)
        raise
    mat.spp_ready = False
    try:
        where = destination if target else 0
        depth = target.depth if target else 0
        if kind == "LAYER" and target and target.folder and not target.folded:
            where += 1
            depth += 1
        for data, steps in rows:
            layer = layers.add() if kind == "LAYER" else target
            restore(layer, data, links, created)
            if kind != "CONTENT":
                layer.masks.clear()
                for values in steps:
                    restore(layer.masks.add(), values, links, created)
            if kind == "LAYER":
                if layer.source == "RECOVERED":
                    layer.source = ""
                layer.depth = data["depth"] - rows[0][0]["depth"] + depth
                if layer.depth == depth:
                    layer.name += " copy"
            if kind != "MASK" and source != mat.session_uid:
                layer.original_index = -1
                layer.original_uid = ""
                if layer.source in {"RECOVERED", "OTHER"}:
                    layer.source = ""
            if kind == "CONTENT":
                layer.projector = None
        if kind == "LAYER":
            for n in range(len(rows)):
                layers.move(start+n, where+n)
        mat.spp_index = where
        mat.spp_target = "MASK" if kind == "MASK" else "CONTENT"
        mat.spp_preview = False
        clear_marks(mat)
    except Exception:
        while len(layers) > start:
            layers.remove(len(layers)-1)
        raise
    finally:
        mat.spp_ready = True
    graph.build(mat)
    return len(rows)


def remove(mat):
    indices = branch(mat)
    for i in indices:
        anchors.release(mat.spp_layers[i])
    mat.spp_ready = False
    try:
        for i in reversed(indices):
            mat.spp_layers.remove(i)
        mat.spp_index = max(0, min(indices[0], len(mat.spp_layers)-1))
        mat.spp_preview = False
        mat.spp_target = "CONTENT"
        clear_marks(mat)
    finally:
        mat.spp_ready = True
    graph.build(mat)


ACTIONS = [("COPY", "Copy layers", "Copy selected branches and their images"),
           ("CUT", "Cut layers", "Copy selected branches and remove them from the stack"),
           ("PASTE", "Paste layers", "Insert an independent copy above the selection or inside the folder"),
           ("COPY_MASK", "Copy mask", "Copy the base mask and all its effects"),
           ("PASTE_MASK", "Paste into mask", "Replace the destination mask with an independent copy"),
           ("COPY_CONTENT", "Copy layer content", "Copy the paint or fill, leaving the mask behind"),
           ("PASTE_CONTENT", "Paste layer content", "Replace the paint and channels. Keep this mask and layer opacity"),
           ("GROUP", "Group layers", "Wrap selected sibling layers and folders in a new group"),
           ("CLEAR", "Clear selection", "Clear the extra marked layers"),
           ("DELETE", "Delete selected branches", "Remove marked layers and all their child layers"),
           ("SOLO", "Solo layer", "Show this layer and its folder path only, or restore visibility"),
           ("VISIBILITY", "Toggle layer", "Show or hide this layer. Alt-click to solo"),
           ("DUPLICATE", "Duplicate selection", "Duplicate this layer or the marked branches together")]


class SPP_OT_stack(bpy.types.Operator):
    bl_idname = "spp.stack"
    bl_label = "Painter Layer Stack"
    bl_options = {"UNDO"}
    action: EnumProperty(items=ACTIONS, options={"SKIP_SAVE"})
    index: IntProperty(default=-1, options={"SKIP_SAVE"})

    @classmethod
    def description(cls, context, props):
        return next(desc for k, label, desc in ACTIONS if k == props.action)

    @classmethod
    def poll(cls, context):
        ob = context.active_object
        return bool(ob and ob.type == "MESH" and ob.active_material and ob.active_material.spp_ready
                    and context.mode in {"OBJECT", "PAINT_TEXTURE"})

    def invoke(self, context, event):
        if self.action == "VISIBILITY" and event.alt:
            self.action = "SOLO"
        if self.action == "DELETE":
            return context.window_manager.invoke_confirm(self, event, title="Remove the selected layers and their contents?")
        return self.execute(context)

    def execute(self, context):
        from . import ui
        mat = context.active_object.active_material
        i = self.index if self.index >= 0 else mat.spp_index
        action = self.action
        kind = "MASK" if action.endswith("_MASK") else "CONTENT" if action.endswith("_CONTENT") else "LAYER"
        try:
            if action == "CLEAR":
                clear_marks(mat)
            elif action == "SOLO":
                solo(mat, i)
            elif action == "VISIBILITY":
                row = mat.spp_layers[i]
                if mat.spp_solo:
                    mat.spp_solo = ""
                    graph.update(mat)
                else:
                    row.visible = not row.visible
            elif action.startswith("COPY"):
                copy(mat, kind)
            elif action == "DUPLICATE":
                if not any(l.marked for l in mat.spp_layers):
                    return bpy.ops.spp.edit(action="DUPLICATE")
                prior = _clipboard.get(kind)
                try:
                    copy(mat, kind)
                    ui.end_paint(context)
                    paste(mat, kind)
                finally:
                    if prior:
                        _clipboard[kind] = prior
                    else:
                        release(kind)
            else:
                if action == "CUT":
                    copy(mat, kind)
                ui.end_paint(context)
                if action in {"CUT", "DELETE"}:
                    remove(mat)
                elif action == "GROUP":
                    group(mat)
                else:
                    paste(mat, kind)
            workspace.sync(context)
            return {"FINISHED"}
        except (ValueError, RuntimeError, IndexError, MemoryError) as exc:
            self.report({"WARNING"}, str(exc)[:190] or "Not enough memory to copy these layers")
            return {"CANCELLED"}


def menu(layout, mask=False):
    if mask:
        layout.operator("spp.stack", text="Copy mask", icon="COPYDOWN").action = "COPY_MASK"
        row = layout.row()
        row.enabled = "MASK" in _clipboard
        row.operator("spp.stack", text="Paste into mask", icon="PASTEDOWN").action = "PASTE_MASK"
        return
    for action, name, _ in ACTIONS:
        if action in {"COPY_MASK", "PASTE_MASK", "VISIBILITY", "DUPLICATE", "DELETE", "CLEAR"}:
            continue
        row = layout.row()
        if action.startswith("PASTE"):
            row.enabled = ("CONTENT" if action.endswith("CONTENT") else "LAYER") in _clipboard
        row.operator("spp.stack", text=name).action = action


def button_menu(self, context):
    if not workspace.dedicated(context):
        return
    op = getattr(context, "button_operator", None)
    if not op or op.bl_rna.identifier != "SPP_OT_target":
        return
    mat = context.active_object.active_material if context.active_object else None
    if not mat or not mat.spp_ready or not graph.selected(mat):
        return
    self.layout.separator()
    if op.index != mat.spp_index and op.index >= 0:
        sel = self.layout.operator("spp.target", text="Select this row first", icon="RESTRICT_SELECT_OFF")
        sel.index = op.index
        sel.part = op.part
        sel.paint = False
        return
    if op.part == "MASK":
        self.layout.menu("SPP_MT_mask", icon="MOD_MASK")
    self.layout.menu("SPP_MT_layer", icon="RENDERLAYERS")
