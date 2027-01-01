"""Temporary on-model preview. Use the viewport depth buffer and the chosen material.

The committed UV rasterizer also tests projector-space occlusion. The live
overlay is deliberately a guide and does not change the target's shader.
"""
import numpy as np


def shader():
    import gpu
    io = gpu.types.GPUStageInterfaceInfo("spp_stamp_interface")
    io.smooth("VEC3","projected")
    io.flat("FLOAT","facing")
    info = gpu.types.GPUShaderCreateInfo()
    info.push_constant("MAT4","transform")
    info.push_constant("VEC4","projectU")
    info.push_constant("VEC4","projectV")
    info.push_constant("VEC4","projectW")
    info.push_constant("VEC4","options")
    info.vertex_in(0,"VEC3","position")
    info.vertex_in(1,"VEC3","triangleNormal")
    info.vertex_out(io)
    info.sampler(0,"FLOAT_2D","decal")
    info.fragment_out(0,"VEC4","outputColor")
    info.vertex_source("""
        void main() {
            vec4 p = vec4(position, 1.0);
            projected = vec3(dot(projectU,p),dot(projectV,p),dot(projectW,p));
            facing = dot(triangleNormal,projectW.xyz);
            gl_Position = transform * p;
            gl_Position.z -= 0.000012 * gl_Position.w;
        }
    """)
    info.fragment_source("""
        void main() {
            if (any(greaterThan(abs(projected),vec3(0.5)))) discard;
            if (options.x < 0.5 && facing <= 0.0) discard;
            vec4 texel = texture(decal,projected.xy+vec2(0.5));
            float a = clamp(texel.a,0.0,1.0);
            vec3 c = max(texel.rgb,vec3(0.0));
            if (options.z > 0.5)
                c = mix(12.92*c,1.055*pow(c,vec3(1.0/2.4))-0.055,greaterThan(c,vec3(0.0031308)));
            if (options.y > 0.5) {
                if (options.y < 1.5) a *= dot(c,vec3(0.2126,0.7152,0.0722));
                c = vec3(0.45,0.96,0.78);
            }
            outputColor = vec4(clamp(c,vec3(0.0),vec3(1.0)),a*options.w);
        }
    """)
    return gpu.shader.create_from_info(info)


class Preview:
    def __init__(self):
        self.batch = self.shader = self.texture = None
        self.disabled = False

    def prepare(self,mesh,slot,image):
        import gpu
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
        normals = np.cross(xyz[:,1]-xyz[:,0],xyz[:,2]-xyz[:,0])
        self.shader = shader()
        self.batch = batch_for_shader(self.shader,"TRIS",{"position":xyz.reshape(-1,3),
                                       "triangleNormal":normals.repeat(3,axis=0)})
        self.texture = gpu.texture.from_image(image)

    def draw(self,context,obj,image,frame,mode,faces,gain=1.):
        import gpu
        if self.disabled or frame is None:
            return
        old = gpu.state.blend_get(),gpu.state.depth_test_get(),gpu.state.depth_mask_get()
        try:
            evaluated = obj.evaluated_get(context.evaluated_depsgraph_get())
            if self.batch is None:
                self.prepare(evaluated.data,obj.active_material_index,image)
            if self.disabled:
                return
            gpu.state.blend_set("ALPHA")
            gpu.state.depth_mask_set(False)
            gpu.state.depth_test_set("LESS_EQUAL")
            sh = self.shader
            sh.bind()
            sh.uniform_sampler("decal",self.texture)
            sh.uniform_float("transform",context.region_data.perspective_matrix @ evaluated.matrix_world)
            center, axes = frame
            for name,axis in zip(("projectU","projectV","projectW"),axes):
                sh.uniform_float(name,(*axis,-float(axis@center)))
            sh.uniform_float("options",(float(faces=="BOTH"),float({"DECAL":0,"LUMA":1,"ALPHA":2}[mode]),
                                       float(image.colorspace_settings.name=="sRGB"),.94*min(1.,gain)))
            self.batch.draw(sh)
        except Exception as exc:
            # Older backends and unsupported images still get the box outline.
            self.disabled = True
            print("Painter stamp preview:",exc)
        finally:
            gpu.state.blend_set(old[0])
            gpu.state.depth_test_set(old[1])
            gpu.state.depth_mask_set(old[2])
