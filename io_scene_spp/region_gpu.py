"""GPU acceleration for visible-face picks, UV rasterization and region previews.

All resources are temporary. CPU selection and coverage are available in
background mode, on very large scenes and on unsupported graphics backends.
"""
from contextlib import contextmanager
from math import sqrt

import numpy as np


@contextmanager
def render(color, depth=None):
    import gpu
    state = gpu.state
    old = state.blend_get(),state.depth_mask_get(),state.depth_test_get()
    frame = gpu.types.GPUFrameBuffer(color_slots=(color,),**({"depth_slot":depth} if depth else {}))
    try:
        with frame.bind():
            frame.viewport_set(0,0,color.width,color.height)
            state.blend_set("NONE")
            state.depth_mask_set(depth is not None)
            state.depth_test_set("LESS_EQUAL" if depth else "NONE")
            frame.clear(color=(0.,0.,0.,0.),**({"depth":1.} if depth else {}))
            yield frame
    finally:
        state.blend_set(old[0])
        state.depth_mask_set(old[1])
        state.depth_test_set(old[2])


def pick_shader():
    import gpu
    info = gpu.types.GPUShaderCreateInfo()
    link = gpu.types.GPUStageInterfaceInfo("spp_surface_pick")
    link.flat("FLOAT","label")
    info.push_constant("MAT4","transform")
    info.push_constant("FLOAT","flip")
    info.vertex_in(0,"VEC3","position")
    info.vertex_in(1,"FLOAT","triangle")
    info.vertex_out(link)
    info.fragment_out(0,"FLOAT","outputId")
    info.vertex_source("""
        void main() {
            gl_Position = transform * vec4(position,1.0);
            label = triangle;
        }
    """)
    info.fragment_source("""
        void main() {
            outputId = gl_FrontFacing == (flip < 0.0) ? 0.0 : label;
        }
    """)
    return gpu.shader.create_from_info(info)


def upload(mesh,indices):
    n = len(mesh.loop_triangles)
    if n>2_000_000 or len(mesh.vertices)>4_000_000:
        raise ValueError("Use the center-ray fallback")
    vertices = np.empty((len(mesh.vertices),3),np.float32)
    mesh.vertices.foreach_get("co",vertices.ravel())
    corners = np.empty((n,3),np.int32)
    mesh.loop_triangles.foreach_get("vertices",corners.ravel())
    tags = np.zeros(n,dtype=np.float32)
    if indices is not None:
        tags[indices] = np.arange(1,len(indices)+1,dtype=np.float32)
    return {"position":vertices[corners.ravel()],"triangle":tags.repeat(3)}


def values(frame,width,height):
    raw = frame.read_color(0,0,width,height,1,0,"FLOAT")
    # Blender's Python buffer advertises reversed strides.
    return np.asarray(raw).ravel(order="K").reshape(height,width)


class Visibility:
    """One depth pass per marquee. Other slots and visible objects also write depth."""
    def __init__(self,ctx,owner,model):
        import gpu
        from gpu_extras.batch import batch_for_shader
        r = ctx.region
        scale = min(1.,sqrt(8_388_608/(r.width*r.height)))
        w,h = self.size = max(1,round(r.width*scale)),max(1,round(r.height*scale))
        self.scale = np.array((w/r.width,h/r.height))
        self.count = len(model.indices)
        color = gpu.types.GPUTexture((w,h),format="R32F")
        depth = gpu.types.GPUTexture((w,h),format="DEPTH_COMPONENT32F")
        shader = pick_shader()
        deps = ctx.evaluated_depsgraph_get()
        with render(color,depth) as frame:
            for obj in ctx.visible_objects:
                if obj.type!="MESH" or obj.display_type in {"WIRE","BOUNDS"}:
                    continue
                ev = obj.evaluated_get(deps)
                det = ev.matrix_world.to_3x3().determinant()
                if not len(ev.data.polygons) or not det:
                    continue
                inputs = upload(ev.data,model.indices if obj==owner else None)
                batch = batch_for_shader(shader,"TRIS",inputs)
                shader.bind()
                shader.uniform_float("transform",ctx.region_data.perspective_matrix @ ev.matrix_world)
                shader.uniform_float("flip",float(det))
                batch.draw(shader)
            self.ids = values(frame,w,h).astype(np.int32)

    def inside(self,indices,start,end):
        x0,y0 = np.floor(np.minimum(start,end)*self.scale).clip(0,self.size).astype(int)
        x1,y1 = (np.floor(np.maximum(start,end)*self.scale)+1).clip(0,self.size).astype(int)
        include = np.zeros(self.count+1,bool)
        include[self.ids[y0:y1,x0:x1]] = True
        return indices[include[indices+1]]


