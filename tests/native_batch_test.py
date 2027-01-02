"""Exercise the reference test protocol against a fake event queue, without Painter."""
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
from unittest.mock import patch

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/"tests"))
import painter_reference as reference


class Project:
    ProjectSaveMode = NS(Full="full")

    def __init__(self,immediate=False):
        self.path = None
        self.immediate = immediate
        self.callbacks = []
        self.closed = []
        self.dirty = False

    def open(self,path):
        assert self.path is None
        self.path = Path(path)
        assert self.path.name=="working.spp" and self.path.read_bytes().startswith((b"source",b"edited"))

    def file_path(self):
        return str(self.path)

    def is_open(self):
        return self.path is not None

    def is_in_edition_state(self):
        return self.is_open()

    def needs_saving(self):
        return self.dirty

    def close(self):
        assert not self.dirty and self.path.name=="result.spp"
        self.closed.append(self.path)
        self.path = None

    def save_as(self,path,mode):
        self.save_as_copy(path,mode)
        self.path = Path(path)
        self.dirty = False

    def save_as_copy(self,path,mode):
        assert mode=="full" and self.path!=Path(path)
        with Path(path).open("xb") as f:
            f.write(b"result")

    def execute_when_not_busy(self,callback):
        if self.immediate:
            callback()
        else:
            self.callbacks.append(callback)

    def step(self):
        self.callbacks.pop(0)()

    def drain(self):
        while self.callbacks:
            self.step()


def fake(sync=False):
    project = Project(sync)
    layer = NS(get_name=lambda:"Paint",has_mask=lambda:True,set_name=lambda *_:None,
               add_mask=lambda *_:None,set_source=lambda *_:None)
    stack = NS(all_channels=lambda:{"color":None})
    layers = NS(get_root_layer_nodes=lambda _: [layer],MaskBackground=NS(Black=0),NodeStack=NS(Mask=1),
                InsertPosition=NS(inside_node=lambda *_:None,from_textureset_stack=lambda *_:None),
                insert_fill=lambda _:layer)
    images = []
    def load(path,usage):
        images.append(Path(path))
        return NS(identifier=lambda:123)
    return NS(project=project,resource=NS(Usage=NS(TEXTURE=0),import_project_resource=load),
              textureset=NS(Stack=NS(from_name=lambda _:stack),ChannelType=NS(BaseColor="color")),
              layerstack=layers,images=images)


def make(parent,key):
    folder = parent/key
    folder.mkdir()
    info = {"set":"Example","layer":"Paint","sha256":{}}
    for name in ("source.spp","blender.spp","stamp.png","mask.png","expected.png"):
        data = (b"source"+key.encode()) if name=="source.spp" else b"edited"
        (folder/name).write_bytes(data)
        info["sha256"][name] = sha256(data).hexdigest()
    (folder/"case.json").write_text(json.dumps(info),encoding="utf8")
    folder = folder.rename(parent/info["sha256"]["source.spp"])
    return folder


def refuse(callback,kind=RuntimeError):
    try:
        callback()
    except kind:
        return
    raise AssertionError("Expected a safe refusal")


def picture(sp,out,label):
    assert label=="Example"
    with (out/"appearance.png").open("xb") as f:
        f.write(b"appearance")


def exercise(root):
    for i,sync in enumerate((False,True)):
        group = root/str(i)
        group.mkdir()
        folders = [make(group,"case"+str(j)) for j in range(17)]
        folder = folders[0]
        sp = fake(sync)
        p = sp.project
        state = reference._batch(sp,group)
        p.drain()
        assert state==dict(completed=34,total=34,finished=True)
        assert [f.parent.name for f in p.closed]==["painter","reopened"]*17
        assert [f.name for f in sp.images]==["stamp.png","mask.png"]*17
        assert (folder/"source.spp").read_bytes()==b"sourcecase0"
        assert (folder/"blender.spp").read_bytes()==b"edited"
        refuse(lambda:reference._batch(sp,group),FileExistsError)

    for case in ("foreign","changed","dirty","switched","manual"):
        group = root/case
        group.mkdir()
        folder = make(group,"case")
        sp = fake()
        p = sp.project
        if case=="foreign":
            p.path = root/"user.spp"
            refuse(lambda:reference._batch(sp,group))
            assert p.path==root/"user.spp"
        elif case=="changed":
            (folder/"stamp.png").write_bytes(b"changed")
            refuse(lambda:reference._batch(sp,group),ValueError)
            assert not p.is_open()
        elif case=="manual":
            reference._run(sp,folder,False)
            p.drain()
            assert p.path==folder/"painter"/"working.spp"
            assert (p.path.parent/"result.spp").is_file()
        else:
            state = reference._batch(sp,group)
            if case=="dirty":
                p.step()
                p.step()
                p.step()
                assert p.path.name=="result.spp"
                p.dirty = True
            else:
                p.path = root/"unrelated.spp"
            refuse(p.drain)
            assert not state["finished"] and not state["completed"] and p.path
        assert not p.closed



def check_report(folder):
    from contextlib import redirect_stderr
    from unittest.mock import patch
    import numpy as np
    import compare_projects as compare
    seen = []
    def simulate(case,local,metrics):
        assert local
        seen.append(case.name)
        img = np.zeros((2,2),np.float32)
        compare.difference("stamp",img,img+float(case.name=="first"),1/255,metrics)
    cases = [folder/"first",folder/"last"]
    path = folder/"local.json"
    with patch.object(compare,"compare",simulate),redirect_stderr(StringIO()):
        refuse(lambda:compare.compare_all(cases,True,path),AssertionError)
        assert seen==["first","last"]
        data = json.loads(path.read_text(encoding="utf8"))
        assert not data["native"] and data["total"]==2 and data["passed"]==1
        assert data["results"][0]["metrics"]["stamp"]["max"]==1.
        assert data["results"][0]["metrics"]["stamp"]["changed_8bit_components"]==4
        assert data["results"][1]["metrics"]["stamp"]["max_8bit_steps"]==0
        metrics = {}
        a = np.array([np.float32(.4)])
        compare.difference("rounding",a,np.nextafter(a,1.,dtype=np.float32),1/255,metrics)
        assert 0<metrics["rounding"]["max"]<1e-7 and metrics["rounding"]["max_8bit_steps"]==0
        assert not data["results"][0]["passed"] and data["results"][1]["passed"]
        refuse(lambda:compare.compare_all(cases,True,path),FileExistsError)
        assert len(seen)==2


with TemporaryDirectory() as temp, patch.object(reference,"render",picture), redirect_stdout(StringIO()):
    exercise(Path(temp).resolve())
    check_report(Path(temp).resolve())

print("PASS simulated Painter batch protocol, deferred callbacks, input hashes, close guards and independent case reports")
