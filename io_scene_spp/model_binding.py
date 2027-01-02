"""Tie a Blender mesh to specific records in one source scene."""
from hashlib import sha256
import json
import uuid

import numpy as np

from .mesh_capture import field
from . import uv_tiles


MODEL = "_spp_model_link"
DETAILS = "_spp_mesh_details"
POINT = ".spp_vertex"


def color_attributes(mesh,parts):
    indices = set().union(*(part.color_sets for part in parts))
    for index in sorted(indices):
        values = np.concatenate([p.color_sets[index] if index in p.color_sets else
                                 np.ones((len(p.vertices),4),np.float32) for p in parts])
        name = "Color" if not index else "Color."+str(index).zfill(3)
        layer = mesh.color_attributes.new(name=name,type="FLOAT_COLOR",domain="POINT")
        layer.data.foreach_set("color",values.ravel())


def topology(mesh):
    marker = mesh.attributes.get(POINT)
    if not marker or marker.data_type!="INT" or marker.domain!="POINT":
        raise ValueError("Missing original vertex mapping")
    h = sha256()
    for data,key in ((marker.data,"value"),(mesh.loops,"vertex_index"),
                     (mesh.polygons,"loop_start"),(mesh.polygons,"material_index")):
        values = field(data,key,kind=np.int32)
        h.update(len(values).to_bytes(8,"little"))
        h.update(values)
    return h.hexdigest()


def begin(report,project,restore):
    if restore and not project.placement:
        raise ValueError("The model has no recognized original bounds. Turn off Restore model placement")
    report[MODEL] = uuid.uuid4().hex
    report["spp_model_hash"] = project.model_hash
    report["spp_restore_space"] = bool(restore)
    if restore:
        report.write("\nThe imported objects use the recorded model center and scale.")


def attach(report,project,obj,ids):
    mesh = obj.data
    marker = mesh.attributes.new(POINT,"INT","POINT")
    marker.data.foreach_set("value",np.arange(1,len(mesh.vertices)+1,dtype=np.int32))
    obj[MODEL] = report[MODEL]
    mesh[DETAILS] = json.dumps({
        "parts":ids,
        "topology":topology(mesh),
        "uv":[layer.name for layer in mesh.uv_layers],
        "colors":[layer.name for layer in mesh.color_attributes],
        "sets":[m.spp_uid for m in mesh.materials],
        "tiles":[uv_tiles.location(m) for m in mesh.materials]
                if any(uv_tiles.ATTR in m for m in mesh.materials) else [],
    },separators=(",",":"))
    if report["spp_restore_space"]:
        center,radius = project.placement
        obj.location = center
        obj.scale = (radius,)*3
    mesh.update()


def bound(context,report):
    token = report.get(MODEL)
    if not token or not report.get("spp_model_hash"):
        raise ValueError("Reimport as New mesh or Separate objects to include mesh edits")
    for obj in context.scene.objects:
        if obj.type=="MESH" and obj.get(MODEL)==token:
            raw = obj.data.get(DETAILS)
            if not isinstance(raw,str) or len(raw)>4*1024**2:
                raise ValueError(obj.name+" • missing original mesh mapping")
            info = json.loads(raw)
            if not isinstance(info,dict) or not isinstance(info.get("parts"),list):
                raise ValueError(obj.name+" • invalid part index")
            expected = info["sets"]
            if len(expected)!=len(obj.material_slots) or any(
                    not s.material or s.material.spp_report!=report or s.material.spp_uid!=uid
                    for uid,s in zip(expected,obj.material_slots)):
                raise ValueError(obj.name+" • material slots changed. Use New project from model")
            if info.get("tiles") and info["tiles"]!=[list(uv_tiles.location(s.material)) for s in obj.material_slots]:
                raise ValueError(obj.name+" • UV tile order changed. Use New project from model")
            yield obj,info
