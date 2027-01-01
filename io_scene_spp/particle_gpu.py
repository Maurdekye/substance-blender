"""Draw analytic surface capsules in UV space and preview the deposited paint."""
import numpy as np

from . import particle_render, region_gpu


def make_shader():
    import gpu
    info = gpu.types.GPUShaderCreateInfo()
    io = gpu.types.GPUStageInterfaceInfo("spp_capsules")
    for i,(name,typ) in enumerate((("position","VEC2"),("segment","VEC3"),("relative","VEC3"),
              ("axisX","VEC3"),("axisY","VEC3"),("falloff","VEC4"),("origin","VEC2"),
              ("planes","VEC4"),("pixel","FLOAT"))):
        info.vertex_in(i,typ,name)
        if i:
            io.flat(typ,"c"+name)
    info.vertex_out(io)
    info.push_constant("VEC4","rect")
    info.push_constant("FLOAT","softness")
    info.fragment_out(0,"FLOAT","coverage")
    info.depth_write("ANY")
    info.vertex_source("""
        void main(){
            csegment = segment; crelative = relative;
            caxisX = axisX; caxisY = axisY;
            cfalloff = falloff; corigin = origin;
            cplanes = planes; cpixel = pixel;
            gl_Position = vec4((position-rect.xy)*rect.zw-1.0,0.0,1.0);
        }
    """)
    info.fragment_source("""
        void main(){
            vec2 st = gl_FragCoord.xy+rect.xy-corigin;
            float a = dot(st,cplanes.xy);
            float b = dot(st,cplanes.zw);
            if (min(a,b)<-0.000001 || a+b>1.000001) discard;
            vec3 localPos = crelative+st.x*caxisX+st.y*caxisY;
            float t = clamp(dot(localPos,csegment)/max(dot(csegment,csegment),1e-18),0.0,1.0);
            float d = length(localPos-csegment*t);
            float r = mix(cfalloff.x,cfalloff.y,t);
            float alpha = mix(cfalloff.z,cfalloff.w,t);
            float f = clamp(.5+(r*(1.-.36*softness)-d)/max(cpixel,.72*softness*r),0.,1.);
            coverage = f*f*(3.-2.*f)*min(1.,2.*r/cpixel)*alpha;
            gl_FragDepth = 1.-.995*coverage;
        }
    """)
    return gpu.shader.create_from_info(info)


def batch_data(shader,p):
    from gpu_extras.batch import batch_for_shader
    xy = p.low[:,None,:]+p.dims[:,None,:]*np.array(((0,0),(1,0),(1,1),(0,1)),"i")
    ids = np.arange(len(p),dtype=np.int32)[:,None,None]*4+np.array(((0,1,2),(0,2,3)),np.int32)
    def repeat(a):
        return np.ascontiguousarray(np.repeat(a.astype("f"),4,axis=0))
    attrs = dict(position=xy.reshape(-1,2).astype("f"),
                 segment=repeat(p.b-p.a),relative=repeat(p.base-p.a),axisX=repeat(p.dx),axisY=repeat(p.dy),
                 falloff=repeat(np.concatenate((p.r,p.gain),axis=1)),origin=repeat(p.origin),
                 planes=repeat(p.planes),pixel=repeat(p.width))
    return batch_for_shader(shader,"TRIS",attrs,indices=ids.reshape(-1,3))


