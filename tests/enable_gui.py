"""Use Blender's real add-on loader with a packaged ZIP in a disposable test directory."""
from hashlib import sha256
from pathlib import Path
import importlib
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import bpy

required = {"--factory-startup","--disable-autoexec","--enable-event-simulate","--enable-test"}
if bpy.app.background or bpy.data.filepath or not required.issubset(sys.argv):
    raise RuntimeError("See docs/format.md for the standalone graphical test command")
code = "io_scene_spp"
if code in sys.modules or code in bpy.context.preferences.addons:
    raise RuntimeError("Use factory startup without the add-on loaded")

root = Path(__file__).resolve().parents[1]
package = Path(sys.argv[sys.argv.index("--enable-test")+1]).resolve(strict=True)
temp = TemporaryDirectory(prefix="spp-enable-",dir=bpy.app.tempdir)
folder = Path(temp.name)
module = folder/code
module.mkdir()


def extract(path):
    with ZipFile(path) as z:
        for entry in z.infolist():
            rel = Path(entry.filename)
            if entry.filename=="io_scene_spp/native/spp_lz4.dll" and entry.file_size<=2*1024*1024:
                (module/"native").mkdir(exist_ok=True)
                (module/"native"/"spp_lz4.dll").write_bytes(z.read(entry))
                continue
            if (len(rel.parts)!=2 or rel.parts[0]!=code or rel.suffix not in {".py",".txt"}
                    or entry.file_size>2**20 or rel.is_absolute() or ":" in entry.filename):
                raise ValueError("Unexpected add-on ZIP member")
            (module/rel.name).write_bytes(z.read(entry))
    importlib.invalidate_caches()


sys.path.insert(0,str(folder))
print("TEST FROM",package,flush=True)
ctx = bpy.context
ctx.preferences.view.show_splash = False


def enable():
    assert bpy.ops.preferences.addon_enable(module=code)=={"FINISHED"}
    assert code in ctx.preferences.addons
    assert Path(sys.modules[code].__file__).resolve()==module/"__init__.py"
    assert hasattr(ctx.scene,"spp_paint")
    from io_scene_spp import fast_cache
    if package.name.endswith("-windows-x64.zip"):
        assert fast_cache.DIGEST
        assert fast_cache.read(b"\x40test",4)==b"test"
        # Verify that the last call released its library handle before
        # replacing the add-on on Windows, in the same Blender session.
        dll = module/"native"/fast_cache.NAME
        parked = dll.with_suffix(".parked")
        dll.replace(parked)
        parked.replace(dll)
    else:
        assert not fast_cache.DIGEST


def disable():
    assert bpy.ops.preferences.addon_disable(module=code)=={"FINISHED"}
    assert code not in ctx.preferences.addons
    assert not hasattr(ctx.scene,"spp_paint")


def exercise():
    if "--previous" in sys.argv:
        # Reproduce the exact first failure, including classes left in memory.
        # Never load arbitrary old code or touch the user's add-ons directory.
        import addon_utils
        previous = Path(sys.argv[sys.argv.index("--previous")+1]).resolve(strict=True)
        assert sha256(previous.read_bytes()).hexdigest()=="6b4680a21c27fb6513210935ef4fb56fde8e9170a5649084ff56cf86ef943c46"
        extract(previous)
        errors = []
        assert addon_utils.enable(code,default_set=True,handle_error=errors.append) is None
        assert "workspaces" in str(errors)
        old = sys.modules[code+".ui"]
        assert old.CLASSES[0].is_registered
        print("Reproduced interrupted 0.18.0 activation",flush=True)
    extract(package)
    enable()
    if "--previous" in sys.argv:
        assert not old.CLASSES[0].is_registered
    from io_scene_spp import deck, interaction, workspace
    assert bpy.app.timers.is_registered(deck.resume)
    disable()
    assert not bpy.app.timers.is_registered(deck.resume)
    enable()
    yield .22
    yield .48
    assert not bpy.app.timers.is_registered(deck.resume)
    assert bpy.app.handlers.load_post.count(deck.resume)==1
    area = next(a for a in ctx.screen.areas if a.type=="VIEW_3D")
    with workspace.override(ctx,area):
        assert bpy.ops.spp.new_material()=={"FINISHED"}
        assert bpy.ops.spp.workspace()=={"FINISHED"}
    for _ in range(80):
        yield .1
        if deck.active(ctx) and ctx.window.as_pointer() not in workspace._pending:
            break
    yield .25
    assert deck.active(ctx)
    assert {deck.DOCK,deck.SHELF}<={deck.kind(a) for a in ctx.screen.areas}
    assert not interaction._errors
    disable()
    yield .44
    assert ctx.screen.get(deck.PARKED)
    assert not {deck.DOCK,deck.SHELF}&{deck.kind(a) for a in ctx.screen.areas}
    enable()
    yield .2
    yield .75
    assert deck.active(ctx) and not ctx.screen.get(deck.PARKED)
    assert {deck.DOCK,deck.SHELF}<={deck.kind(a) for a in ctx.screen.areas}
    assert not interaction._errors
    disable()
    assert deck.resume not in bpy.app.handlers.load_post
    print("PASS GUI real add-on loader, fast disable, open workspace and enable again",flush=True)


def advance():
    try:
        return next(steps)
    except StopIteration:
        pass
    except Exception:
        import traceback
        traceback.print_exc()
    sys.path.remove(str(folder))
    temp.cleanup()
    bpy.ops.wm.quit_blender()


steps = exercise()
bpy.app.timers.register(advance,first_interval=.5)
