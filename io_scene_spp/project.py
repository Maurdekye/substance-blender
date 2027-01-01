"""Project identity, original layer outline and matched saved channels."""
from dataclasses import dataclass
from .archive import open_project
from .document import Document
from .scene import scene
from .textures import cache_sets, CHANNELS, pixels


@dataclass
class Project:
    archive: object
    surfaces: list
    materials: list
    sets: dict
    cache: dict
    normal: int
    version: int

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
            for stack in data["stacks"]:
                expected = [CHANNELS.get(x["type"],str(x["type"])) for x in stack["channels"]
                            if x["type"] not in channels]
                if expected:
                    lines.append("Uncached: "+", ".join(expected))
                for depth, layer in walk(stack["stack"]["items"]):
                    lines.append("    "*depth + describe(layer))
        return "\n".join(lines)


def walk(items, depth=0):
    for item in reversed(items):
        yield depth,item
        yield from walk((item.get("subStack") or {}).get("items",[]),depth+1)


def describe(layer):
    tags = []
    if not layer.get("enabled",True):
        tags.append("hidden")
    if "subStack" in layer:
        tags.append("folder")
    if layer.get("maskActions"):
        tags.append("mask" if layer.get("maskEnabled") else "mask off")
    for action in layer["actions"]["items"]:
        tags.append(action["_class"].removeprefix("DataAction").replace("Group","Paint"))
    name = layer["label"] or "(untitled)"
    return name + ("  ["+", ".join(dict.fromkeys(tags))+"]" if tags else "")


def load(archive):
    root = archive.group(archive.root)
    if "paint" not in root:
        raise ValueError("HDF5 file does not contain a Painter project")
    paint = archive.group(root["paint"])
    surfaces,materials = scene(archive.dataset(paint["scene.assbin"]))
    reader = Document(archive.dataset(paint["document.bin"], 128*1024*1024))
    doc = reader.parse()
    sets = {m["sceneMaterialUID"]:m for m in doc["materials"]}
    if any(m.uid not in sets for m in materials):
        raise ValueError("Embedded material does not match a texture set")
    return Project(archive,surfaces,materials,sets,cache_sets(archive,root),
                   doc["normalMapSyscoord"], reader.version)