def bake(domain,marks,size,softness,shader=None,partial=False):
    import gpu
    scale = particle_render.size_of(size)
    out = np.zeros(tuple(scale[::-1]),np.float32)
    shader = shader if shader is not None else make_shader()
    for p in particle_render.patches(domain,marks,scale):
        batch = batch_data(shader,p)
        x,y = map(int,p.low.min(0))
        w,h = map(int,(p.low+p.dims).max(0)-(x,y))
        tint = gpu.types.GPUTexture((w,h),format="R32F")
        depth = gpu.types.GPUTexture((w,h),format="DEPTH_COMPONENT32F")
        with region_gpu.render(tint,depth) as frame:
            shader.bind()
            shader.uniform_float("rect",(float(x),float(y),2./w,2./h))
            shader.uniform_float("softness",softness)
            batch.draw(shader)
            raw = frame.read_color(0,0,w,h,1,0,"FLOAT")
            raw.dimensions = w*h
            block = out[y:y+h,x:x+w]
            np.maximum(block,np.asarray(raw).reshape(h,w),out=block)
    if not np.isfinite(out).all() or (not partial and not out.any()):
        raise ValueError("Empty particle coverage")
    return np.clip(out,0.,1.,out=out)


def overlay_shader(flat):
    import gpu
    info = gpu.types.GPUShaderCreateInfo()
    io = gpu.types.GPUStageInterfaceInfo("spp_deposit")
    io.smooth("VEC2","coords")
    info.vertex_out(io)
    info.vertex_in(0,"VEC3","position")
    info.vertex_in(1,"VEC2","uv")
    info.push_constant("MAT4","transform")
    info.push_constant("VEC4","tint")
    info.sampler(0,"FLOAT_2D","ink")
    if not flat:
        region_gpu.add_depth(info,1)
    info.fragment_out(0,"VEC4","outColor")
    info.vertex_source("""
        void main() {
            coords = uv;
            gl_Position = transform * vec4(position,1.);
        }
    """)
    info.fragment_source("void main(){"+("" if flat else region_gpu.DEPTH_TEST)+"""
        if (min(coords.x,coords.y)<0. || max(coords.x,coords.y)>1.) discard;
        outColor = vec4(tint.rgb,tint.a*texture(ink,coords).r);
    }""")
    return gpu.shader.create_from_info(info)


class Preview:
    """One UV mask for both views. Keep camera depth during a stationary stroke."""
    def __init__(self):
        self.draws = {}
        self.depth = region_gpu.DepthPass()
        self.version = -1
        self.texture = None
        self.failed = False

    def draw(self,ctx,surface,mask,version,tint):
        import gpu
        from gpu_extras.batch import batch_for_shader
        from mathutils import Matrix
        from . import path_preview
        if self.failed:
            return
        state = gpu.state
        old = state.blend_get(),state.depth_mask_get(),state.depth_test_get()
        try:
            flat = ctx.area.type=="IMAGE_EDITOR"
            if flat not in self.draws:
                shader = overlay_shader(flat)
                if flat:
                    uv = np.array([(0,0),(1,0),(1,1),(1,1),(0,1),(0,0)],"f")
                    pos = np.pad(uv,((0,0),(0,1)))
                else:
                    uv = surface.uv.reshape(-1,2).astype("f")
                    pos = surface.co.reshape(-1,3).astype("f")
                batch = batch_for_shader(shader,"TRIS",dict(position=pos,uv=uv))
                self.draws[flat] = shader,batch
            sh,batch = self.draws[flat]
            if self.version!=version:
                self.texture = path_preview.upload(mask,"R32F")
                self.version = version
            if flat:
                transform = region_gpu.matrix(ctx,None,True)
            else:
                self.depth.prepare(ctx)
                world = Matrix.Translation(surface.world((0,0,0))) @ Matrix.Scale(surface.span,4)
                transform = ctx.region_data.perspective_matrix @ world
            state.blend_set("ALPHA")
            state.depth_mask_set(False)
            state.depth_test_set("NONE")
            sh.bind()
            if not flat:
                self.depth.bind(sh)
            sh.uniform_float("transform",transform)
            sh.uniform_float("tint",tint)
            sh.uniform_sampler("ink",self.texture)
            batch.draw(sh)
        except Exception as exc:
            self.failed = True
            print("Painter particle preview:",exc)
        finally:
            state.blend_set(old[0])
            state.depth_mask_set(old[1])
            state.depth_test_set(old[2])
