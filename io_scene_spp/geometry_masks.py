"""Named geometry selections are independent of paint masks and their effects."""
import json

import numpy as np

from . import graph, padding, patterns, region_components, region_raster, topology


def rule(default,exceptions=()):
    return json.dumps([bool(default),list(dict.fromkeys(exceptions))],separators=(",",":"))


def parse(value):
    if not value:
        return True,()
    if not isinstance(value,str) or len(value)>4_194_304:
        raise ValueError("Invalid mesh selection")
    raw = json.loads(value)
    if not isinstance(raw,list) or len(raw)!=2:
        raise ValueError("Invalid mesh selection")
    default,exceptions = raw
    if (not isinstance(default,bool) or not isinstance(exceptions,list) or len(exceptions)>10000
            or not all(isinstance(n,str) for n in exceptions)):
        raise ValueError("Invalid mesh names")
    return default,tuple(exceptions)


def record(row,source):
    if source.get("geometryMaskType")==1:
        row["mesh_rule"] = rule(source.get("enabledMeshDefault",True),
                                (e["value"] for e in source.get("enabledMeshList",())))
        row["mesh_on"] = bool(source.get("enabledGeometryMask",True))


def include(names,value):
    default,items = parse(value)
    flip = frozenset(items)
    return [default != (n in flip) for n in names]


def change(names,value,action,index=-1):
    if action=="ALL":
        return rule(True)
    if action=="NONE":
        return rule(False)
    default,items = parse(value)
    if action=="INVERT":
        return rule(not default,items)
    if action in {"TOGGLE","ONLY","EXCEPT"}:
        if not 0<=index<len(names):
            raise ValueError("This mesh is no longer available")
        name = names[index]
        if action=="TOGGLE":
            return rule(default,[n for n in items if n!=name] if name in items else [*items,name])
        return rule(action=="EXCEPT",[name])
    raise ValueError("Choose a mesh selection action")


def catalog(target):
    """One label per loop triangle, in the same order as the projection UVs."""
    if hasattr(target,"mesh_catalog"):
        return target.mesh_catalog
    mesh,slot = target.mesh,target.slot
    ids = topology.face_ids(mesh,slot)
    if len(ids)!=len(target.uv):
        raise ValueError("The UV layout has changed")
    parts = topology.labels(mesh,ids,topology.PART)
    stored = mesh.get("spp_part_names")
    if parts is not None and stored:
        labels = json.loads(stored)
        if not isinstance(labels,list) or not all(isinstance(k,str) for k in labels):
            raise ValueError("Invalid recorded mesh names")
        known = np.unique(parts)
        raw = {int(i):labels[i-1] if 0<i<=len(labels) else "New faces" for i in known}
        names = tuple(dict.fromkeys(raw.values()))
        rank = {name:i+1 for i,name in enumerate(names)}
        lut = np.array([rank[raw[int(i)]] for i in known],np.int32)
        index = lut[np.searchsorted(known,parts)]
    else:
        # A joined Blender mesh has no source part table. Keep each connected
        # surface separate, ignoring ordinary seams and split shading normals.
        roots = region_components.connected(region_components.weld(target.co))
        unique,inverse = np.unique(roots,return_inverse=True)
        if len(unique)>10000:
            raise ValueError("Too many disconnected mesh parts")
        index = inverse.astype(np.int32)+1
        names = tuple("Part "+str(i+1) for i in range(len(unique))) if len(unique)>1 else (mesh.name,)
    target.mesh_catalog = names,index
    return names,index


def raster(target,size):
    """Raster once per texture set. Dilate the nearest part into unused UV space."""
    cached = getattr(target,"mesh_raster",None)
    if cached is not None and cached.shape==(size,size):
        return cached
    _,ids = catalog(target)
    values = np.broadcast_to(ids[:,None],(len(ids),3))
    labels = np.rint(region_raster.positions(target.uv,values,size)).astype(np.int32)
    occupied = labels>0
    if occupied.any() and not occupied.all():
        flat = labels.ravel()
        for dest,src in padding.border(occupied,size):
            flat[dest] = flat[src]
    target.mesh_raster = labels
    return labels


