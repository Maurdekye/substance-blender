"""Ray hits for the current viewport, in evaluated mesh coordinates.

Scene.ray_cast includes objects hidden by a local view. Build the ray once and
let Blender use the evaluated mesh acceleration structure on each visible mesh.
A visible non-Painter mesh still occludes anything behind it.
"""
from typing import NamedTuple

from mathutils import Vector


class Hit(NamedTuple):
    obj: object
    slot: int
    face: int
    point: Vector
    normal: Vector
    distance: float

    def material(self):
        if 0 <= self.slot < len(self.obj.material_slots):
            return self.obj.material_slots[self.slot].material
        return None


def line(region, view, xy):
    """World-space start, direction and reach, including orthographic near clipping."""
    x, y = 2*xy[0]/region.width-1, 2*xy[1]/region.height-1
    inverse = view.perspective_matrix.inverted()
    a = inverse @ Vector((x,y,-1,1))
    b = inverse @ Vector((x,y,1,1))
    origin = a.xyz/a.w
    if b.w <= 1e-12:
        # At high clip ratios the far plane can round to infinity.
        b = inverse @ Vector((x,y,0,1))
        return origin, (b.xyz/b.w-origin).normalized(), 1e30
    ray = b.xyz/b.w-origin
    return origin, ray.normalized(), ray.length


def cast(depsgraph, objects, origin, direction, reach=1e30):
    """Compare distances in world space, including for nonuniform and negative scales."""
    best = None
    for obj in objects:
        if obj.type != "MESH" or obj.display_type in {"WIRE", "BOUNDS"}:
            continue
        ev = obj.evaluated_get(depsgraph)
        try:
            inv = ev.matrix_world.inverted()
        except ValueError:
            continue
        local = inv.to_3x3() @ direction
        length = local.length
        if length < 1e-20 or not len(ev.data.polygons):
            continue
        start = inv @ origin
        ok, pos, normal, face = ev.ray_cast(start, local/length, distance=min(1e35, reach*length))
        if not ok or not 0 <= face < len(ev.data.polygons):
            continue
        distance = (pos-start).length/length
        if distance < reach or (not best and distance == reach):
            reach = distance
            best = Hit(obj,ev.data.polygons[face].material_index,face,pos,normal,distance)
    return best


def surface(context, xy):
    if not context.area or context.area.type != "VIEW_3D" or not context.region_data:
        raise ValueError("Point at the model in the 3D view")
    region = context.region
    if not (0 <= xy[0] < region.width and 0 <= xy[1] < region.height):
        return None
    return cast(context.evaluated_depsgraph_get(),context.visible_objects,
                *line(region,context.region_data,xy))


def selectable(context, obj):
    view = context.space_data if context.area and context.area.type == "VIEW_3D" else None
    return (obj == context.active_object or
            (not obj.hide_select and obj.visible_get(view_layer=context.view_layer,viewport=view)))
