"""Tangent-space normal composition using editable Blender shader nodes."""

NORMAL_MODES=[
    ("MIX","Normal","Replace or interpolate the RGB values"),
    ("WHITEOUT","Whiteout","Combine the slopes of two tangent-space maps"),
    ("RNM","Reoriented detail","Orient the upper detail in the lower normal's frame"),
    ("INVERSE","Reverse detail","Orient the lower detail in the upper normal's frame"),
]


def combine(add,link,p,x,mode,lower,upper):
    """Compose two maps encoded in [0, 1]. The caller blends by opacity."""
    def vec(label,operation,a,b=None,c=None):
        nonlocal y
        n=add("VectorMath",p+"normal "+label,x,y)
        n.operation=operation
        y-=255
        for key,value in enumerate((a,b,c)):
            if isinstance(value,tuple):
                n.inputs[key].default_value=value
            elif value is not None:
                socket=n.inputs["Scale"] if operation=="SCALE" and key==1 else n.inputs[key]
                link(value,socket)
        return n.outputs["Value" if operation=="DOT_PRODUCT" else "Vector"]

    y=-3000
    if mode=="WHITEOUT":
        # (base.x + detail.x, base.y + detail.y, base.z * detail.z)
        base=vec("base","MULTIPLY_ADD",lower,(2,2,2),(-1,-1,-1))
        detail=vec("detail","MULTIPLY_ADD",upper,(2,2,2),(-1,-1,-1))
        slopes=vec("slopes","ADD",base,detail)
        height=vec("product","MULTIPLY",base,detail)
        vertical=vec("z","MULTIPLY",height,(0,0,1))
        result=vec("combined","MULTIPLY_ADD",slopes,(1,1,0),vertical)
    else:
        if mode=="INVERSE":
            lower,upper=upper,lower
        # Reorient detail. Avoid division by t.z because the result is normalized.
        t=vec("tilt","MULTIPLY_ADD",lower,(2,2,2),(-1,-1,0))
        u=vec("detail","MULTIPLY_ADD",upper,(-2,-2,2),(1,1,-1))
        dot=vec("dot","DOT_PRODUCT",t,u)
        z=vec("z","DOT_PRODUCT",t,(0,0,1))
        a=vec("scale base","SCALE",t,dot)
        b=vec("scale detail","SCALE",u,z)
        result=vec("oriented","SUBTRACT",a,b)
    normal=vec("unit","NORMALIZE",result)
    return vec("encoded","MULTIPLY_ADD",normal,(.5,.5,.5),(.5,.5,.5))
