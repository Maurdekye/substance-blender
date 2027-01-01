"""Preview a surface path directly on mesh fragments in both views.

A tiny table holds projected chords. Groups of sixteen share a bounding box.
No temporary Blender data or material changes are needed while dragging.
"""
import numpy as np

from . import drawkit, path_raster, region_gpu


def shader(flat,bake=None):
    import gpu
    info = gpu.types.GPUShaderCreateInfo()
    io = gpu.types.GPUStageInterfaceInfo("spp_path_interface" if bake is None else "spp_bake_interface")
    if bake:
        io.flat("VEC3","basePoint")
        io.flat("VEC2","baseTexel")
        io.flat("VEC3","stepX")
        io.flat("VEC3","stepY")
    else:
        io.smooth("VEC3","co")
    io.smooth("VEC2","tile")
    io.flat("VEC3","facing")
    info.vertex_in(0,"VEC3","position")
    info.vertex_in(1,"VEC2","uv")
    info.vertex_in(2,"VEC3","plane")
    if bake:
        info.vertex_in(3,"VEC2","originUV")
        info.vertex_in(4,"VEC3","worldX")
        info.vertex_in(5,"VEC3","worldY")
    info.vertex_out(io)
    info.push_constant("MAT4","transform")
    info.push_constant("VEC4","style")
    info.push_constant("VEC4","layoutData")
    info.push_constant("VEC4","tint")
    info.sampler(0,"FLOAT_2D","curveData")
    info.sampler(1,"FLOAT_2D","stamp")
    if not flat:
        region_gpu.add_depth(info,2)
    info.fragment_out(0,"FLOAT" if bake=="MASK" else "VEC4","outputColor")
    if bake is not None:
        info.depth_write("ANY")
    info.vertex_source("""
        void main() {
            """ + ("""
            basePoint = position;
            baseTexel = originUV;
            stepX = worldX;
            stepY = worldY;
            """ if bake else "co = position;") + """
            tile = uv;
            facing = plane;
            gl_Position = transform*""" + ("vec4(uv,0.0,1.0);" if flat else "vec4(position,1.0);") + """
        }
    """)
    finish = "outputColor = vec4(clamp(ink,vec3(0.0),vec3(1.0)),amount*style.w*tint.w);"
    if bake:
        finish = "gl_FragDepth = clamp(near2/max(1.e-12,reach*reach),0.0,1.0);" + (
            "outputColor = amount*style.w;" if bake=="MASK" else finish)
    info.fragment_source("""
        vec4 pathSample(vec2 point) {
            """ + ("""
            ivec2 dim = textureSize(stamp,0);
            vec2 p = clamp(point*vec2(dim)-.5,vec2(0.0),vec2(dim-1));
            ivec2 low = ivec2(p);
            ivec2 high = min(low+1,dim-1);
            vec2 t = p-vec2(low);
            vec4 p0 = mix(texelFetch(stamp,low,0),texelFetch(stamp,ivec2(high.x,low.y),0),t.x);
            vec4 p1 = mix(texelFetch(stamp,ivec2(low.x,high.y),0),texelFetch(stamp,high,0),t.x);
            vec4 result = mix(p0,p1,t.y);
            """ + ("return result.rrrr;" if bake=="MASK" else "return result;") if bake else
            "return textureLod(stamp,point,0.0);") + """
        }
        void main() {
            """ + ("""
            vec2 deltaUV = gl_FragCoord.xy-baseTexel;
            vec3 dx = stepX;
            vec3 dy = stepY;
            vec3 co = basePoint+dx*deltaUV.x+dy*deltaUV.y;
            """ if bake else """
            vec3 dx = dFdx(co);
            vec3 dy = dFdy(co);
            """) + """
            """ + ("" if flat else region_gpu.DEPTH_TEST) + """
            if (any(greaterThan(abs(tile-vec2(.5)),vec2(.5)))) discard;
            float width = style.x;
            float radius = .5*width;
            float depth = style.y*width;
            float pitch = layoutData.x;
            float offset = layoutData.y;
            int bits = int(layoutData.z);
            float total = layoutData.w;
            int count = textureSize(curveData,0).x-1;
            float reach = length(vec2(radius,depth));
            float near2 = reach*reach*1.1;
            float arc = 0.0;
            float across = 0.0;
            float amount = 0.0;
            float ratio = 1.0;
            for (int groupIndex=0;groupIndex<count;groupIndex+=16) {
                vec3 lo = texelFetch(curveData,ivec2(groupIndex,2),0).xyz;
                vec3 hi = texelFetch(curveData,ivec2(groupIndex,3),0).xyz;
                if (any(lessThan(co,lo-vec3(reach))) || any(greaterThan(co,hi+vec3(reach)))) continue;
                vec4 a = texelFetch(curveData,ivec2(groupIndex,0),0);
                for (int k=groupIndex;k<min(count,groupIndex+16);k++) {
                    vec4 b = texelFetch(curveData,ivec2(k+1,0),0);
                    vec4 start = a;
                    a = b;
                    float len = max(1.e-8,length(b.xyz-start.xyz));
                    vec3 along = (b.xyz-start.xyz)/len;
                    vec3 delta = co-start.xyz;
                    float d = dot(delta,along);
                    float u = clamp(d,0.0,len);
                    vec3 rem = delta-u*along;
                    float dist2 = dot(rem,rem);
                    if (dist2>=near2) continue;
                    vec4 na = texelFetch(curveData,ivec2(k,1),0);
                    vec4 nb = texelFetch(curveData,ivec2(k+1,1),0);
                    if (dot(facing,na.xyz+nb.xyz)<=.04) continue;
                    vec4 nf = mix(na,nb,u/len);
                    vec3 n = normalize(nf.xyz);
                    float z = dot(rem,n);
                    if (abs(z)>depth) continue;
                    float edge = sqrt(max(0.0,dist2-z*z));
                    vec3 acrossDir = normalize(cross(n,along));
                    float px = clamp(length(vec2(dot(dx,acrossDir),dot(dy,acrossDir))),1.e-8,radius*.65);
                    float factor = (bits & 1)!=0 ? max(.0001,nf.w) : 1.0;
                    float soft = max(px,style.z*width*factor);
                    float weight = clamp((radius*factor-edge)/soft+.5,0.0,1.0);
                    if ((bits & 1)!=0) weight *= min(1.0,width*nf.w/px);
                    if ((bits & 2)!=0) weight *= nf.w;
                    if (weight<=0.0) continue;
                    near2 = dist2;
                    ratio = factor;
                    arc = start.w+u;
                    if ((bits & 4)==0) {
                        float aa = clamp(length(vec2(dot(dx,along),dot(dy,along))),1.e-8,radius*.65);
                        if (k==0) {
                            if ((bits & 8)!=0) arc += min(d,0.0);
                            else weight *= clamp(d/aa+.5,0.0,1.0);
                        }
                        if (k==count-1) {
                            if ((bits & 8)!=0) arc += max(d-len,0.0);
                            else weight *= clamp((len-d)/aa+.5,0.0,1.0);
                        }
                    }
                    amount = weight;
                    float side = dot(rem,acrossDir);
                    if ((bits & 8)==0) side = side<0.0 ? -edge : edge;
                    across = clamp(.5+side/(width*ratio),0.0,1.0);
                }
            }
            if (amount<=0.0) discard;
            if ((bits & 16)!=0) across = 1.0-across;
            vec3 ink = tint.rgb;
            if ((bits & 8)!=0) {
                float first = ceil((arc-radius-offset)/pitch);
                float alpha = 0.0;
                for (int j=0;j<min(54,int(width/pitch)+2);j++) {
                    float center = (first+float(j))*pitch+offset;
                    float u = (arc-center)/(width*ratio)+.5;
                    if (u<0.0 || u>1.0) continue;
                    if ((bits & 4)==0 && (center<-.000001 || center>total+.000001)) continue;
                    alpha = max(alpha,pathSample(vec2(u,across)).a);
                }
                amount *= alpha;
            } else if ((bits & 32)!=0) {
                float u = (arc-offset)/pitch;
                if ((bits & 64)!=0) {
                    if (u<-.000001 || u>1.000001) discard;
                    u = clamp(u,0.0,1.0);
                } else {
                    bool reverseTile = (bits & 128)!=0 && mod(floor(u),2.0)>0.5;
                    u = reverseTile ? 1.0-fract(u) : fract(u);
                }
                vec4 pixel = pathSample(vec2(u,across));
                amount *= pixel.a;
                if ((bits & 256)!=0) ink = pixel.rgb/max(pixel.a,.0001);
            }
            """ + finish + """
        }
    """)
    return gpu.shader.create_from_info(info)


