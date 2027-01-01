"""In a trusted Painter Python console, run runpy.run_path(...)['run'](case).

A second invocation with check_export=True opens a copy of Blender's result.
Never close or save a pre-existing session. Use only your own generated cases.
"""
from hashlib import sha256
import json
from pathlib import Path
import shutil


def fingerprint(path):
    h = sha256()
    with path.open("rb") as f:
        for block in iter(lambda:f.read(2**20),b""):
            h.update(block)
    return h.hexdigest()


def render(sp,folder,set_name):
    preset = "SPP comparison"
    channels = [{"srcChannel":c,"destChannel":c,"srcMapType":"documentMap",
                 "srcMapName":"baseColor"} for c in "RGB"]
    params = {"fileFormat":"png","sizeLog2":8,"bitDepth":"8",
              "paddingAlgorithm":"passthrough","dithering":False}
    config = {"exportPath":folder.as_posix(),"exportShaderParams":False,
              "defaultExportPreset":preset,"exportList":[{"rootPath":set_name}],
              "exportPresets":[{"name":preset,"maps":[{"fileName":"appearance",
                  "channels":channels,"parameters":params}]}]}
    result = sp.export.export_project_textures(config)
    if result.status!=sp.export.ExportStatus.Success:
        raise RuntimeError(result.message)
    if not (folder/"appearance.png").is_file():
        raise RuntimeError("Expected one origin tile and a single appearance.png")


def run(case,check_export=False):
    import substance_painter as sp
    if sp.project.is_open() or sp.project.is_busy():
        raise RuntimeError("Close the current project and wait for Painter to finish first")
    folder = Path(case).resolve()
    info = json.loads((folder/"case.json").read_text(encoding="utf8"))
    source = "blender.spp" if check_export else "source.spp"
    for name in (source,"stamp.png","mask.png"):
        if fingerprint(folder/name)!=info["sha256"][name]:
            raise ValueError("Comparison input changed: "+name)
    out = folder/("reopened" if check_export else "painter")
    out.mkdir(exist_ok=False)
    path = out/"working.spp"
    with (folder/source).open("rb") as i,path.open("xb") as o:
        shutil.copyfileobj(i,o,length=2**20)

    def check():
        current = sp.project.file_path()
        if not current or Path(current).resolve()!=path:
            raise RuntimeError("Reference project is no longer active")

    def save():
        check()
        out_file = out/"result.spp"
        if out_file.exists():
            raise FileExistsError(out_file)
        sp.project.save_as_copy(out_file.as_posix(),sp.project.ProjectSaveMode.Full)
        print("Saved comparison project",out_file)

    def export():
        check()
        stack = sp.textureset.Stack.from_name(info["set"])
        first = sp.layerstack.get_root_layer_nodes(stack)[0]
        if first.get_name()!=info["layer"] or not first.has_mask():
            raise ValueError("Missing top fill or mask after opening")
        render(sp,out,info["set"])
        sp.project.execute_when_not_busy(save)

    def edit():
        check()
        stack = sp.textureset.Stack.from_name(info["set"])
        ch = sp.textureset.ChannelType.BaseColor
        if ch not in stack.all_channels():
            raise ValueError("Reference stack requires Base Color")
        usage = sp.resource.Usage.TEXTURE
        color = sp.resource.import_project_resource((folder/"stamp.png").as_posix(),usage)
        mask = sp.resource.import_project_resource((folder/"mask.png").as_posix(),usage)
        ls = sp.layerstack
        layer = ls.insert_fill(ls.InsertPosition.from_textureset_stack(stack))
        layer.set_name(info["layer"])
        layer.set_source(ch,color.identifier())
        layer.active_channels = {ch}
        layer.add_mask(ls.MaskBackground.Black)
        pos = ls.InsertPosition.inside_node(layer,ls.NodeStack.Mask)
        ls.insert_fill(pos).set_source(None,mask.identifier())
        sp.project.execute_when_not_busy(export)

    sp.project.open(path.as_posix())
    sp.project.execute_when_not_busy(export if check_export else edit)
