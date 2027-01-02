"""Build the initial folder reference using the same graph as the 2D view."""
from contextlib import contextmanager

import numpy as np

from . import sheet, sheet_render


class Snapshot(sheet_render.Canvas):
    def allocate(self,w,h,count):
        import gpu
        if count>48 or w*h*count>8*1024*1024:
            raise ValueError("Use the full material baker for large snapshots")
        size = (w,h)
        if self.size!=size:
            self.buffers.clear()
            self.size = size
        while len(self.buffers)<count:
            texture = gpu.types.GPUTexture(size,format="RGBA32F")
            buffer = gpu.types.GPUFrameBuffer(color_slots=(texture,))
            self.buffers.append((texture,buffer))

    def pixels(self,field,size):
        if not isinstance(field,sheet.Pass):
            if isinstance(field,tuple):
                return np.full((size,size,4),field,dtype=np.float32)
            field = sheet.Pass("LAYER",(sheet.WHITE,field,sheet.WHITE,sheet.WHITE,sheet.WHITE))
        texture = self.compose(field,(size,size))
        data = np.asarray(texture.read()).ravel(order="K").reshape(size,size,4).copy()
        if not np.isfinite(data).all():
            raise ValueError("Invalid material preview")
        return data


@contextmanager
def reader(mat,size):
    import gpu
    if not hasattr(gpu.shader,"unbind"):
        raise ValueError("This graphics context cannot release transient shaders")
    stack = sheet.Stack(mat)
    canvas = Snapshot()
    old = gpu.state.blend_get(),gpu.state.depth_test_get(),gpu.state.depth_mask_get()
    try:
        gpu.state.blend_set("NONE")
        gpu.state.depth_test_set("NONE")
        gpu.state.depth_mask_set(False)
        def read(key,*,folder):
            return canvas.pixels(stack.build(key,folder=folder),size)
        yield read
    finally:
        # An operator can release this canvas between Blender redraws.
        # Leave no reference to its transient shader in the graphics context.
        gpu.shader.unbind()
        gpu.state.depth_mask_set(old[2])
        gpu.state.depth_test_set(old[1])
        gpu.state.blend_set(old[0])
