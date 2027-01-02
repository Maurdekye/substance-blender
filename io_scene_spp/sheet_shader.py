"""Fixed GPU programs for the UV preview. Project text never enters the shaders."""
from . import sheet


TEXTURES = ("lowerMap","upperMap","layerMask","strokeMap","gateMap")


def constants():
    for prefix,names in (("K",sheet.KINDS),("B",sheet.BLENDS),("T",sheet.TILES)):
        for i,name in enumerate(names):
            yield f"const int {prefix}_{name.upper()} = {i};"


def shader(final=False):
    import gpu
    io = gpu.types.GPUStageInterfaceInfo("spp_sheet_uv")
    io.smooth("VEC2","fragmentUV")
    info = gpu.types.GPUShaderCreateInfo()
    info.vertex_in(0,"VEC2","corner")
    info.vertex_out(io)
    info.push_constant("VEC4","uvRect")
    info.push_constant("VEC4","operation")
    info.fragment_out(0,"VEC4","pixelColor")
    if final:
        info.push_constant("MAT4","transform")
        info.push_constant("FLOAT","islandMode")
        info.sampler(0,"FLOAT_2D",TEXTURES[0])
        info.vertex_source("""
            void main() {
                // In island mode a second batch holds actual mesh UVs.
                vec2 position = islandMode>1.5 ? corner : uvRect.xy+uvRect.zw*corner;
                fragmentUV = islandMode>1.5 ? (corner-uvRect.xy)/uvRect.zw : corner;
                gl_Position = transform * vec4(position,0.0,1.0);
            }
        """)
        info.fragment_source(DISPLAY)
    else:
        for name in ("p0","p1","p2","p3"):
            info.push_constant("VEC4",name)
        for i,name in enumerate(TEXTURES):
            info.sampler(i,"FLOAT_2D",name)
        info.vertex_source("""
            void main() {
                fragmentUV = corner;
                gl_Position = vec4(corner*2.0-1.0,0.0,1.0);
            }
        """)
        info.fragment_source("\n".join(constants())+"\n"+MIXER)
    return gpu.shader.create_from_info(info)


DISPLAY = """
void main() {
    if (islandMode>1.5 && (any(lessThan(fragmentUV,vec2(0.0))) ||
                            any(greaterThan(fragmentUV,vec2(1.0))))) discard;
    vec2 uv = operation.x>0.5 ? fragmentUV : uvRect.xy+fragmentUV*uvRect.zw;
    vec4 source = texture(lowerMap,uv);
    vec3 c = source.rgb;
    if (operation.w>0.5) c = vec3(dot(c,vec3(0.2126,0.7152,0.0722)));
    if (operation.y>0.5) c = 0.5+0.5*c;
    c = clamp(c,0.0,1.0);
    // Blender 5.1 already encodes linear colors in the window framebuffer.
    // Show values from data maps directly, with neutral gray at 50 percent.
    if (operation.z<0.5) {
        c = mix(c/12.92,pow((c+0.055)/1.055,vec3(2.4)),greaterThan(c,vec3(0.04045)));
    }
    if (operation.x>1.5) {
        vec2 cell = floor(4.0*uv);
        float gray = mix(0.068,0.147,mod(cell.x+cell.y,2.0));
        c = mix(vec3(gray),c,source.a);
    }
    if (islandMode>0.5 && islandMode<1.5) c = mix(vec3(0.017,0.021,0.028),c,0.035);
    pixelColor = vec4(c,1.0);
}
"""


