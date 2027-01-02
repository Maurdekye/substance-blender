"""Project identity, original layer outline and matched saved channels."""
from dataclasses import dataclass
from hashlib import sha256
from .archive import open_project
from .document import Document
from .scene import normalization, scene
from .textures import cache_sets, channel_flag, CHANNELS, pixels


@dataclass
class Project:
    archive: object
    surfaces: list
    materials: list
    sets: dict
    cache: dict
    normal: int
    version: int
    indexed: bool = False
    fingerprint: str = ""
    model_hash: str = ""
    placement: object = None

    def data(self, material, channel):
        return pixels(self.archive.dataset(self.cache[material.uid][channel]))

    def report(self):
        lines = [f"SPP document v{self.version}  |  {len(self.surfaces)} mesh parts",
                 "Saved images combine visible layers. Original stack listed top first.",
                 "This outline is for reference. Paint and fill edits live in Blender.",
                 "Mesh is a triangulated snapshot in Painter space, without bones or shape keys."]
        for mat in self.materials:
            data = self.sets[mat.uid]
            channels = self.cache.get(mat.uid,{})
            names = [CHANNELS.get(k,f"unsupported ({k})") for k in channels]
            lines += ["", data["sceneMaterialName"] + "  /  " + str(mat.uid),
                      "Saved maps: "+(", ".join(names) or "none (material fallback)")]
            if len(data.get("uvTiles",()))>1:
                lines.append("Multiple UV tiles. Choose Separate UV tiles on New mesh to read supported neighboring tiles.")
            for stack in data["stacks"]:
                flags = (channel_flag(x["type"],self.indexed) for x in stack["channels"])
                expected = [CHANNELS.get(k,str(k)) for k in flags if k not in channels]
                if expected:
                    lines.append("Uncached: "+", ".join(expected))
                for depth, layer in walk(stack["stack"]["items"]):
                    lines.append("    "*depth + describe(layer))
        return "\n".join(lines)


def walk(items, depth=0):
    for item in reversed(items):
        yield depth,item
        yield from walk((item.get("subStack") or {}).get("items",[]),depth+1)


def direct_actions(layer):
    """Some rows only carry a folder or a reference, with no local operations."""
    stack = layer.get("actions")
    if isinstance(stack,dict):
        return stack.get("items") or ()
    return ()


def describe(layer):
    tags = []
    if not layer.get("enabled",True):
        tags.append("hidden")
    if "subStack" in layer:
        tags.append("folder")
    if layer.get("maskActions"):
        tags.append("mask" if layer.get("maskEnabled") else "mask off")
    if layer.get("actions") is None and "subStack" not in layer:
        tags.append(layer.get("_class","Layer").removeprefix("DataLayer") or "Layer")
        tags.append("no local actions")
    for action in direct_actions(layer):
        tags.append(action["_class"].removeprefix("DataAction").replace("Group","Paint"))
    name = layer.get("label") or "(untitled)"
    return name + ("  ["+", ".join(dict.fromkeys(tags))+"]" if tags else "")


def load(archive):
    root = archive.group(archive.root)
    if "paint" not in root:
        raise ValueError("HDF5 file does not contain a Painter project")
    paint = archive.group(root["paint"])
    model = archive.dataset(paint["scene.assbin"])
    surfaces,materials = scene(model)
    try:
        placement = normalization(model)
    except ValueError:
        placement = None
    reader = Document(archive.dataset(paint["document.bin"], 128*1024*1024))
    doc = reader.parse()
    sets = {m["sceneMaterialUID"]:m for m in doc["materials"]}
    if any(m.uid not in sets for m in materials):
        raise ValueError("Embedded material does not match a texture set")
    indexed = reader.indexed_channels()
    return Project(archive,surfaces,materials,sets,cache_sets(archive,root,indexed),
                   doc["normalMapSyscoord"], reader.version, indexed, sha256(reader.data).hexdigest(),
                   sha256(model).hexdigest(),placement)
