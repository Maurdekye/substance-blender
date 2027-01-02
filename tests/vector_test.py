"""Path math, brush masks, file-independent packed vectors and non-destructive layer edits."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root),str(root/"tests")]
import io_scene_spp as addon
from io_scene_spp import graph, projection, vector_assets as art, vector_shapes as draw
from vector_fixture import BADGE, illustrator


def check_paths():
    badge = draw.read(BADGE,".svg")
    board = badge.boards[0]
    assert len(board.shapes)==7 and not badge.warnings
    assert (board.width,board.height)==(180,120)
    assert draw.bounds(board)==(0.,-30.,180.,150.)
    base = draw.render(board,(180,120),False)
    assert base.shape==(120,180,4) and np.isfinite(base).all()
    assert base[0,0,3]==0 and base[60,90,3]==1
    x = draw.render(board,(80,60),crop=(10,20,90,80))
    assert np.allclose(x,base[40:100,10:90],atol=.0001)
    seam = draw.render(board,128,include=[6])
    assert 250<seam[:,:,3].sum()<1000 and seam[64,64,3]==0
    mountain = draw.render(board,(180,120),False,include=[2])
    assert mountain[54,79,3]<1e-6 and mountain[35,79,3]>.99
    star = draw.render(board,(180,120),False,include=[4])
    assert star[86,38,3]>.7 and star[86,38,1]>.9
    assert not draw.render(board,48,exclude=range(7)).any()
    pages = draw.read(illustrator(),"ai")
    assert len(pages.boards)==2 and not pages.warnings,pages.warnings
    first = draw.render(pages.boards[0],128)
    assert np.allclose(first[64,32],(0,1,0,.6))
    assert first[0].sum()==0 and first[:,70:,2].sum()>30
    second = draw.render(pages.boards[1],128)
    assert np.allclose(second[64,96],(1,0,0,1)) and second[64,32,3]==0
    for bad,ext in [(b'<!DOCTYPE svg [<!ENTITY foo "x">]><svg/>',"svg"),
                    (b'<svg><use href="https://outside.example/a"/></svg>',"svg"),
                    (b'<svg><path d="L 2 5"/></svg>',"svg"),
                    (b'<svg><g id="s"><use href="#s"/></g></svg>',"svg"),
                    (b'<svg><path d="M 0 0 L 1e100 2"/></svg>',"svg"),
                    (b'<svg><image href="file:///missing"/></svg>',"svg"),
                    (b'%!PostScript',"ai"),(illustrator().replace(b"4 0 R 3",b"2 0 R 3"),"ai"),
                    (illustrator().replace(b"FlateDecode",b"OtherDecode"),"ai")]:
        try:
            draw.read(bad,ext)
        except ValueError:
            pass
        else:
            raise AssertionError(bad[:84])


def check_layer(folder):
    ctx = bpy.context
    assert bpy.ops.spp.new_material()=={"FINISHED"}
    mat = ctx.active_object.active_material
    mat.spp_size = "256"
    svg = folder/"Badge.svg"
    svg.write_bytes(BADGE)
    ai = folder/"Boards.ai"
    ai.write_bytes(illustrator())
    op = bpy.ops.spp.vector_art
    assert op(filepath=str(svg),use="FILL")=={"FINISHED"}
    layer = graph.selected(mat)
    assert layer.fill_image and layer.paint!=layer.fill_image
    old = layer.fill_image
    expected = projection.rgba(layer.paint)
    assert tuple(layer.paint.size)==(256,256)
    assert expected[:,:,3].mean()>.5
    assert art.packed(old)[0][0]==BADGE
    assert op(edit=True,use="FILL",area="CUSTOM",start=(20,0),end=(160,120),
              resolution="CUSTOM",custom=(300,260),items=[dict(name="Peak",index=2,enabled=False)])=={"FINISHED"}
    layer = graph.selected(mat)
    assert tuple(layer.fill_image.size)==(300,260)
    assert mat.spp_layers[1].fill_image==old and not mat.spp_layers[1].visible
    assert np.allclose(projection.rgba(mat.spp_layers[1].paint),expected)
    assert np.abs(projection.rgba(layer.paint)-expected).mean()>.1
    saved = art.packed(layer.fill_image)[1]
    assert saved["exclude"]==[2] and saved["crop"]==[20,0,160,120]
    assert op(filepath=str(ai),use="MASK",board=2)=={"FINISHED"}
    mask = graph.selected(mat)
    values = projection.rgba(mask.mask)
    assert values[128,192,0]==1 and values[128,60,0]==0
    assert op(edit=True,use="MASK",board=1,read="LUMA")=={"FINISHED"}
    values = projection.rgba(graph.selected(mat).mask)
    assert abs(values[128,60,0]-.6*.7152)<.007,values[128,60]
    assert op(filepath=str(svg),use="BRUSH")=={"FINISHED"}
    brush = next(b for b in bpy.data.brushes if art.ART in b)
    assert brush.asset_data and tuple(brush.mask_texture.image.size)==(512,512)
    assert art.packed(brush)[0][0]==BADGE
    assert op(filepath=str(svg),use="STENCIL",resolution="ASSET")=={"FINISHED"}
    assert tuple(mat.spp_stamp.size)==(180,120)
    assert bpy.ops.spp.load_image(filepath=str(ai))=={"FINISHED"}
    assert art.packed(mat.spp_stamp)[0][0]==illustrator()
    assert op(source=mat.spp_stamp.name,use="IMAGE",board=2,place=False)=={"FINISHED"}
    assert np.allclose(projection.rgba(mat.spp_stamp)[128,192],(1,0,0,1),atol=.004)
    svg.unlink()
    ai.unlink()
    filename = str(folder/"Vector.blend")
    assert bpy.ops.wm.save_as_mainfile(filepath=filename,relative_remap=False)=={"FINISHED"}
    assert bpy.ops.wm.open_mainfile(filepath=filename)=={"FINISHED"}
    art.document.cache_clear()
    mat = ctx.active_object.active_material
    layer = graph.selected(mat)
    assert art.packed(layer.fill_image)[0][0]==illustrator()
    assert art.packed(mat.spp_layers[2].fill_image)[1]==saved
    assert op(edit=True,use="MASK",board=2)=={"FINISHED"}
    assert projection.rgba(graph.selected(mat).mask)[128,192,0]==1
    assert art.packed(next(b for b in bpy.data.brushes if art.ART in b))[0][0]==BADGE


addon.register()
check_paths()
with TemporaryDirectory() as folder:
    check_layer(Path(folder))
addon.unregister()
print("PASS SVG and AI artboards, crop, scope, transparency, editable fills, masks, stamps and reopen")