MIXER = """
vec2 coord(int bit) {
    if ((int(operation.w)&bit)!=0) return fragmentUV;
    return uvRect.xy+fragmentUV*uvRect.zw;
}

float luma(vec3 c) {
    return dot(c,vec3(0.2126,0.7152,0.0722));
}

vec3 ratio(vec3 a,vec3 b,vec3 fallback) {
    bvec3 zeros = equal(b,vec3(0.0));
    return mix(a/mix(b,vec3(1.0),zeros),fallback,zeros);
}

vec3 toHSV(vec3 c) {
    float high = max(c.x,max(c.y,c.z));
    float low = min(c.x,min(c.y,c.z));
    float d = high-low;
    if (d<1e-8 || high<=0.0) return vec3(0.0,0.0,high);
    float h;
    if (high==c.x) h = (c.y-c.z)/d;
    else if (high==c.y) h = 2.0+(c.z-c.x)/d;
    else h = 4.0+(c.x-c.y)/d;
    return vec3(fract(h/6.0),d/high,high);
}

vec3 toRGB(vec3 hsv) {
    vec3 t = fract(vec3(hsv.x)+vec3(0.0,2.0/3.0,1.0/3.0));
    vec3 hue = clamp(abs(6.0*t-3.0)-1.0,0.0,1.0);
    return hsv.z*mix(vec3(1.0),hue,hsv.y);
}

vec3 unitVector(vec3 v) {
    return v*inversesqrt(max(dot(v,v),1e-20));
}

vec3 normalBlend(int mode,vec3 a,vec3 b) {
    vec3 n;
    if (mode==B_WHITEOUT) {
        vec3 x = a*2.0-1.0;
        vec3 y = b*2.0-1.0;
        n = vec3(x.xy+y.xy,x.z*y.z);
    } else {
        vec3 t = 2.0*(mode==B_INVERSE ? b:a)-vec3(1.0,1.0,0.0);
        vec3 u = vec3(-2.0,-2.0,2.0)*(mode==B_INVERSE ? a:b)+vec3(1.0,1.0,-1.0);
        n = t*dot(t,u)-u*t.z;
    }
    return 0.5+0.5*unitVector(n);
}

vec3 blendValue(int mode,vec3 a,vec3 b,float f) {
    f = clamp(f,0.0,1.0);
    vec3 v = b;
    if (mode==B_MULTIPLY) v = a*b;
    else if (mode==B_ADD) v = a+b;
    else if (mode==B_SUBTRACT) v = a-b;
    else if (mode==B_SCREEN) v = a+b-a*b;
    else if (mode==B_OVERLAY) v = mix(2.0*a*b,1.0-2.0*(1.0-a)*(1.0-b),greaterThan(a,vec3(0.5)));
    else if (mode==B_SOFT_LIGHT) v = (1.0-a)*a*b+a*(a+b-a*b);
    else if (mode==B_DARKEN) v = min(a,b);
    else if (mode==B_LIGHTEN) v = max(a,b);
    else if (mode==B_DIFFERENCE) v = abs(a-b);
    else if (mode==B_DIVIDE) v = ratio(a,b,a);
    else if (mode==B_DODGE) {
        vec3 denom = 1.0-b*f;
        return mix(vec3(0.0),min(vec3(1.0),a/max(denom,vec3(1e-8))),greaterThan(a,vec3(0.0)));
    }
    else if (mode==B_BURN) v = clamp(1.0-(1.0-a)/max(b,vec3(1e-8)),0.0,1.0);
    else if (mode==B_LINEAR_LIGHT) v = a+2.0*b-1.0;
    else if (mode==B_EXCLUSION) v = a+b-2.0*a*b;
    else if (mode==B_HARD_LIGHT) v = a*min(2.0*b,vec3(1.0))+(1.0-a)*max(2.0*b-1.0,vec3(0.0));
    else if (mode==B_VIVID_LIGHT) v = clamp((a+min(2.0*b-1.0,vec3(0.0)))/
        max(min(2.0*b,2.0-2.0*b),vec3(1e-6)),0.0,1.0);
    else if (mode==B_PIN_LIGHT) v = min(max(a,2.0*b-1.0),2.0*b);
    else if (mode==B_ADD_SUB) v = a+b-0.5;
    else if (mode==B_LINEAR_BURN) v = a+b-1.0;
    else if (mode==B_REVERSE_SUB) v = b-a;
    else if (mode==B_REVERSE_DIV) v = ratio(b,a,vec3(0.0));
    else if (mode==B_WHITEOUT || mode==B_RNM || mode==B_INVERSE) v = normalBlend(mode,a,b);
    else if (mode==B_COLOR || mode==B_VALUE || mode==B_HUE || mode==B_SATURATION) {
        vec3 first = toHSV(a);
        vec3 second = toHSV(b);
        if (mode==B_VALUE) first.z = second.z;
        if (mode==B_SATURATION && first.y>0.0) first.y = second.y;
        if (mode==B_HUE && second.y>0.0) first.x = second.x;
        if (mode==B_COLOR && second.y>0.0) first.xy = second.xy;
        v = toRGB(first);
    }
    return mix(a,v,f);
}

vec3 tiledValue() {
    vec2 uv = coord(1)-p0.zw;
    vec2 point = vec2(dot(p1.xy,uv),dot(vec2(-p1.y,p1.x),uv))*p0.xy+0.5;
    vec2 dx = dFdx(point);
    vec2 dy = dFdy(point);
    vec2 dims = vec2(textureSize(lowerMap,0));
    vec2 level = clamp(round(log2(max(vec2(1.0),dims*sqrt(dx*dx+dy*dy)))),0.0,7.0);
    vec3 tile = level.x == level.y ? textureLod(lowerMap,fract(point),level.x).rgb :
                                    textureGrad(lowerMap,fract(point),dx,dy).rgb;
    int band = int(p1.z);
    if (band==T_INK) return tile;
    if (band==T_COLOR) return mix(p2.rgb,p3.rgb,clamp(tile.b*p2.a,0.0,1.0))*(1.0+p3.w*(2.0*tile.r-1.0));
    if (band==T_HEIGHT) return vec3(p2.x+p2.y*(2.0*tile.r-1.0));
    if (band==T_ROUGH) return vec3(clamp(p2.x+p2.y*(tile.g-0.5),0.0,1.0));
    if (band==T_AO) return vec3(clamp(p2.x+p2.y*(tile.r-1.0),0.0,1.0));
    vec2 d = tile.xy-0.5;
    vec2 tilted = vec2(dot(vec2(p1.x,-p1.y),d),dot(p1.yx,d))+0.5;
    return mix(p2.rgb,vec3(tilted,tile.z),p1.w);
}

void main() {
    int kind = int(operation.x);
    int mode = int(operation.y);
    float amount = operation.z;
    vec4 lo = texture(lowerMap,coord(1));
    vec4 hi = texture(upperMap,coord(2));
    vec3 result = lo.rgb;
    if (kind==K_LAYER) {
        float mask = luma(texture(layerMask,coord(4)).rgb);
        float strokes = luma(texture(strokeMap,coord(8)).rgb);
        vec4 paint = texture(gateMap,coord(16));
        float gate = p0.x>0.5 ? luma(paint.rgb) : paint.a;
        result = blendValue(mode,lo.rgb,hi.rgb,amount*mask*strokes*gate);
    } else if (kind==K_MASK) {
        vec3 source = hi.rgb;
        if (p0.x>0.5) {
            float value = clamp((luma(lo.rgb)-p1.x)/(p1.y-p1.x),0.0,1.0);
            source = vec3(mix(p1.z,p1.w,pow(value,1.0/p0.w)));
        }
        if (p0.y>0.5) source = 1.0-source;
        if (p0.z>0.5) amount *= hi.a;
        result = clamp(blendValue(mode,lo.rgb,source,amount),0.0,1.0);
    } else if (kind==K_ADJUST) {
        vec3 hsv = toHSV(lo.rgb);
        result = max(vec3(0.0),toRGB(vec3(hsv.x+p0.x,clamp(hsv.y*p0.y,0.0,1.0),hsv.z*p0.z)));
    } else if (kind==K_LIGHT) {
        vec3 n = unitVector(2.0*hi.xyz-1.0);
        vec3 value = lo.rgb*(0.74+0.31*dot(n,p0.xyz))+p0.w;
        value *= mix(vec3(1.0),texture(layerMask,coord(4)).rgb,p1.y);
        result = mix(lo.rgb,value*p1.x,amount);
    } else if (kind==K_PRINT) {
        float t = clamp(3.0*lo.b,0.0,3.0);
        vec3 dye = t<1.0 ? mix(p0.rgb,p1.rgb,t) : (t<2.0 ? mix(p1.rgb,p2.rgb,t-1.0) :
                                                        mix(p2.rgb,p3.rgb,t-2.0));
        result = mix(p0.rgb,dye,p0.a)*(1.0+p3.w*(2.0*lo.r-1.0));
    } else if (kind==K_TILE) {
        result = tiledValue();
    } else if (kind==K_CORRECT) {
        vec3 reference = texture(layerMask,coord(4)).rgb;
        if (p0.y>0.5) amount *= 1.0-smoothstep(p0.z,p0.w,distance(lo.rgb,reference));
        result = lo.rgb+amount*(hi.rgb-reference);
        if (p0.x>0.5) result = clamp(result,0.0,1.0);
    } else if (kind==K_INVERT) {
        result = 1.0-lo.rgb;
    } else if (kind==K_ALPHA) {
        result = vec3(lo.a);
    }
    pixelColor = vec4(result,1.0);
}
"""
