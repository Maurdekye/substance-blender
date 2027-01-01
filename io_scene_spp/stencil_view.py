"""A screen-space mask guide drawn behind the Painter controls."""
from math import atan2, ceil, cos, hypot, isfinite, pi, sin, tau
from typing import NamedTuple

import bpy

from . import tip_stack

GUIDE = "_spp_screen_opacity"
REPEAT = "_spp_stencil_repeat"
X, Y = 1, 2
_warned = False


def sync_native(brush):
    if enabled(brush) and brush.is_editable and not brush.library:
        brush.mask_overlay_alpha = opacity(brush) if _warned and brush.use_secondary_overlay else 0


def native_guides():
    for brush in bpy.data.brushes:
        if brush.get("spp_local_tip"):
            sync_native(brush)


def reset():
    global _warned
    if bpy.app.timers.is_registered(native_guides):
        bpy.app.timers.unregister(native_guides)
    _warned = False


def enabled(brush):
    return bool(brush and GUIDE in brush)


def opacity(brush):
    return int(brush.get(GUIDE,brush.mask_overlay_alpha))


def set_opacity(brush,value):
    value = min(100,max(0,round(value)))
    if enabled(brush):
        brush[GUIDE] = value
        sync_native(brush)
    else:
        brush.mask_overlay_alpha = value


def manage(brush):
    if (tip_stack.screen(brush) and brush.mask_texture and
            brush.mask_texture.type=="IMAGE" and brush.mask_texture.image and not enabled(brush)):
        brush[GUIDE] = brush.mask_overlay_alpha
        # Blender's native stencil ignores the overlay switch, even over UI.
        sync_native(brush)


def release(brush):
    if enabled(brush) and brush.is_editable and not brush.library:
        brush.mask_overlay_alpha = opacity(brush) if brush.use_secondary_overlay else 0
        del brush[GUIDE]


def release_all():
    for b in getattr(bpy.data,"brushes",()):
        if b.get("spp_local_tip"):
            release(b)


def repeat(brush):
    return int(brush.get(REPEAT,0)) & 3


def counts(brush):
    tex = brush.mask_texture
    if not tex or tex.type!="IMAGE" or tex.extension!="REPEAT":
        return 1,1
    return max(1,tex.repeat_x),max(1,tex.repeat_y)


def dimension(brush):
    rx,ry = counts(brush)
    u,v = brush.mask_stencil_dimension
    return u/rx,v/ry


def repeated(half,axis,extent):
    # Odd counts keep one repeat exactly centered on the original stencil.
    return min(511,1+2*ceil(extent/(2*max(half,1.)))) if axis else 1


def resize(brush,half,mode=None):
    w,h = (max(1.,min(float(t),65536.)) for t in half)
    mode = repeat(brush) if mode is None else mode
    tex = brush.mask_texture
    if tex and tex.type=="IMAGE":
        if mode or repeat(brush):
            rx = repeated(w,mode & X,8192.)
            ry = repeated(h,mode & Y,8192.)
            target = ("REPEAT" if mode else "CLIP",rx,ry)
            if (tex.extension,tex.repeat_x,tex.repeat_y)!=target:
                if not tex.is_editable or tex.users>1:
                    tex = tex.copy()
                    brush.mask_texture = tex
                tex.extension,tex.repeat_x,tex.repeat_y = target
            brush[REPEAT] = mode
        else:
            rx,ry = counts(brush)
        brush.mask_stencil_dimension = (w*rx,h*ry)
    else:
        brush.mask_stencil_dimension = (w,h)


def toggle(brush,axis):
    if not brush.mask_texture or brush.mask_texture.type!="IMAGE":
        raise ValueError("Choose an image stencil first")
    resize(brush,dimension(brush),repeat(brush)^axis)


def copy_guide(src,dst):
    if enabled(src):
        dst[GUIDE] = opacity(src)
        sync_native(dst)
    else:
        release(dst)
        dst.mask_overlay_alpha = src.mask_overlay_alpha
    if dst.mask_texture and src.mask_texture:
        resize(dst,dimension(src),repeat(src))
    else:
        dst[REPEAT] = repeat(src)
        dst.mask_stencil_dimension = src.mask_stencil_dimension


class Pose(NamedTuple):
    center: tuple
    half: tuple
    angle: float
    tile: int


def read(brush):
    return Pose(tuple(brush.mask_stencil_pos),dimension(brush),brush.mask_texture_slot.angle,repeat(brush))


