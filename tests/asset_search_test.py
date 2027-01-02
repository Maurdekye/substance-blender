"""Search parsing, live results, named bookmarks, persistence and optional local preset folders."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

import bpy

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import asset_query as query, asset_search as search
from io_scene_spp import drawkit, favorites, interface, interaction, palette


def check(text):
    return query.compile_query(text)("Twin stitch","brush","starter","starter/Brushes/Twin stitch",
                                     "double seam and thread 07")


assert check("twn s:sta^ u:brush=")
assert check('n:"Twin stitch"=') and check(r"n:Twin\ stitch=")
assert check("n:fluff,Twin^ n:-honey!")
assert check("p:brushes/! s:starter=")
assert check("n:stitch& seam!") and not check("n:stitch^")
assert check("n:stitch u:-mask") and not check("n:-stitch!")
assert check("n:tiw")==0 and check("n:twst")
assert check("n:tct!")==0 and check("n:twst!")==0
assert check("n:^tw.n.*[c-h]+$#") and not check("n:^tw.n.*[a-b]$#")
assert check("u:br?u.*h$#") and check("07=")==0
assert check("n: missing!,twin!") and check("s:project")==0
assert query.compile_query("n:îl!")("Île","image","project","a","")
for bad in ("n:(ab)+#","n:[a#","n:foo**#","n:a|b#","a"*65+"#"):
    try:
        check(bad)
    except ValueError:
        pass
    else:
        raise AssertionError(bad)


def cards(text,group="ALL",star=False):
    find = search.new(text,group,star)
    return [entry[2] for entry in search.results(ctx,find)[0]]


def check_layout(text,group):
    find = search.new(text,group)
    find.update(focus=True,select=True,cursor=len(text))
    state = {"finder":find}
    for w in (228,285,345,420,530,619,620,750,1200,1800):
        page = drawkit.Page(w,160)
        interface.shelf(page,ctx,state)
        hits = [h for h in page.hits if h.action and h.action[0]=="FIND" and h.box[1]<41]
        assert ("FIND","CLOSE") in {h.action for h in hits}
        for h in hits:
            x,y,width,height = h.box
            assert 0<=x and width>0 and x+width<=w+1,(w,h)
            assert drawkit.pick(page.hits,x+width/2,y+height/2)==h,(w,h)
        for a,b in zip(sorted(hits),sorted(hits)[1:]):
            assert a.box[0]+a.box[2]<=b.box[0]+1,(w,a,b)


def import_library(folder):
    for pattern,op in (("*.sppr",bpy.ops.import_scene.painter_brushes),
                       ("*.spsm",bpy.ops.import_scene.painter_brushes),
                       ("*.spmsk",bpy.ops.spp.smart_import)):
        paths = sorted(folder.glob(pattern))
        if paths:
            assert op(directory=str(folder),files=[dict(name=p.name) for p in paths])=={"FINISHED"}


addon.register()
bpy.ops.wm.read_factory_settings(use_empty=True)
ctx = bpy.context
bpy.ops.mesh.primitive_plane_add()
assert bpy.ops.spp.new_material()=={"FINISHED"}
twin = ("ASSET","BRUSH","DOUBLE")
mask = ("ASSET","MASK","STITCH")
assert cards('n:"Twin stitch"=')==[twin]
assert twin in cards("stitch!") and mask in cards("stitch!")
assert twin in cards("twst") and not any(a[0]=="PHYSICS" for a in cards("stitch"))
assert query.compile_query("stitch")("Drips","brush","starter","starter/Brushes/Drips",
                                     "spread the ink on the canvas here")==0
assert twin not in cards("u:smartmask=") and mask in cards("u:smartmask=")
assert {favorites.shelf(action) for action in cards("")}==set(dict(search.GROUPS))-{"ALL"}
assert ("ASSET","STENCIL","PAW") in cards("paw!", "STENCIL")
assert ("ASSET","IMAGE","PAD") in cards("paw!", "IMAGE")
assert not cards("n:[bad#")
assert not cards("s:project=")
favorites.toggle(ctx.scene,twin)
assert cards("stitch!")[0]==twin and cards("",star=True)==[twin]
assert not cards("stitch!","MASK",True)
ctx.window_manager.spp_brush_search = "never matches"
assert twin not in [r[2] for r in palette.entries(ctx,{},"BRUSH")]
assert cards('n:"twin stitch"=')==[twin]
ctx.window_manager.spp_brush_search = ""

for group,_ in search.GROUPS:
    check_layout("stitch!",group)
check_layout("n:[bad#","ALL")
check_layout("a"*query.LIMIT,"BRUSH")
find = search.new()
for key,char in [("T","t"),("W","w"),("I","i"),("N","n")]:
    assert search.edit(find,key,char,False)
search.edit(find,"HOME","",False)
search.edit(find,"DEL","",False)
assert find["text"]=="win"
search.edit(find,"A","",True)
search.edit(find,"S","s",False)
assert find["text"]=="s"
search.edit(find,"BACK_SPACE","",False)
assert find["text"]==""
search.cycle(find,-1)
assert find["group"]=="IMAGE"

state = interaction.state(ctx)
state["finder"] = search.new("stitch!","BRUSH",True)
assert bpy.ops.spp.save_search(name="Sewing")=={"FINISHED"}
assert bpy.ops.spp.save_search(name="Needles")=={"FINISHED"}
assert len(search.saved(ctx.scene))==1
state.pop("finder")
with TemporaryDirectory() as tmp:
    dest = str(Path(tmp)/"Searches.blend")
    assert bpy.ops.wm.save_as_mainfile(filepath=dest)=={"FINISHED"}
    assert bpy.ops.wm.open_mainfile(filepath=dest)=={"FINISHED"}
    assert search.saved(ctx.scene)==[["Needles","BRUSH","stitch!",True]]
    assert bpy.ops.spp.recall_search(index=0)=={"FINISHED"}
    state = interaction.state(ctx)
    assert [r[2] for r in palette.entries(ctx,state,"SURFACE")]==[twin]
    assert bpy.ops.spp.remove_search(index=0)=={"FINISHED"}
    assert not search.saved(ctx.scene)
    ctx.scene[search.SAVED] = '[[1,[],null,true],["wrong","UNKNOWN","s",false]]'
    assert not search.saved(ctx.scene)
    state.pop("finder")
    for arg in sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else []:
        import_library(root/arg)
    count = len(cards(""))
    project = len(cards("s:project="))
    assert len(cards("s:project= u:smartmask="))==len(ctx.scene.spp_smart_masks)
    assert all(favorites.shelf(a)=="BRUSH" for a in cards("u:brush="))
    finder = search.new()
    snapshot = search.results(ctx,finder)[0]
    assert len(snapshot)==count
    start = perf_counter()
    for _ in range(10):
        for term in ("s","st","sti","stit","stitc","stitch",'n:"Twin stitch"= s:starter='):
            finder["text"] = term
            matches = search.results(ctx,finder)[0]
            assert matches
        assert [row[2] for row in matches]==[twin]
    print("SEARCH",count,"cards",project,"project",round((perf_counter()-start)*1000/70,2),"ms/query")
    assert [row[2] for row in search.results(ctx,finder)[0]]==[twin]
    bpy.ops.wm.read_factory_settings(use_empty=True)
addon.unregister()
print("PASS shelf search, keywords, groups, bounded patterns, 80 layouts, input, favorites, saved .blend searches")