def assign(target,layer,size,value,enabled=True):
    """Prepare the new map before changing the layer. Preserve the old ink."""
    names,_ = catalog(target)
    selected = include(names,value)
    count = sum(selected)
    image = None
    if count==0:
        image = graph.make_image(layer.name+" • No parts",1,0)
    elif count<len(names):
        lut = np.array([False,*selected],np.float32)
        image = graph.packed(layer.name+" • Geometry",patterns.mask_pixels(lut[raster(target,size)]))
    layer.geometry_rule = value
    layer.geometry_count = count
    layer.geometry_total = len(names)
    layer.use_geometry = enabled
    layer.geometry = image


def restore(target,layer,row,size,notes):
    if "mesh_rule" not in row:
        return
    names,_ = catalog(target)
    value = row["mesh_rule"]
    _,items = parse(value)
    if not target.mesh.get("spp_part_names") or not set(items).issubset(names):
        notes.append("Check geometry names")
    assign(target,layer,size,value,bool(row.get("mesh_on",True)))


def matches_source(layer):
    _,items = parse(layer.geometry_rule)
    if not items:
        return True
    raw = layer.id_data.get("spp_part_names")
    return bool(raw and set(items).issubset(json.loads(raw)))


def write(factory,result,layer):
    """Keep the source UV tile list when switching to a mesh name mask."""
    default,items = parse(layer.geometry_rule)
    result["geometryMaskType"] = 1
    result["enabledGeometryMask"] = bool(layer.use_geometry)
    result["enabledMeshDefault"] = default
    result["enabledMeshList"] = [factory.make("ByteArrayBox",value=name) for name in items]


# Restrict the native texture-paint raycast. Keep the original polygon flags
# on the mesh, so undo and saving during a stroke preserve the restoration data.
_HIDE = ".spp_excluded_original_hide"
_SELECT = ".spp_excluded_original_select"
_OLD = "_spp_excluded_face_mask"


def paint_rules(mat):
    depth = None
    for i in range(min(mat.spp_index,len(mat.spp_layers)-1),-1,-1):
        layer = mat.spp_layers[i]
        if depth is None or layer.depth<depth:
            if layer.geometry and layer.use_geometry and layer.geometry_rule:
                yield layer.geometry_rule
            depth = layer.depth
            if not depth:
                break


def restore_faces(mesh):
    if _OLD not in mesh:
        return
    flags = np.empty(len(mesh.polygons),bool)
    for name,key in ((_HIDE,"hide"),(_SELECT,"select")):
        attr = mesh.attributes.get(name)
        if attr and attr.domain=="FACE" and attr.data_type=="BOOLEAN":
            attr.data.foreach_get("value",flags)
            mesh.polygons.foreach_set(key,flags)
            mesh.attributes.remove(mesh.attributes[name])
    mesh.use_paint_mask = bool(mesh[_OLD])
    del mesh[_OLD]
    mesh.update()


def restrict_faces(obj,mat,enabled):
    mesh = obj.data
    rules = list(paint_rules(mat)) if enabled else []
    if not rules:
        restore_faces(mesh)
        return
    if mesh.users>1 or mesh.library:
        raise ValueError("Make the mesh single-user before hiding excluded parts")
    from . import replay
    target = replay.Target(obj)
    names,ids = catalog(target)
    if mat.spp_original_pose and mat.spp_recording and not mesh.get("spp_part_names"):
        raise ValueError("Hide excluded parts on the original project mesh")
    allowed = np.ones(len(names),bool)
    for value in rules:
        allowed &= include(names,value)
    faces = topology.face_ids(mesh,obj.active_material_index)
    hide = np.zeros(len(mesh.polygons),bool)
    hide[faces] = ~allowed[ids-1]
    if _OLD not in mesh:
        if mesh.attributes.get(_HIDE) or mesh.attributes.get(_SELECT):
            raise ValueError("Reserved geometry selection attributes already exist")
        mesh[_OLD] = mesh.use_paint_mask
        for name,key in ((_HIDE,"hide"),(_SELECT,"select")):
            saved = np.empty_like(hide)
            mesh.polygons.foreach_get(key,saved)
            attr = mesh.attributes.new(name,"BOOLEAN","FACE")
            attr.data.foreach_set("value",saved)
    original = np.empty_like(hide)
    mesh.attributes[_HIDE].data.foreach_get("value",original)
    hide |= original
    selected = np.zeros_like(hide)
    selected[faces] = True
    mesh.use_paint_mask = True
    mesh.polygons.foreach_set("select",selected & ~hide)
    mesh.polygons.foreach_set("hide",hide)
    mesh.update()
