"""Use tiled GPU coverage for long paths, retaining a standalone CPU route."""
import numpy as np

from . import path_preview as live, path_raster as raster, region_gpu


def image_texture(ink,color):
    if ink is None:
        return live.upload(np.ones((1,1),"f"),"R32F")
    if color:
        data = np.array(ink,"f",copy=True)
        data[:,:,:3] *= data[:,:,3:]
        return live.upload(data,"RGBA32F")
    if ink.ndim!=2:
        ink = ink[:,:,3]
    return live.upload(ink,"R32F")


def regions(surface,curve,scale,style):
    """Collect the affected triangles and crop each render tile to candidate pixels."""
    blocks = {}
    edge = 1024
    for (faces,_,low,dims),cand,_,_,_ in raster.options(surface,curve,scale,style):
        lo = low.min(0)
        hi = (low+dims).max(0)
        for y in range(int(lo[1])//edge,(int(hi[1])-1)//edge+1):
            for x in range(int(lo[0])//edge,(int(hi[0])-1)//edge+1):
                start = np.array([x*edge,y*edge],np.int32)
                end = start+edge
                keep = (low<end).all(1)&((low+dims)>start).all(1)
                if not keep.any():
                    continue
                left = np.maximum(start,low[keep].min(0))
                right = np.minimum(end,(low[keep]+dims[keep]).max(0))
                # Only the affected part of the mesh is sent to the graphics card.
                faces_here = cand[np.unique(faces[keep])]
                if (x,y) in blocks:
                    old_lo,old_hi,indices = blocks[x,y]
                    indices.append(faces_here)
                    left,right = np.minimum(left,old_lo),np.maximum(right,old_hi)
                else:
                    indices = [faces_here]
                blocks[x,y] = left,right,indices
    for lo,hi,parts in blocks.values():
        yield tuple(map(int,lo)),tuple(map(int,hi-lo)),np.unique(np.concatenate(parts))


def attributes(surface,ids,scale,origin):
    """Use analytical UV derivatives. Interpolated positions can round across a thin line."""
    co = surface.co[ids]
    uv = surface.uv[ids]
    a,b = co[:,1]-co[:,0],co[:,2]-co[:,0]
    u,v = (uv[:,1]-uv[:,0])*scale,(uv[:,2]-uv[:,0])*scale
    det = (u[:,0]*v[:,1]-u[:,1]*v[:,0])[:,None]
    x = (a*v[:,1,None]-b*u[:,1,None])/det
    y = (b*u[:,0,None]-a*v[:,0,None])/det
    def copies(values):
        return np.repeat(values.astype("f"),3,axis=0)
    return dict(position=copies(co[:,0]),uv=uv.reshape(-1,2).astype("f"),
                plane=copies(surface.face_normals[ids]),originUV=copies(uv[:,0]*scale-origin),
                worldX=copies(x),worldY=copies(y))


def bake(surface,curve,size,style,ink):
    import gpu
    from gpu_extras.batch import batch_for_shader
    from mathutils import Matrix
    width,height = (size,size) if isinstance(size,int) else size
    if not 1<=min(width,height)<=max(width,height)<=4096:
        raise ValueError("Invalid path target size")
    scale = np.array((width,height),np.float64)
    color = ink is not None and ink.ndim==3 and style["stroke"]=="RIBBON"
    step,offset = raster.mapping(curve,style,ink.shape[:2] if ink is not None else (1,1))
    flags = live.flags(style,curve,ink)
    shader = live.shader(True,"COLOR" if color else "MASK")
    texture = image_texture(ink,color)
    spans = live.chords(curve)
    fmt = "RGBA32F" if color else "R32F"
    channels = 4 if color else 1
    values = np.zeros((height,width,4) if color else (height,width),"f")
    for (x,y),(w,h),ids in regions(surface,curve,scale,style):
        target = gpu.types.GPUTexture((w,h),format=fmt)
        depth = gpu.types.GPUTexture((w,h),format="DEPTH_COMPONENT32F")
        batch = batch_for_shader(shader,"TRIS",attributes(surface,ids,scale,(x,y)))
        matrix = Matrix(((2*width/w,0,0,-1.-2*x/w),(0,2*height/h,0,-1.-2*y/h),
                         (0,0,1,0),(0,0,0,1)))
        with region_gpu.render(target,depth) as frame:
            shader.bind()
            shader.uniform_float("transform",matrix)
            shader.uniform_float("layoutData",(step,offset,float(flags),curve.total))
            shader.uniform_float("style",tuple(style[k] for k in ("width","depth","feather","opacity")))
            if color:
                shader.uniform_float("tint",(1.,1.,1.,1.))
            shader.uniform_sampler("curveData",spans)
            shader.uniform_sampler("stamp",texture)
            batch.draw(shader)
            raw = frame.read_color(0,0,w,h,channels,0,"FLOAT")
            raw.dimensions = w*h*channels
            block = values[y:y+h,x:x+w]
            block[:] = np.asarray(raw).reshape(block.shape)
            if not np.isfinite(block).all():
                raise ValueError("Nonfinite GPU coverage")
    if not np.max(values[:,:,3] if color else values):
        raise ValueError("Empty GPU coverage")
    return np.clip(values,0.,1.,out=values)


def paint(surface,curve,size,style,ink,accelerate=True):
    """Prefer the CPU on sparse UVs, in Blender background mode or on unsupported backends."""
    import bpy
    scale = np.array((size,size) if isinstance(size,int) else size,np.float64)
    if (accelerate and not bpy.app.background and bpy.context.window and
            np.prod(scale)>=1024**2 and len(curve.s)>12 and
            raster.quality(surface,curve,scale,style)==1):
        try:
            return bake(surface,curve,size,style,ink)
        except (AttributeError,TypeError,ValueError,RuntimeError,MemoryError,ImportError) as exc:
            print("Painter path CPU fallback:",exc)
    return raster.rasterize(surface,curve,size,style,ink,smooth=True)