def upload(data,kind):
    import gpu
    buf = gpu.types.Buffer("FLOAT",data.size,np.ascontiguousarray(data,np.float32).ravel())
    return gpu.types.GPUTexture((data.shape[1],data.shape[0]),format=kind,data=buf)


def chords(curve):
    n = len(curve.s)
    a = np.zeros((4,n,4),"f")
    a[0,:,:3],a[0,:,3] = curve.xyz,curve.s
    a[1,:,:3],a[1,:,3] = curve.normals,curve.pressure
    for k in range(0,n-1,16):
        points = curve.xyz[k:k+17]
        a[2,k,:3],a[3,k,:3] = points.min(0),points.max(0)
    return upload(a,"RGBA32F")


def bitmap(image):
    if image is None:
        rgba = np.ones((1,1,4),"f")
    else:
        # Keep the work texture modest even for a very large source decal.
        step = max(1,(max(image.shape[:2])+2047)//2048)
        data = image[::step,::step]
        if image.ndim==3:
            rgba = data.copy()
            rgba[:,:,:3] *= rgba[:,:,3:]
        else:
            rgba = np.ones((*data.shape,4),"f")
            rgba[:,:,3] = data
    return upload(rgba,"RGBA16F")


def flags(data,curve,image):
    return (data["pressure_width"]+2*data["pressure_flow"]+4*curve.closed+
            8*(data["stroke"]=="DABS")+16*data["flip"]+32*(image is not None)+
            64*(data["fit"] in {"ONCE","STRETCH"})+128*data["mirror"]+
            256*(image is not None and image.ndim==3))


class Preview:
    def __init__(self):
        self.shaders = {}
        self.part = self.map = self.batch = self.stamp = None
        self.last_curve = self.last_image = None
        self.depth = region_gpu.DepthPass()
        self.disabled = False

    def draw(self,ctx,surface,curve,style,image,mask):
        import gpu
        from mathutils import Matrix
        from gpu_extras.batch import batch_for_shader
        if self.disabled:
            return
        old = gpu.state.blend_get(),gpu.state.depth_mask_get(),gpu.state.depth_test_get()
        try:
            flat = ctx.area.type=="IMAGE_EDITOR"
            if flat not in self.shaders:
                self.shaders[flat] = shader(flat)
            sh = self.shaders[flat]
            if curve.part!=self.part:
                ids = np.flatnonzero(surface.part==curve.part)
                self.batch = batch_for_shader(sh,"TRIS",{
                    "position":surface.co[ids].reshape(-1,3).astype("f"),
                    "uv":surface.uv[ids].reshape(-1,2).astype("f"),
                    "plane":np.repeat(surface.face_normals[ids].astype("f"),3,axis=0)})
                self.part = curve.part
            if curve is not self.last_curve:
                self.map = chords(curve)
                self.last_curve = curve
            if self.stamp is None or image is not self.last_image:
                self.stamp = bitmap(image)
                self.last_image = image
            size = image.shape[:2] if image is not None else (1,1)
            step,offset = path_raster.mapping(curve,style,size)
            if flat:
                r = ctx.region
                u,v = r.view2d.region_to_view(0,0)
                x,y = r.view2d.region_to_view(r.width,r.height)
                if x<=u or y<=v:
                    return
                transform = Matrix(((2/(x-u),0,0,-(u+x)/(x-u)),(0,2/(y-v),0,-(v+y)/(y-v)),
                                    (0,0,1,0),(0,0,0,1)))
            else:
                self.depth.prepare(ctx)
                scale = Matrix.Scale(surface.span,4)
                transform = ctx.region_data.perspective_matrix @ Matrix.Translation(surface.world((0,0,0))) @ scale
            gpu.state.blend_set("ALPHA")
            gpu.state.depth_mask_set(False)
            gpu.state.depth_test_set("NONE")
            sh.bind()
            if not flat:
                self.depth.bind(sh)
            sh.uniform_float("transform",transform)
            sh.uniform_float("layoutData",(step,offset,float(flags(style,curve,image)),curve.total))
            sh.uniform_float("style",tuple(style[k] for k in ("width","depth","feather","opacity")))
            color = drawkit.srgb(style["color"])[:3]
            if mask:
                color = (1.,1.,1.) if style["reveal"] else (.025,.025,.025)
            sh.uniform_float("tint",(*color,.94))
            sh.uniform_sampler("curveData",self.map)
            sh.uniform_sampler("stamp",self.stamp)
            self.batch.draw(sh)
        except Exception as exc:
            self.disabled = True
            print("Painter path preview:",exc)
        finally:
            gpu.state.blend_set(old[0])
            gpu.state.depth_mask_set(old[1])
            gpu.state.depth_test_set(old[2])