def raster_shader():
    import gpu
    info = gpu.types.GPUShaderCreateInfo()
    info.vertex_in(0,"VEC2","uv")
    info.fragment_out(0,"FLOAT","coverage")
    info.vertex_source("void main(){ gl_Position = vec4(2.0 * uv - vec2(1.0), 0.0, 1.0); }")
    info.fragment_source("void main(){ coverage = 1.0; }")
    return gpu.shader.create_from_info(info)


def raster(uv,width,height,aa):
    import gpu
    from gpu_extras.batch import batch_for_shader
    factor = 2 if aa else 1
    w,h = width*factor,height*factor
    if w*h>16_777_216 or max(w,h)>4096:
        raise ValueError("Large tile needs strip rasterization")
    color = gpu.types.GPUTexture((w,h),format="R8")
    sh = raster_shader()
    batch = batch_for_shader(sh,"TRIS",{"uv":np.ascontiguousarray(uv,np.float32).reshape(-1,2)})
    with render(color) as frame:
        sh.bind()
        batch.draw(sh)
        pixels = values(frame,w,h)
        if aa:
            return pixels.reshape(height,2,width,2).mean(axis=(1,3))
        return pixels.copy()


# A material-preview viewport can expose an empty depth attachment in POST_VIEW.
# Keep a private depth image, keyed by camera and visible mesh transforms, so
# overlay pixels remain occluded even with native overlays disabled.
DEPTH_TEST = """
    ivec2 pos = ivec2(floor(gl_FragCoord.xy * pixelScale));
    float surface = texelFetch(visibleDepth,pos,0).r;
    float slope = max(fwidth(gl_FragCoord.z),min(0.00004,fwidth(surface)));
    if (gl_FragCoord.z > surface+max(0.0000006,1.25*slope)) discard;
"""


def add_depth(info,slot=0):
    info.sampler(slot,"FLOAT_2D","visibleDepth")
    info.push_constant("VEC2","pixelScale")


def depth_shader():
    import gpu
    info = gpu.types.GPUShaderCreateInfo()
    info.push_constant("MAT4","transform")
    info.vertex_in(0,"VEC3","position")
    info.fragment_out(0,"FLOAT","distanceZ")
    info.vertex_source("void main(){ gl_Position = transform * vec4(position,1.0); }")
    info.fragment_source("void main(){ distanceZ = gl_FragCoord.z; }")
    return gpu.shader.create_from_info(info)


class DepthPass:
    def __init__(self):
        self.key = self.shader = self.depth = self.color = None
        self.batch = {}

    def prepare(self,ctx):
        import gpu
        from gpu_extras.batch import batch_for_shader
        r = ctx.region
        scale = min(1.,sqrt(8_388_608/(r.width*r.height)))
        w,h = max(1,round(r.width*scale)),max(1,round(r.height*scale))
        self.scale = w/r.width,h/r.height
        view = ctx.region_data.perspective_matrix
        deps = ctx.evaluated_depsgraph_get()
        models = []
        for obj in ctx.visible_objects:
            if obj.type!="MESH" or obj.display_type in {"WIRE","BOUNDS"}:
                continue
            ev = obj.evaluated_get(deps)
            mesh = ev.data
            if not mesh.polygons:
                continue
            key = (obj.session_uid,len(mesh.vertices),len(mesh.loop_triangles))
            models.append((key,mesh,view @ ev.matrix_world))
        key = (w,h,tuple((k,tuple(np.asarray(m).ravel())) for k,_,m in models))
        if self.key==key:
            return
        if self.shader is None:
            self.shader = depth_shader()
        if not self.color or self.color.width!=w or self.color.height!=h:
            self.depth = gpu.types.GPUTexture((w,h),format="DEPTH_COMPONENT32F")
            self.color = gpu.types.GPUTexture((w,h),format="R32F")
        batches = {}
        with render(self.color,self.depth):
            for k,mesh,transform in models:
                batch = self.batch.get(k)
                if batch is None:
                    if k[1]>4_000_000 or k[2]>2_000_000:
                        continue
                    verts = np.empty((k[1],3),np.float32)
                    tris = np.empty((k[2],3),np.int32)
                    mesh.vertices.foreach_get("co",verts.ravel())
                    mesh.loop_triangles.foreach_get("vertices",tris.ravel())
                    batch = batch_for_shader(self.shader,"TRIS",{"position":verts},indices=tris)
                self.shader.bind()
                self.shader.uniform_float("transform",transform)
                batch.draw(self.shader)
                if k[2]<500_000 and len(batches)<40:
                    batches[k] = batch
        self.batch = batches
        self.key = key

    def bind(self,shader):
        shader.uniform_sampler("visibleDepth",self.color)
        shader.uniform_float("pixelScale",self.scale)


