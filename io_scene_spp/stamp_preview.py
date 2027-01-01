"""Temporary on-model preview. Use a viewport-sized mesh depth pass and the chosen material.

The committed UV rasterizer also tests projector-space occlusion. The live
overlay is deliberately a guide and does not change the target's shader.
"""
import numpy as np

from . import region_gpu


def shader(flat=False):
    import gpu
    io = gpu.types.GPUStageInterfaceInfo("spp_stamp_interface")
    io.smooth("VEC3","projected")
    io.flat("FLOAT","facing")
    io.smooth("VEC2","tile")
    info = gpu.types.GPUShaderCreateInfo()
    info.push_constant("MAT4","transform")
    info.push_constant("VEC4","projectU")
    info.push_constant("VEC4","projectV")
    info.push_constant("VEC4","projectW")
    info.push_constant("VEC4","options")
    info.vertex_in(0,"VEC3","position")
    info.vertex_in(1,"VEC3","triangleNormal")
    if flat:
        info.vertex_in(2,"VEC2","corner")
    info.vertex_out(io)
    info.sampler(0,"FLOAT_2D","decal")
    if not flat:
        info.sampler(1,"FLOAT_2D","visibleDepth")
    info.fragment_out(0,"VEC4","outputColor")
    info.vertex_source("""
        void main() {
            bool useUV = (int(options.z) & 3) == 3;
            vec4 p = vec4(useUV ? triangleNormal : position,1.0);
            tile = useUV ? p.xy : vec2(0.5);
            projected = vec3(dot(projectU,p),dot(projectV,p),dot(projectW,p));
            vec3 axis = cross(projectU.xyz,projectV.xyz);
            facing = dot(triangleNormal,axis) * sign(dot(axis,projectW.xyz));
            gl_Position = transform * """ + ("vec4(corner,0.0,1.0)" if flat else "vec4(position,1.0)") + """;
        }
    """)
    info.fragment_source("""
        void main() {
            """ + ("" if flat else region_gpu.DEPTH_TEST.replace("pixelScale","options.xy")) + """
            if (any(greaterThan(abs(projected),vec3(0.5)))) discard;
            if (any(greaterThan(abs(tile-vec2(0.5)),vec2(0.5)))) discard;
            int flags = int(options.z);
            int mode = flags & 3;
            if ((flags & 4) == 0 && facing <= 0.0) discard;
            vec4 texel = texture(decal,projected.xy+vec2(0.5));
            float a = clamp(texel.a,0.0,1.0);
            vec3 c = max(texel.rgb,vec3(0.0));
            // The viewport encodes linear RGB for display. Only the luminance
            // stencil samples the image's original sRGB channel values.
            if (mode==1 && (flags & 8)!=0)
                c = mix(12.92*c,1.055*pow(c,vec3(1.0/2.4))-0.055,greaterThan(c,vec3(0.0031308)));
            if (mode==1 || mode==2) {
                if (mode==1) a *= dot(c,vec3(0.2126,0.7152,0.0722));
                c = vec3(0.45,0.96,0.78);
            }
            outputColor = vec4(clamp(c,vec3(0.0),vec3(1.0)),a*options.w);
        }
    """)
    return gpu.shader.create_from_info(info)


def texture(image):
    import gpu
    if isinstance(image, np.ndarray):
        # The shelf can show a placement preview without creating a Blender image.
        rgba = image.copy()
        rgb = rgba[:,:,:3]
        rgb[:] = np.where(rgb <= .04045, rgb/12.92, ((rgb+.055)/1.055)**2.4)
        data = gpu.types.Buffer("FLOAT",rgba.size,np.ascontiguousarray(rgba,np.float32).ravel())
        return gpu.types.GPUTexture((rgba.shape[1],rgba.shape[0]),format="RGBA16F",data=data)
    else:
        return gpu.texture.from_image(image)


