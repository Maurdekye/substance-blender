"""Recover brush material values and their footprints without flattening color.

The first eight fields of a recorded command remain compatible with older
scenes. Only new records have a ninth field with channel values. Masks and
older scenes keep their single grayscale or RGB stream.
"""
import json
import math

from . import graph, patterns

OTHER = {k: (f, isinstance(default, tuple)) for k, _, f, default, _ in graph.CHANNEL_INFO[1:]}
ALL = sum(f for _, _, f, *_ in graph.CHANNEL_INFO)


def fields(action):
    """Return only supported material channels enabled for this brush action."""
    bits = int(action.get("channelTypes", ALL))
    if action["_class"] == "DataActionEraser":
        return {"erase": bits & ALL}
    values = {}
    for source in action.get("sourceColor", []):
        channels = int(source.get("channelTypes", 0)) & bits
        if source["_class"] == "DataSourceUniform":
            color = source.get("color") or ()
            for key, (flag, vector) in OTHER.items():
                if flag == channels and len(color) >= (3 if vector else 1) and all(math.isfinite(c) for c in color):
                    values[key] = list(color[:3]) if vector else float(color[0])
        elif source["_class"] == "DataSourceProcedural":
            params = {v.get("identifier"): v.get("value")
                      for v in (source.get("procedural") or {}).get("tweaks", [])}
            for key, name in (("rough", "roughness"), ("metal", "metallic")):
                value = params.get(name)
                if channels & OTHER[key][0] and isinstance(value, (int, float)) and math.isfinite(value):
                    values[key] = value
    return values


def extra(cmd):
    return cmd[8] if len(cmd) > 8 else {}


def in_color(cmd):
    meta = extra(cmd)
    return not meta.get("skip") and bool(meta.get("erase", 1) & 1)


def coverage_image(layer, key):
    return getattr(layer, "cover_" + key) if key in OTHER else None


def entries(cmds, key):
    """Choose strokes, including affecting erasers. Reuse paths instead of copying them."""
    flag, vector = OTHER[key]
    stream, indices, inks = [], [], []
    for i, cmd in enumerate(cmds):
        meta = extra(cmd)
        if key in meta:
            value = meta[key]
            rgb = tuple(value) if vector else (value,) * 3
            inks.append(rgb)
        elif meta.get("erase", 0) & flag:
            rgb = None
        else:
            continue
        stream.append([cmd[0], rgb, *cmd[2:8]])
        indices.append(i)
    return stream, tuple(indices), inks


def apply(target, row, layer, size, commands=None):
    """Build a separate coverage image only when a channel's strokes differ.

    A uniform brush value is an editable slider. Several values on one
    channel produce an image. Erasers can be restricted to a subset of
    channels. A color-only fill cannot enlarge another channel's footprint.
    """
    from . import replay
    if commands is None:
        commands = json.loads(row.paint_ops)
    channels = {key for cmd in commands for key in extra(cmd) if key in OTHER}
    if not channels:
        return 0
    color = tuple(i for i, cmd in enumerate(commands) if in_color(cmd))
    covered = {}
    count = 0
    for key, (flag, vector) in OTHER.items():
        if key not in channels:
            continue
        stream, indices, inks = entries(commands, key)
        if not inks:
            continue
        same = layer.paint is not None and indices == color
        constant = all(v == inks[0] for v in inks)
        if constant and same:
            pixels = None
        elif constant and indices in covered:
            pixels = covered[indices]
        else:
            pixels = replay.replay(target, stream, size, inputs=row.inputs, data=key != "glow")
            if pixels is None or not pixels[:, :, 3].any():
                continue
            if constant and not same:
                covered[indices] = pixels[:, :, 3].copy()
        if not same:
            alpha = pixels if pixels.ndim == 2 else pixels[:, :, 3]
            image = graph.packed(layer.name + " • " + key + " strokes", patterns.mask_pixels(alpha))
            setattr(layer, "cover_" + key, image)
        if constant:
            setattr(layer, key, inks[0] if vector else inks[0][0])
        else:
            pixels[:, :, 3] = 1
            image = graph.packed(layer.name + " • " + key, pixels, color=key == "glow",
                                 floating=key in {"height", "normal"})
            setattr(layer, "map_" + key, image)
        if key == "height":
            layer.blend_height = "ADD" if "strength_height" not in row else "MIX"
        if key == "normal" and "strength_normal" not in row:
            layer.blend_normal = "RNM"
        setattr(layer, "use_" + key, True)
        count += 1
    return count


def draw(layout, layer, key, label, controls):
    if coverage_image(layer, key):
        row = layout.row(align=True)
        op = row.operator("spp.channel", text=label + " strokes", icon="BRUSH_DATA")
        op.channel, op.action = key, "COVER"
        op = row.operator("spp.channel", text="", icon="UNLINKED")
        op.channel, op.action = key, "SHARE"
    elif key in OTHER:
        op = controls.operator("spp.channel", text="", icon="MOD_MASK")
        op.channel, op.action = key, "SPLIT"