def preview_shader(flat):
    import gpu
    info = gpu.types.GPUShaderCreateInfo()
    info.push_constant("MAT4","transform")
    if not flat:
        add_depth(info)
    info.push_constant("VEC4","tint")
    info.vertex_in(0,"VEC3","position")
    info.fragment_out(0,"VEC4","outColor")
    info.vertex_source("""
        void main() {
            gl_Position = transform * vec4(position,1.0);
        }
    """)
    info.fragment_source("void main(){"+("" if flat else DEPTH_TEST)+"outColor=tint; }")
    return gpu.shader.create_from_info(info)


def matrix(ctx,obj,flat):
    if not flat:
        ev = obj.evaluated_get(ctx.evaluated_depsgraph_get())
        return ctx.region_data.perspective_matrix @ ev.matrix_world
    from mathutils import Matrix
    from .region_mesh import transform
    r = ctx.region
    a,b = transform(r)*np.array([[2./r.width],[2./r.height]])
    return Matrix(((a[0],0.,0.,a[2]-1),(0.,b[1],0.,b[2]-1),
                   (0.,0.,1.,0.),(0.,0.,0.,1.)))


class Preview:
    """Reusable mesh edges plus the current highlighted triangles."""
    def __init__(self,flat):
        self.flat = flat
        self.shader = self.wire = self.selected = self.border = None
        self.style = self.which = None
        self.failed = False
        self.depth = None if flat else DepthPass()

    def draw(self,ctx,obj,model,ids,mode,outline,reverse):
        import gpu
        from gpu_extras.batch import batch_for_shader
        if self.failed or (not outline and not len(ids)):
            return
        state = gpu.state
        old = state.blend_get(),state.depth_mask_get(),state.depth_test_get(),state.line_width_get()
        try:
            if self.shader is None:
                self.shader = preview_shader(self.flat)
            if self.depth:
                self.depth.prepare(ctx)
            sh = self.shader
            def batch(kind,points):
                if self.flat:
                    points = np.pad(points,((0,0),(0,1)))
                return batch_for_shader(sh,kind,{"position":np.ascontiguousarray(points,np.float32)})
            coords = model.uv if self.flat else model.co
            if outline and self.style!=mode:
                edges = model.wire(self.flat,mode)
                self.wire = (batch("LINES",coords.reshape(-1,coords.shape[2])[edges.ravel()])
                             if len(edges) else None)
                self.style = mode
            if ids is not self.which:
                self.selected = batch("TRIS",coords[ids].reshape(-1,coords.shape[2])) if len(ids) else None
                self.border = None
                if 0<len(ids)<=65536:
                    edges = model.boundary(self.flat,ids)
                    if len(edges):
                        self.border = batch("LINES",coords.reshape(-1,coords.shape[2])[edges.ravel()])
                self.which = ids
            state.blend_set("ALPHA")
            state.depth_mask_set(False)
            state.depth_test_set("NONE")
            state.line_width_set(1.)
            sh.bind()
            if self.depth:
                self.depth.bind(sh)
            sh.uniform_float("transform",matrix(ctx,obj,self.flat))
            if self.selected:
                sh.uniform_float("tint",(1.,.23,.08,.5) if reverse else (.05,.88,.58,.44))
                self.selected.draw(sh)
            if outline and self.wire:
                alpha = .19 if len(model.co)<3600 else .085
                sh.uniform_float("tint",(.65,.83,.94,alpha))
                self.wire.draw(sh)
            if self.border:
                sh.uniform_float("tint",(1.,.41,.15,.94) if reverse else (.31,1.,.72,.93))
                self.border.draw(sh)
        except Exception as exc:
            self.failed = True
            print("Painter region overlay:",exc)
        finally:
            state.blend_set(old[0])
            state.depth_mask_set(old[1])
            state.depth_test_set(old[2])
            state.line_width_set(old[3])
