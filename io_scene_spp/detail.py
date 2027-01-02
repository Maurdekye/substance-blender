"""Optional per-channel residuals for an editable rebuild.

Each unlit comparison samples the initial reconstructed folder in linear
space. Follow Edits fades this difference on changed pixels. Unchanged
pixels keep the saved appearance, including unsupported details.
"""
import bpy
from bpy.props import EnumProperty

from . import graph


# Keep a small dead zone for the initial bake and interpolation at edges.
# The same thresholds drive the 3D material and 2D compositor.
FADE_START = .025
FADE_END = .25


def baseline(key):
    # Preserve the first color-only implementation in old .blend files.
    return "reference" if key == "color" else "reference_" + key


def strength(key):
    return "match" if key == "color" else "match_" + key


def remember_preview(layer):
    """Only the untouched automatic display correction belongs to the preview."""
    from .spp_bridge import image_id
    layer["spp_preview_matches"] = {
        k:image_id(ref) for k,*_ in graph.CHANNEL_INFO if (ref:=getattr(layer,baseline(k)))}


def preview_mode(layer,verify=False):
    if not layer.retain_detail:
        return None
    refs = {k:ref for k,*_ in graph.CHANNEL_INFO if (ref:=getattr(layer,baseline(k)))}
    if not refs:
        return None
    expected = layer.get("spp_preview_matches")
    if not hasattr(expected,"keys") or set(expected.keys())!=set(refs):
        return "CUSTOM"
    if any(getattr(layer,strength(k))!=1 or ref.is_dirty for k,ref in refs.items()):
        return "CUSTOM"
    if verify:
        from .spp_bridge import image_id
        if any(image_id(image)!=expected[k] for k,image in refs.items()):
            return "CUSTOM"
    return "AUTO"


def candidates(mat, layer):
    if layer and layer.folder and layer.source == "REBUILD":
        for key, label, flag, *_ in graph.CHANNEL_INFO:
            if graph.get_image(mat, flag):
                yield key, label, bool(getattr(layer, baseline(key)))


def socket(tree, layer, p, key, flag, row, raw, x, add, link):
    ref = getattr(layer, baseline(key))
    cache = tree.nodes.get(f"SPP Cache {flag}")
    if not ref or not cache or not cache.image:
        return raw
    tag = "" if key == "color" else " " + key
    y = 2650 + row * 330
    old = add("TexImage", p + "reference" + tag, x-330, y, "Frozen reconstruction")
    old.image = ref
    delta = add("MixRGB", p + "difference" + tag, x, y, "Saved minus reconstructed")
    delta.blend_type = "SUBTRACT"
    delta.inputs[0].default_value = 1
    link(cache.outputs["Color"], delta.inputs[1])
    link(old.outputs["Color"], delta.inputs[2])
    result = add("MixRGB", p + "correction" + tag, x+230, y, "Saved detail • " + key)
    result.blend_type = "ADD"
    # Height is signed and can exceed one. Emission can be HDR.
    result.use_clamp = key not in {"height", "glow"}
    link(raw, result.inputs[1])
    link(delta.outputs[0], result.inputs[2])
    if layer.follow_edits:
        distance = add("VectorMath", p+"edit distance"+tag, x-120, y-140)
        distance.operation = "DISTANCE"
        link(raw,distance.inputs[0])
        link(old.outputs["Color"],distance.inputs[1])
        fade = add("MapRange",p+"edit fade"+tag,x+90,y-160)
        fade.interpolation_type = "SMOOTHSTEP"
        link(distance.outputs["Value"],fade.inputs[0])
        for i,value in enumerate((FADE_START,FADE_END,1.,0.),1):
            fade.inputs[i].default_value = value
        weight = add("Math",p+"edit weight"+tag,x+300,y-150)
        weight.operation = "MULTIPLY"
        link(fade.outputs[0],weight.inputs[0])
        link(weight.outputs[0],result.inputs[0])
    return result.outputs[0]


def set_correction(nodes, layer, p, key):
    tag = "" if key == "color" else " " + key
    correction = nodes.get(p + "correction" + tag)
    if correction:
        weight = nodes.get(p+"edit weight"+tag)
        socket = weight.inputs[1] if weight else correction.inputs[0]
        socket.default_value = getattr(layer, strength(key)) if layer.retain_detail else 0


def assign(mat, layer, images):
    """Commit a complete batch or revert to the prior graph."""
    previous = {key: getattr(layer, baseline(key)) for key in images}
    was_enabled = layer.retain_detail
    try:
        mat.spp_ready = False
        for key, image in images.items():
            setattr(layer, baseline(key), image)
        layer.retain_detail = True
        mat.spp_ready = True
        graph.build(mat)
        if "spp_preview_matches" in layer:
            del layer["spp_preview_matches"]
    except Exception:
        mat.spp_ready = False
        for key, image in previous.items():
            setattr(layer, baseline(key), image)
        layer.retain_detail = was_enabled
        mat.spp_ready = True
        graph.build(mat)
        raise


