"""Resolve Painter's premultiplied display caches before giving them to Blender.

This module only reads cached maps. Texture inputs, layer masks and project
actions are independent data. Keep them straight and editable.
"""
import numpy as np

SRGB8_ALPHA8 = 35907
NEUTRAL = .5


def decode(values):
    return np.where(values<=.04045,values/12.92,((values+.055)/1.055)**2.4)


def encode(values):
    return np.where(values<=.0031308,12.92*values,1.055*np.power(values,1./2.4)-.055)


_LIN = decode(np.arange(256,dtype=np.float32)/255.)


def blocks(data,step):
    h,w = data.shape[:2]
    # Keep even an 8K map with a small preview cap to a few dozen MiB of
    # temporary memory. Reading one stripe also bounds temporary masks.
    lines = max(step,(524288//w//step)*step)
    for y in range(0,h,lines):
        yield y//step,data[y:y+lines]


def average(values,step):
    if step==1:
        return values
    h,w,c = values.shape
    group = values.reshape(h//step,step,w//step,step,c)
    # Sum complete rows first. A general multi-axis mean is slow for the
    # interleaved three- and four-component layouts used here.
    rows = np.add.reduce(group,axis=1,dtype=np.float32)
    result = rows[:,:,0,:].copy()
    for column in range(1,step):
        result += rows[:,:,column,:]
    result *= 1./(step*step)
    return result


def color(data,step,*,srgb,background=NEUTRAL):
    """Filter in linear light. Resolve missing coverage separately from opacity.

    The RGB of a byte sRGB cache has already been weighted by coverage in
    *linear* light. Its alpha byte (the coverage itself) is always linear.
    """
    h,w,c = data.shape
    if c!=4 or (srgb and data.dtype!=np.uint8):
        raise ValueError("Expected four components in the saved color map")
    out = np.ones((h//step,w//step,4),np.float32)
    scale = 1./np.iinfo(data.dtype).max if data.dtype.kind=="u" else 1.
    for y,src in blocks(data,step):
        dest = out[y:y+len(src)//step,:,:3]
        if srgb:
            if step==1 and (not background or np.all(src[:,:,3]==255)):
                np.multiply(src[:,:,:3],np.float32(scale),out=dest)
                continue
            values = np.take(_LIN,src[:,:,:3],mode="clip")
        else:
            if data.dtype.kind=="f" and not np.isfinite(src).all():
                raise ValueError("Invalid floating point pixels")
            values = src[:,:,:3].astype(np.float32)*scale
        if background:
            values += (1.-src[:,:,3:].astype(np.float32)*scale)*background
        values = average(values,step)
        # Blender's byte image buffer stores encoded RGB. Floating images
        # receive linear values and can retain HDR components above one.
        if srgb:
            dest[:] = encode(np.clip(values,0.,1.))
        else:
            dest[:] = values
    return out


def normals(data,step,directx):
    """Resolve normal coverage as angular fading toward tangent-space +Z.

    Scale the polar angle by coverage, preserving the azimuth. This follows
    the normal unpacking and fading rules in Adobe's public shader reference.
    Leave an opaque, full-resolution encoded normal alone to preserve its
    original components when exporting. Blender normalizes it for shading.
    """
    h,w,c = data.shape
    if c!=4:
        raise ValueError("Expected four components in the saved normal map")
    out = np.ones((h//step,w//step,4),np.float32)
    scale = 1./np.iinfo(data.dtype).max if data.dtype.kind=="u" else 1.
    for y,src in blocks(data,step):
        if data.dtype.kind=="f" and not np.isfinite(src).all():
            raise ValueError("Invalid floating point pixels")
        pixels = average(src.astype(np.float32),step)
        if scale!=1.:
            pixels *= scale
        a = pixels[:,:,3]
        rgb = pixels[:,:,:3]
        empty = (a<=0)|((rgb[:,:,0]==0)&(rgb[:,:,1]==0)&(rgb[:,:,2]==0))
        partial = (a<1)&~empty
        if partial.any():
            coverage = a[partial]
            # Scaling a direction before normalization has no effect.
            # Avoid division by tiny coverage on a fading, soft brush edge.
            xyz = rgb[partial]*2.-coverage[:,None]
            xy = xyz[:,:2]
            radius = np.hypot(xy[:,0],xy[:,1])
            angle = np.arctan2(radius,np.maximum(xyz[:,2],.001*coverage))*coverage
            xy *= np.divide(np.sin(angle),radius,out=np.zeros_like(radius),where=radius>0.)[:,None]
            xyz[:,2] = np.cos(angle)
            rgb[partial] = .5*xyz+.5
        rgb[empty] = (.5,.5,1.)
        if directx:
            rgb[:,:,1] = 1.-rgb[:,:,1]
        out[y:y+len(pixels),:,:3] = rgb
    return out
