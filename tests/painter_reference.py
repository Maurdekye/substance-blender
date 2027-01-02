"""In a trusted Painter Python console, run runpy.run_path(...)['run'](case).

A second invocation with check_export=True opens a copy of Blender's result.
Use run_batch(parent) for every generated case in a clean, dedicated session.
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


def inspect_case(folder,files):
    manifest = folder/"case.json"
    if manifest.resolve().parent!=folder or manifest.stat().st_size>65536:
        raise ValueError("Invalid case manifest")
    info = json.loads(manifest.read_text(encoding="utf8"))
    for name in files:
        path = folder/name
        if path.resolve().parent!=folder or fingerprint(path)!=info["sha256"][name]:
            raise ValueError("Comparison input changed: "+name)
    return info


def run(case,check_export=False):
    """Leave one checked project open for inspection."""
    import substance_painter as sp
    _run(sp,Path(case).resolve(),check_export)


def _run(sp,folder,check_export,finished=None):
    if sp.project.is_open():
        raise RuntimeError("Close the current project first")
    source = "blender.spp" if check_export else "source.spp"
    info = inspect_case(folder,(source,"stamp.png","mask.png"))
    out = folder/("reopened" if check_export else "painter")
    out.mkdir(exist_ok=False)
    path = out/"working.spp"
    with (folder/source).open("rb") as i,path.open("xb") as o:
        shutil.copyfileobj(i,o,length=2**20)

    def check(expected=path):
        if not sp.project.is_open():
            raise RuntimeError("Reference project is no longer open")
        current = sp.project.file_path()
        if not current or Path(current).resolve()!=expected or not sp.project.is_in_edition_state():
            raise RuntimeError("Reference project is no longer active")

    def save():
        check()
        out_file = out/"result.spp"
        if out_file.exists():
            raise FileExistsError(out_file)
        mode = sp.project.ProjectSaveMode.Full
        if finished is None:
            sp.project.save_as_copy(out_file.as_posix(),mode)
            print("Saved comparison project",out_file)
            return

        def finish():
            check(out_file)
            if not out_file.is_file() or not out_file.stat().st_size or sp.project.needs_saving():
                raise RuntimeError("Leaving the unsaved or incomplete project open")
            if not (out/"appearance.png").is_file():
                raise RuntimeError("Missing project appearance")
            sp.project.close()
            if sp.project.is_open():
                raise RuntimeError("Wait for the current project to close")
            print("Saved comparison project",out_file)
            finished()

        # Batch work can close only a freshly saved output which reports no
        # pending edits. Never discard unsaved changes with project.close().
        sp.project.save_as(out_file.as_posix(),mode)
        sp.project.execute_when_not_busy(finish)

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



def run_batch(parent):
    """Perform both native passes on every test copy. Stop on the first error."""
    import substance_painter as sp
    return _batch(sp,Path(parent).resolve())


def _batch(sp,parent):
    if sp.project.is_open():
        raise RuntimeError("Start the comparison in a dedicated, empty session")
    folders = sorted(p.parent for p in parent.glob("*/case.json"))
    if not folders:
        raise ValueError("Choose the parent directory containing generated cases")
    jobs = []
    # Refuse an incomplete set of inputs or a collision before opening anything.
    for folder in folders:
        if folder.resolve()!=folder:
            raise ValueError("Use local case directories")
        info = inspect_case(folder,("source.spp","blender.spp","stamp.png","mask.png","expected.png"))
        if folder.name!=info["sha256"]["source.spp"]:
            raise ValueError("Case directory does not match the original project")
        for check_export,dest in ((False,"painter"),(True,"reopened")):
            if (folder/dest).exists():
                raise FileExistsError(folder/dest)
            jobs.append((folder,check_export))

    state = {"completed":0,"total":len(jobs),"finished":False}
    driving = False

    def advance():
        nonlocal driving
        if driving:
            return
        driving = True
        try:
            while state["completed"]<len(jobs):
                i = state["completed"]
                folder,second = jobs[i]
                print("Comparison",i+1,"of",len(jobs),folder.name[:12],
                      "reopen" if second else "edit",flush=True)
                _run(sp,folder,second,finished=complete)
                if state["completed"]==i:
                    # Busy callbacks may run now or in a later event dispatch.
                    return
            state["finished"] = True
            print("All reference projects saved.",len(folders),"cases. Run compare_projects.py.",flush=True)
        finally:
            driving = False

    def complete():
        state["completed"] += 1
        advance()

    advance()
    return state