def write(brush,p):
    if not all(isfinite(v) for v in (*p.center,*p.half,p.angle)):
        raise ValueError("Use finite stencil coordinates")
    brush.mask_stencil_pos = p.center
    brush.mask_texture_slot.angle = p.angle%tau
    if p.tile!=repeat(brush) or p.half!=dimension(brush):
        resize(brush,p.half,p.tile)


def change(p,kind,start,end,snap=False):
    cx,cy = p.center
    dx,dy = end[0]-start[0],end[1]-start[1]
    if kind=="MOVE":
        return p._replace(center=(cx+dx,cy+dy))
    sx,sy = start[0]-cx,start[1]-cy
    ex,ey = end[0]-cx,end[1]-cy
    if kind=="TURN":
        angle = p.angle+((atan2(ey,ex)-atan2(sy,sx)) if hypot(sx,sy)>8 else dx*.012)
        if snap:
            angle = round(angle*2/pi)*pi/2
        return p._replace(angle=angle%tau)
    if kind=="ZOOM":
        f = 2.**max(-12,min(12,(dx+dy)/170.))
    else:
        f = hypot(ex,ey)/max(2.,hypot(sx,sy))
    return scale(p,f)


def scale(p,f):
    w,h = p.half
    f = min(8192/max(1.,w,h),max(2./max(1.,min(w,h)),f))
    return p._replace(half=(w*f,h*f))


def shader():
    import gpu
    from . import sheet_render
    info = gpu.types.GPUShaderCreateInfo()
    io = gpu.types.GPUStageInterfaceInfo("spp_stencil_uv")
    io.smooth("VEC2","uv")
    info.vertex_in(0,"VEC2","corner")
    info.vertex_out(io)
    info.sampler(0,"FLOAT_2D","guideMask")
    info.push_constant("MAT4","transform")
    info.push_constant("VEC4","bounds")
    info.push_constant("VEC4","orientation")
    info.push_constant("VEC4","tiling")
    info.fragment_out(0,"VEC4","pixelColor")
    info.vertex_source("""
        void main() {
            uv = corner;
            vec2 p = (corner*2.0-1.0)*bounds.zw;
            vec2 r = vec2(orientation.x*p.x-orientation.y*p.y,
                          orientation.y*p.x+orientation.x*p.y);
            gl_Position = transform * vec4(bounds.xy+r,0.0,1.0);
        }
    """)
    info.fragment_source("""
        void main() {
            vec2 gridUV = uv*tiling.xy;
            float mask = textureGrad(guideMask,fract(gridUV),dFdx(gridUV),dFdy(gridUV)).r;
            mask = mix(mask,mask*mask,orientation.w);
            float amount = orientation.z*(1.0-clamp(mask,0.0,1.0));
            pixelColor = vec4(0.002,0.004,0.007,amount);
        }
    """)
    program = gpu.shader.create_from_info(info)
    return program,sheet_render.corners(program)


def draw(ctx,cache,force=False):
    global _warned
    if _warned:
        return
    try:
        _draw(ctx,cache,force)
    except Exception as exc:
        # A driver may lack this shader. Do not disable the rest of the workspace.
        print("Painter stencil guide unavailable, using Blender overlay",str(exc)[:160],flush=True)
        _warned = True
        bpy.app.timers.register(native_guides)


def _draw(ctx,cache,force):
    b = tip_stack.active(ctx)
    if (not enabled(b) or not b.mask_texture or b.mask_overlay_alpha or
            not (force or (b.use_secondary_overlay and opacity(b)>0))):
        return
    if ctx.area.type=="IMAGE_EDITOR" and ctx.space_data.mode!="PAINT":
        return
    tex = b.mask_texture
    if tex.type!="IMAGE" or not tex.image or not min(tex.image.size):
        return
    import gpu
    if not getattr(cache,"stencil",None):
        cache.stencil = shader()
    program,quad = cache.stencil
    image = gpu.texture.from_image(tex.image)
    angle = b.mask_texture_slot.angle
    alpha = opacity(b)*.01
    previous = gpu.state.blend_get()
    try:
        gpu.state.blend_set("ALPHA")
        program.bind()
        program.uniform_sampler("guideMask",image)
        program.uniform_float("bounds",(*b.mask_stencil_pos,*b.mask_stencil_dimension))
        program.uniform_float("orientation",(cos(angle),sin(angle),max(.27,alpha) if force else alpha,
                                             float(tip_stack.ERASING in b)))
        program.uniform_float("tiling",(*counts(b),0.,0.))
        program.uniform_float("transform",gpu.matrix.get_projection_matrix()@gpu.matrix.get_model_view_matrix())
        quad.draw(program)
    finally:
        gpu.state.blend_set(previous)