def capture(context, mat, keys, *, fast=False):
    from .exporter import baker
    layer = graph.selected(mat)
    available = {k for k, _, ready in candidates(mat, layer) if not ready}
    if not keys or not set(keys) <= available:
        raise ValueError("Select a rebuilt folder with unmatched saved channels")
    size = int(layer.get("resolution", int(mat.spp_rebuild_size)))
    if size not in (256, 512, 1024, 2048, 4096):
        raise ValueError("Unsupported baseline size")
    # Avoid silently retaining gigabytes of extra packed float images.
    if size * size * 16 * len(keys) > 512 * 1024 * 1024:
        raise ValueError("Use the current channel option, or rebuild with a lower resolution")
    images = {}
    try:
        if fast:
            from . import quick_match
            batch = quick_match.reader(mat,size)
        else:
            batch = baker(context,mat,size)
        with batch as read:
            for key in keys:
                pixels = read(key, folder=mat.spp_index)
                pixels[:, :, 3] = 1
                images[key] = graph.packed(mat.spp_set + " • Baseline " + key, pixels, floating=True)
                del pixels
        assign(mat, layer, images)
    except Exception:
        for image in images.values():
            if not image.users:
                bpy.data.images.remove(image)
        raise


def initial(context,mat,mode):
    """Set up one matched graph before the first update of the new stack."""
    layer = graph.selected(mat)
    keys = [k for k,_,ready in candidates(mat,layer) if not ready]
    if not keys:
        return None
    fast = mode=="FAST" and not bpy.app.background and context.window is not None
    if fast:
        try:
            capture(context,mat,keys,fast=True)
        except (ImportError,AttributeError,RuntimeError,ValueError,MemoryError,TypeError,OverflowError):
            fast = False
    if not fast:
        capture(context,mat,keys)
    remember_preview(layer)
    return "FAST" if fast else "CPU"


class SPP_OT_match_channels(bpy.types.Operator):
    bl_idname = "spp.match_channels"
    bl_label = "Match Saved Channels"
    bl_description = "Capture a frozen difference before editing the rebuilt folder. Edits can leave ghost details"
    bl_options = {"UNDO"}
    action: EnumProperty(items=[
        ("ALL", "Match remaining channels", "Match all saved channels without a baseline"),
        ("CURRENT", "Match current channel", "Use the channel selected above the layer stack"),
        ("REMOVE", "Remove corrections", "Keep edited layers and release the saved differences")],
        options={"SKIP_SAVE"})

    @classmethod
    def poll(cls, context):
        ob = context.active_object
        mat = ob.active_material if ob and ob.type == "MESH" else None
        return bool(mat and mat.spp_ready and context.mode == "OBJECT"
                    and any(candidates(mat, graph.selected(mat))))

    @classmethod
    def description(cls, context, props):
        if props.action == "REMOVE":
            return "Keep all layer edits and remove the frozen channel corrections"
        return cls.bl_description

    def execute(self, context):
        mat = context.active_object.active_material
        layer = graph.selected(mat)
        entries = list(candidates(mat, layer))
        try:
            if self.action == "REMOVE":
                assign(mat, layer, {key: None for key, _, ready in entries if ready})
                return {"FINISHED"}
            keys = [key for key, _, ready in entries if not ready and
                    (self.action == "ALL" or key == mat.spp_layer_channel)]
            capture(context, mat, keys)
            self.report({"INFO"}, f"Matched {len(keys)} saved channel(s). Reduce correction if old details remain.")
            return {"FINISHED"}
        except Exception as exc:
            self.report({"WARNING"}, str(exc)[:180])
            return {"CANCELLED"}


def draw(layout, mat, layer):
    items = list(candidates(mat, layer))
    if not items:
        return
    pending = [(k, label) for k, label, ready in items if not ready]
    if pending:
        op = layout.operator("spp.match_channels", text="Match saved channels", icon="IMAGE_DATA")
        op.action = "ALL"
        for key, label in pending:
            if key == mat.spp_layer_channel:
                if key == "color":
                    layout.operator("spp.match_color", text="Match Base Color only")
                else:
                    layout.operator("spp.match_channels", text="Match " + label + " only").action = "CURRENT"
        layout.label(text="Capture before editing the folder", icon="INFO")
    if len(pending) != len(items):
        row = layout.row(align=True)
        row.prop(layer, "retain_detail", text="Saved detail", toggle=True)
        row.operator("spp.match_channels", text="", icon="X").action = "REMOVE"
        if layer.retain_detail:
            layout.prop(layer,"follow_edits")
            for key, label, ready in items:
                if ready:
                    layout.prop(layer, strength(key), text=label, slider=True)
            layout.label(text="Lower if old details remain", icon="INFO")