class Preview:
    def __init__(self):
        self.batch = self.shader = self.texture = None
        self.disabled = False
        self.depth = region_gpu.DepthPass()

    def prepare(self,mesh,slot,image,uv_source=False,flat=False):
        from gpu_extras.batch import batch_for_shader
        if len(mesh.vertices)>3000000 or len(mesh.loop_triangles)>1100000:
            self.disabled = True
            return
        triangles = mesh.loop_triangles
        slots = np.empty(len(triangles),np.int32)
        triangles.foreach_get("material_index",slots)
        ids = np.empty((len(triangles),3),np.int32)
        triangles.foreach_get("vertices",ids.ravel())
        vertices = np.empty((len(mesh.vertices),3),np.float32)
        mesh.vertices.foreach_get("co",vertices.ravel())
        xyz = vertices[ids[slots==slot]]
        if len(xyz) == 0:
            self.disabled = True
            return
        vertices = {"position":xyz.reshape(-1,3)}
        if uv_source or flat:
            if not mesh.uv_layers.active:
                self.disabled = True
                return
            uv = np.empty((len(mesh.loops),2),np.float32)
            mesh.uv_layers.active.uv.foreach_get("vector",uv.ravel())
            triangles.foreach_get("loops",ids.ravel())
            coords = uv[ids[slots==slot]].reshape(-1,2)
            if flat:
                vertices["corner"] = coords
        if uv_source:
            vertices["triangleNormal"] = np.pad(coords,((0,0),(0,1)))
        else:
            normals = np.cross(xyz[:,1]-xyz[:,0],xyz[:,2]-xyz[:,0])
            vertices["triangleNormal"] = normals.repeat(3,axis=0)
        self.shader = shader(flat)
        self.batch = batch_for_shader(self.shader,"TRIS",vertices)
        self.texture = texture(image)

    def draw(self,context,obj,image,frame,mode,faces,gain=1.,slot=None):
        import gpu
        if self.disabled or frame is None:
            return
        old = gpu.state.blend_get(),gpu.state.depth_test_get(),gpu.state.depth_mask_get()
        try:
            evaluated = obj.evaluated_get(context.evaluated_depsgraph_get())
            flat = context.area.type=="IMAGE_EDITOR"
            if self.batch is None:
                self.prepare(evaluated.data,obj.active_material_index if slot is None else slot,image,
                             mode=="UV_DECAL",flat)
            if self.disabled:
                return
            gpu.state.blend_set("ALPHA")
            gpu.state.depth_mask_set(False)
            gpu.state.depth_test_set("NONE")
            if not flat:
                self.depth.prepare(context)
            sh = self.shader
            sh.bind()
            sh.uniform_sampler("decal",self.texture)
            if not flat:
                sh.uniform_sampler("visibleDepth",self.depth.color)
            if flat:
                from mathutils import Matrix
                r = context.region
                u,v = r.view2d.region_to_view(0,0)
                x,y = r.view2d.region_to_view(r.width,r.height)
                if x<=u or y<=v:
                    return
                transform = Matrix(((2/(x-u),0,0,-(u+x)/(x-u)),(0,2/(y-v),0,-(v+y)/(y-v)),
                                    (0,0,1,0),(0,0,0,1)))
            else:
                transform = context.region_data.perspective_matrix @ evaluated.matrix_world
            sh.uniform_float("transform",transform)
            center, axes = frame
            for name,axis in zip(("projectU","projectV","projectW"),axes):
                sh.uniform_float(name,(*axis,-float(axis@center)))
            # Keep the push constants within the portable 128-byte budget.
            flags = {"UV_DECAL":3,"DECAL":0,"LUMA":1,"ALPHA":2}[mode]
            if faces=="BOTH":
                flags |= 4
            if isinstance(image,np.ndarray) or image.colorspace_settings.name=="sRGB":
                flags |= 8
            scale = (1.,1.) if flat else self.depth.scale
            sh.uniform_float("options",(*scale,float(flags),min(1.,gain)))
            self.batch.draw(sh)
        except Exception as exc:
            # Older backends and unsupported images still get the box outline.
            self.disabled = True
            print("Painter stamp preview:",exc)
        finally:
            gpu.state.blend_set(old[0])
            gpu.state.depth_test_set(old[1])
            gpu.state.depth_mask_set(old[2])
