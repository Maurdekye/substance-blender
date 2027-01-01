"""Sample the clicked UV in a packed source image, without screen color management."""
import numpy as np

from . import graph, mask_tools, patterns, projection


def lookup(mesh,face,point):
    """Map a ray hit on an evaluated polygon to its active loop UV."""
    layer=mesh.uv_layers.active
    if not layer:
        raise ValueError("Choose a mesh with an active UV map")
    mesh.calc_loop_triangles()
    ids=np.empty(len(mesh.loop_triangles),np.int32)
    mesh.loop_triangles.foreach_get("polygon_index",ids)
    for k in np.flatnonzero(ids==face):
        tri=mesh.loop_triangles[int(k)]
        a,b,c=(np.asarray(mesh.vertices[i].co) for i in tri.vertices)
        edges=np.stack((b-a,c-a),axis=1)
        q,_,rank,_=np.linalg.lstsq(edges,point-a,rcond=None)
        weights=np.array([1-q.sum(),*q])
        if rank==2 and weights.min()>=-1e-4:
            uv=weights@np.array([layer.uv[i].vector[:] for i in tri.loops])
            if (uv<-.0001).any() or (uv>1.0001).any():
                raise ValueError("Click inside the first UV tile")
            return np.clip(uv,0,1)
    raise ValueError("Could not locate the clicked face in UV space")


def source(mat):
    origin=mat.spp_pick_source
    if origin=="SAVED":
        return graph.get_image(mat,1)
    if origin=="LAYER":
        layer=graph.selected(mat)
        return layer.paint if layer else None
    return next((m.image for m in mat.spp_mesh_maps if m.usage==0 and m.image),None)


def pixels(image,uv,size,tolerance,feather):
    """Compare encoded byte colors in short rows to limit temporary memory."""
    src=projection.rgba(image)
    h,w=src.shape[:2]
    x,y=np.clip((uv*[w,h]).astype(np.int64),0,(w-1,h-1))
    key=src[y,x,:3].copy()
    if src[y,x,3]<.001:
        raise ValueError("Choose an opaque pixel of the selected image")
    # Select at the source resolution, including tiny markings that could
    # disappear if colors were reduced before matching.
    result=np.empty((h,w),np.float32)
    for start in range(0,h,96):
        rows=src[start:start+96]
        distance=np.linalg.norm(rows[:,:,:3]-key,axis=2)
        if feather:
            weight=np.clip(1-(distance-tolerance)/feather,0,1)
            weight=weight*weight*(3-2*weight)
        else:
            weight=distance<=tolerance
        result[start:start+len(rows)]=weight*rows[:,:,3].clip(0,1)
    del src
    if (h,w)!=(size,size):
        if not (h%size or w%size):
            result=result.reshape(size,h//size,size,w//size).mean(axis=(1,3))
        else:
            ys=((np.arange(size)+.5)*h/size).astype(int)
            xs=((np.arange(size)+.5)*w/size).astype(int)
            result=result[ys[:,None],xs]
    if image.colorspace_settings.name=="sRGB" and not image.is_float:
        key=np.where(key<=.04045,key/12.92,((key+.055)/1.055)**2.4)
    return result,key


def fill(obj,mat,face,point,action):
    from . import pick
    image=source(mat)
    if not image:
        raise ValueError("Choose an available saved color, paint image or color ID map")
    layer=graph.selected(mat)
    size=int(mat.spp_size)
    if action!="NEW" and layer and layer.mask:
        size=layer.mask.size[0]
        if size!=layer.mask.size[1]:
            raise ValueError("Use a square destination mask")
    if not 1<=size<=4096:
        raise ValueError("Choose a mask up to 4096 px")
    uv=lookup(obj.data,face,np.array(point))
    a,color=pixels(image,uv,size,mat.spp_tolerance,mat.spp_feather)
    if mat.spp_pick_limit!="ALL":
        a*=pick.mask_for_face(obj,face,size,mat.spp_pick_limit)
    if not a.any():
        raise ValueError("No matching pixels on this region")
    if action=="SUBTRACT" and not (layer and layer.mask):
        a=1-a
    name="Color range"
    im=graph.packed(name+" • Mask",patterns.mask_pixels(a))
    if not layer or action=="NEW":
        layer=graph.add_layer(mat,"Recolor",mask=im)
        layer.color=color
        layer.blend="COLOR" if mat.spp_pick_source!="ID" else "MIX"
    else:
        mask_tools.add_mask(mat,layer,im,name,action)
    mat.spp_sample=color
    return layer


def draw(layout,mat):
    box=layout.box()
    box.prop(mat,"spp_pick_source",text="Sample")
    image=source(mat)
    if not image:
        box.label(text="Source image unavailable",icon="INFO")
        return
    box.label(text=image.name,icon="IMAGE_DATA")
    box.prop(mat,"spp_pick_limit",text="Limit")
    box.prop(mat,"spp_tolerance",slider=True)
    box.prop(mat,"spp_feather",slider=True)
    hint=box.row()
    hint.enabled=False
    hint.prop(mat,"spp_sample",text="Last sample")
    box.operator("spp.pick_mask",text="Pick to recolor",icon="EYEDROPPER").action="NEW"
