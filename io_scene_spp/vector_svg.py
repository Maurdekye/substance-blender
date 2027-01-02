"""Static SVG artwork. No external files, scripts, fonts or network lookups."""
from math import acos, atan2, ceil, cos, hypot, pi, radians, sin, sqrt, tan
import re
from xml.etree import ElementTree as ET

from .vector_shapes import (IDENTITY, Board, Budget, Document, Gradient, Path, Shape,
                            checked, multiply, scale, transform)

NUMBER = r"[-+]?(?:(?:[0-9]+(?:\.[0-9]*)?)|(?:\.[0-9]+))(?:[eE][-+]?[0-9]+)?"
TOKEN = re.compile(NUMBER+r"|[A-Za-z]|[^\s,]")
FUNCTION = re.compile(r"([a-zA-Z]+)\s*\(([^()]*)\)")
COLOR = dict(black="000000", white="ffffff", gray="808080", grey="808080", silver="c0c0c0",
             red="ff0000", maroon="800000", orange="ffa500", yellow="ffff00", olive="808000",
             green="008000", lime="00ff00", aqua="00ffff", cyan="00ffff", teal="008080",
             blue="0000ff", navy="000080", purple="800080", fuchsia="ff00ff", magenta="ff00ff",
             pink="ffc0cb", brown="a52a2a", gold="ffd700", violet="ee82ee", indigo="4b0082",
             coral="ff7f50", salmon="fa8072", turquoise="40e0d0", tomato="ff6347",
             darkgray="a9a9a9", lightgray="d3d3d3", skyblue="87ceeb", crimson="dc143c",
             rebeccapurple="663399", transparent="00000000")
STYLE = {"fill","color","stroke","stroke-width","stroke-miterlimit","stroke-linecap",
         "stroke-linejoin","fill-rule","opacity","fill-opacity","stroke-opacity","display",
         "visibility","clip-path","clip-rule","stop-color","stop-opacity","stroke-dasharray",
         "mask","filter","mix-blend-mode","vector-effect"}
LEAVES = {"path","rect","circle","ellipse","polygon","polyline","line"}


def _numbers(text, limit=12):
    result = []
    for match in TOKEN.finditer(text):
        if len(result)>=limit or len(match[0])>80:
            raise ValueError("Too many vector parameters")
        result.append(float(match[0]))
    return checked(result)


def _length(value, extent=1.):
    if value is None:
        return 0.
    raw = value.strip()
    match = re.fullmatch("("+NUMBER+r")(px|in|pc|cm|mm|pt|q|%)?",raw)
    if not match or len(raw)>80:
        raise ValueError("Unsupported SVG length")
    return checked((float(match[1])*{None:1.,"px":1.,"in":96.,"pc":16.,"cm":96/2.54,
                                     "mm":96/25.4,"pt":96/72,"q":96/101.6,"%":extent/100}[match[2]],))[0]


def _fraction(value):
    return min(1.,max(0.,_length(value)))


def _matrix(string):
    if len(string)>2048:
        raise ValueError("Oversized SVG matrix")
    t = IDENTITY
    end = 0
    for count,match in enumerate(FUNCTION.finditer(string)):
        if count>80 or string[end:match.start()].strip(" \n\r\t,"):
            raise ValueError("Invalid SVG transform")
        end = match.end()
        name = match[1]
        v = _numbers(match[2],6)
        if name=="matrix" and len(v)==6:
            m = v
        elif name=="translate" and len(v) in (1,2):
            m = (1,0,0,1,v[0],v[1] if len(v)==2 else 0)
        elif name=="scale" and len(v) in (1,2):
            m = (v[0],0,0,v[-1],0,0)
        elif name=="rotate" and len(v) in (1,3):
            a = radians(v[0])
            x,y = v[1:] or (0,0)
            m = (cos(a),sin(a),-sin(a),cos(a),x-x*cos(a)+y*sin(a),y-x*sin(a)-y*cos(a))
        elif name in ("skewX","skewY") and len(v)==1:
            tangent = tan(radians(v[0]))
            m = (1,0,tangent,1,0,0) if name=="skewX" else (1,tangent,0,1,0,0)
        else:
            raise ValueError("Unsupported SVG transform")
        t = multiply(t,m)
    if string[end:].strip():
        raise ValueError("Invalid SVG transform")
    return t


def _arc(path, matrix, start, end, rx, ry, angle, large, sweep):
    """Endpoint parameterization to a center and a directed elliptical arc."""
    x0,y0 = start
    x1,y1 = end
    rx,ry = abs(rx),abs(ry)
    if min(rx,ry)<1e-6 or start==end:
        path.line(transform(matrix,*end))
        return
    c,s = cos(radians(angle)),sin(radians(angle))
    x = ((x0-x1)*c+(y0-y1)*s)/2
    y = ((y0-y1)*c-(x0-x1)*s)/2
    k = max(1.,hypot(x/rx,y/ry))
    rx *= k
    ry *= k
    d = (x/rx)**2+(y/ry)**2
    if d<1e-30:
        path.line(transform(matrix,*end))
        return
    f = (-1 if large==sweep else 1)*sqrt(max(0.,1/d-1))
    u,v = f*rx*y/ry,-f*ry*x/rx
    cx,cy = (x0+x1)/2+c*u-s*v,(y0+y1)/2+s*u+c*v
    a = atan2((y-v)/ry,(x-u)/rx)
    b = atan2((-y-v)/ry,(-x-u)/rx)
    span = (b-a)%(2*pi)
    if not sweep:
        span -= 2*pi
    r = max(rx,ry)*max(hypot(*matrix[:2]),hypot(*matrix[2:4]))
    step = max(.005,2*acos(1-min(1.,path.tolerance/max(1e-8,r))))
    count = min(1024,max(2,ceil(abs(span)/step)))
    path.budget.spend(count)
    for i in range(1,count):
        t = a+span*i/count
        x,y = rx*cos(t),ry*sin(t)
        path.line(transform(matrix,cx+c*x-s*y,cy+s*x+c*y))
    path.line(transform(matrix,*end))


def _commands(path, matrix, text):
    tokens = iter(TOKEN.finditer(text))
    cmd = ""
    x,y = 0.,0.
    origin = None
    previous = ""
    control = None
    arity = dict(M=2,L=2,H=1,V=1,C=6,S=4,Q=4,T=2,A=7)
    first = next(tokens,None)
    while first is not None:
        path.budget.spend()
        if first[0].isalpha():
            cmd = first[0]
            first = next(tokens,None)
            if cmd in ("z","Z"):
                path.close()
                x,y = origin
                previous = cmd = ""
                continue
        op = cmd.upper()
        if op not in arity:
            raise ValueError("Unknown SVG path command")
        args = []
        for j in range(arity[op]):
            if first is None or len(first[0])>80:
                raise ValueError("Missing SVG path coordinates")
            raw = first[0]
            if op=="A" and j in (3,4):
                if raw[0] not in ("0","1"):
                    raise ValueError("Invalid SVG arc flag")
                args.append(int(raw[0]))
                if len(raw)>1:
                    first = (raw[1:],)
                    continue
            else:
                args.append(float(raw))
            first = next(tokens,None)
        checked(args)
        tx,ty = (x,y) if cmd.islower() else (0,0)
        if op=="H":
            target = (args[0]+tx,y)
        elif op=="V":
            target = (x,args[0]+ty)
        else:
            target = (args[-2]+tx,args[-1]+ty)
        p = transform(matrix,*target)
        if op=="M":
            path.move(p)
            origin = target
            cmd = "l" if cmd=="m" else "L"
        elif op in ("L","H","V"):
            path.line(p)
        elif op in ("C","S"):
            start = (transform(matrix,args[0]+tx,args[1]+ty) if op=="C"
                     else transform(matrix,2*x-control[0],2*y-control[1]) if previous in ("C","S")
                     else transform(matrix,x,y))
            control = (args[-4]+tx,args[-3]+ty)
            path.cubic(start,transform(matrix,*control),p)
        elif op in ("Q","T"):
            control = ((args[0]+tx,args[1]+ty) if op=="Q" else
                       (2*x-control[0],2*y-control[1]) if previous in ("Q","T") else (x,y))
            path.quadratic(transform(matrix,*control),p)
        else:
            _arc(path,matrix,(x,y),target,*args[:5])
        x,y = target
        previous = op


def _geometry(node, tag, matrix, size, budget, tolerance):
    path = Path(budget,tolerance)
    get = node.get
    w,h = size

    def point(x,y):
        return transform(matrix,x,y)

    x,y = _length(get("x"),w),_length(get("y"),h)
    if tag=="path":
        _commands(path,matrix,get("d",""))
    elif tag in ("polygon","polyline"):
        values = _numbers(get("points",""),min(600000,budget.points*2))
        if len(values)%2:
            raise ValueError("Incomplete SVG polygon")
        for i in range(0,len(values),2):
            (path.line if i else path.move)(point(*values[i:i+2]))
        if tag=="polygon" and values:
            path.close()
    elif tag=="line":
        path.move(point(_length(get("x1"),w),_length(get("y1"),h)))
        path.line(point(_length(get("x2"),w),_length(get("y2"),h)))
    elif tag=="rect":
        width,height = _length(get("width"),w),_length(get("height"),h)
        if width>0 and height>0:
            rx = max(0,min(_length(get("rx",get("ry")),w),width/2))
            ry = max(0,min(_length(get("ry",get("rx")),h),height/2))
            right,bot = x+width,y+height
            path.move(point(x+rx,y))
            for start,end in [((right-rx,y),(right,y+ry)),((right,bot-ry),(right-rx,bot)),
                              ((x+rx,bot),(x,bot-ry)),((x,y+ry),(x+rx,y))]:
                path.line(point(*start))
                _arc(path,matrix,start,end,rx,ry,0,0,1)
            path.close()
    elif tag in ("circle","ellipse"):
        x,y = _length(get("cx"),w),_length(get("cy"),h)
        if tag=="circle":
            rx = ry = _length(get("r"),hypot(w,h)/sqrt(2))
        else:
            rx,ry = _length(get("rx"),w),_length(get("ry"),h)
        if min(rx,ry)>0:
            path.move(point(x+rx,y))
            _arc(path,matrix,(x+rx,y),(x-rx,y),rx,ry,0,0,1)
            _arc(path,matrix,(x-rx,y),(x+rx,y),rx,ry,0,0,1)
            path.close()
    return path.paths


def _tag(node):
    return node.tag.rsplit("}",1)[-1]


def _href(node):
    return node.get("href",node.get("{http://www.w3.org/1999/xlink}href",""))


def _style(text):
    if len(text)>16384:
        raise ValueError("Oversized SVG style")
    result = {}
    for pair in text.split(";"):
        key,sep,value = pair.partition(":")
        if sep and key.strip() in STYLE:
            result[key.strip()] = value.strip()
    return result


def _rules(root,doc):
    rules = {}
    for node in root.iter():
        if _tag(node)!="style" or not node.text:
            continue
        if len(node.text)>131072:
            raise ValueError("Oversized SVG style sheet")
        for rule in node.text.split("}"):
            names,sep,body = rule.partition("{")
            if sep:
                style = _style(body)
                for selector in names.split(","):
                    key = selector.strip()
                    if re.fullmatch(r"[.#]?[A-Za-z_][-A-Za-z_0-9]{0,120}",key):
                        rules.setdefault(key,{}).update(style)
                    else:
                        doc.warn("Complex CSS selectors skipped")
    return rules


def _properties(node, rules):
    props = {k:v for k,v in node.items() if k in STYLE}
    props.update(rules.get(_tag(node),{}))
    for key in node.get("class","").split():
        props.update(rules.get("."+key,{}))
    props.update(rules.get("#"+node.get("id",""),{}))
    props.update(_style(node.get("style","")))
    return {k:v for k,v in props.items() if v!="inherit"}


def _solid(text, opacity):
    text = text.strip().lower()
    if text.startswith("#") or text in COLOR:
        code = COLOR.get(text,text[1:])
        if len(code) in (3,4):
            code = "".join(d*2 for d in code)
        if len(code) not in (6,8) or not re.fullmatch("[a-f0-9]+",code):
            raise ValueError("Invalid vector color")
        rgb = tuple(int(code[i:i+2],16)/255 for i in (0,2,4))
        return (*rgb,opacity*(int(code[6:],16)/255 if len(code)==8 else 1))
    match = FUNCTION.fullmatch(text)
    if match:
        values = match[2].replace(","," ").replace("/"," ").split()
        if len(values) in (3,4):
            if len(values)==4:
                opacity *= _fraction(values[-1])
            if match[1] in ("rgb","rgba"):
                return (*(max(0.,min(1.,_length(x,255)/255)) for x in values[:3]),opacity)
            if match[1] in ("hsl","hsla"):
                import colorsys
                hue = _length(values[0].removesuffix("deg"))%360/360
                return (*colorsys.hls_to_rgb(hue,_fraction(values[2]),_fraction(values[1])),opacity)
    raise ValueError("Unknown SVG color. Use a hex color or RGB")


def _inverse(t):
    a,b,c,d,e,f = t
    det = a*d-b*c
    if abs(det)<1e-12:
        raise ValueError("Degenerate gradient")
    return checked((d/det,-b/det,-c/det,a/det,(c*f-d*e)/det,(b*e-a*f)/det))


def _bbox(paths):
    xs,ys = zip(*(p for sub in paths for p in sub))
    return min(xs),min(ys),max(xs)-min(xs),max(ys)-min(ys)


def _gradient(node, refs, rules, matrix, size, paths, opacity, budget, doc):
    stops = []
    attrs = {}
    chain = []
    while node is not None:
        if len(chain)>=12 or node in chain:
            raise ValueError("Invalid SVG gradient reference")
        chain.append(node)
        ref = _href(node)
        node = refs.get(ref[1:]) if ref.startswith("#") else None
    for node in reversed(chain):
        attrs.update(node.attrib)
        local = []
        for stop in node:
            budget.spend()
            if _tag(stop)!="stop":
                continue
            style = _properties(stop,rules)
            color = _solid(style.get("stop-color","black"),
                           opacity*_fraction(style.get("stop-opacity","1")))
            local.append((max(_fraction(stop.get("offset","0")),local[-1][0] if local else 0.),color))
            if len(local)>128:
                raise ValueError("Too many SVG gradient stops")
        if local:
            stops = local
    if not stops:
        raise ValueError("Empty SVG gradient")
    if attrs.get("gradientUnits")!="userSpaceOnUse":
        x,y,w,h = _bbox(paths)
        if min(w,h)<1e-7:
            return stops[0][1]
        matrix = (w,0.,0.,h,x,y)
        size = (1.,1.)
    matrix = multiply(matrix,_matrix(attrs.get("gradientTransform","")))
    w,h = size
    radial = _tag(chain[0])=="radialGradient"
    if radial:
        x,y = _length(attrs.get("cx","50%"),w),_length(attrs.get("cy","50%"),h)
        r = _length(attrs.get("r","50%"),hypot(w,h)/sqrt(2))
        if r<=0:
            return stops[-1][1]
        gradient = r,0.,0.,r,x,y
        if "fx" in attrs or "fy" in attrs:
            doc.warn("Off-center radial gradient simplified")
    else:
        x,y = _length(attrs.get("x1"),w),_length(attrs.get("y1"),h)
        dx,dy = _length(attrs.get("x2","100%"),w)-x,_length(attrs.get("y2"),h)-y
        if hypot(dx,dy)<1e-6:
            return stops[-1][1]
        gradient = dx,dy,-dy,dx,x,y
    return Gradient(_inverse(multiply(matrix,gradient)),stops,radial,attrs.get("spreadMethod","pad"))


def _viewport(root):
    view = _numbers(root.get("viewBox",""),4)
    if view and len(view)!=4:
        raise ValueError("Invalid SVG viewBox")
    w = _length(root.get("width","100%"),view[2] if view else 300)
    h = _length(root.get("height","100%"),view[3] if view else 150)
    board = Board(w,h,"Document")
    if not view:
        return board,IDENTITY,(w,h)
    x,y,a,b = view
    if min(a,b)<1e-7:
        raise ValueError("Empty SVG viewBox")
    sx,sy = w/a,h/b
    aspect = root.get("preserveAspectRatio","xMidYMid meet")
    if "none" in aspect:
        return board,(sx,0.,0.,sy,-x*sx,-y*sy),(a,b)
    s = max(sx,sy) if "slice" in aspect else min(sx,sy)
    u = 0 if "xMin" in aspect else 1 if "xMax" in aspect else .5
    v = 0 if "YMin" in aspect else 1 if "YMax" in aspect else .5
    return board,(s,0.,0.,s,(w-s*a)*u-x*s,(h-s*b)*v-y*s),(a,b)


def parse(data):
    # Decode before checking markup so a UTF-16 entity declaration cannot be
    # missed. A common external SVG doctype is inert, but declarations and
    # internal subsets are refused. ElementTree never follows style or href URLs.
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ValueError("Save SVG artwork as UTF-8") from None
    if "\x00" in text or "<!ENTITY" in text.upper():
        raise ValueError("SVG entities are unsupported")
    if "<!DOCTYPE" in text.upper():
        text = re.sub(r"<!DOCTYPE\s+svg[^\[>]{0,1024}>","",text,count=1)
        if "<!DOCTYPE" in text.upper():
            raise ValueError("SVG with an internal subset is unsupported")
    if text.count("<")>100000:
        raise ValueError("Too many SVG nodes")
    try:
        root = ET.fromstring(text)
    except (ValueError,ET.ParseError):
        raise ValueError("Invalid SVG contents") from None
    if _tag(root)!="svg":
        raise ValueError("Expected an SVG document")
    budget = Budget()
    doc = Document()
    board,matrix,size = _viewport(root)
    doc.boards.append(board)
    refs = {node.get("id"):node for node in root.iter() if node.get("id")}
    rules = _rules(root,doc)
    costs = {}
    for node in root.iter():
        if len(node.attrib)>256:
            raise ValueError("Too many SVG attributes")
        costs[node] = 1+sum(len(v) for v in node.attrib.values())//16
        for key,value in node.items():
            if len(value)>16384 and key not in ("points","d"):
                raise ValueError("Oversized SVG style or metadata")

    def local(url):
        ref = re.fullmatch(r"""url\(\s*['"]?#([^\s'")]+)['"]?\s*\)""",url)
        return refs.get(ref[1]) if ref else None

    def visit(node, matrix, inherited, alpha, clips, label, stack, collector=None):
        if len(stack)>64 or node in stack:
            raise ValueError("Recursive or deeply nested SVG")
        budget.spend(costs[node])
        tag = _tag(node)
        if tag in ("defs","style","title","desc","metadata","clipPath","linearGradient",
                   "radialGradient","namedview","script","mask","filter","pattern"):
            return
        stack = (*stack,node)
        props = _properties(node,rules)
        attrs = {**inherited,**props}
        alpha *= _fraction(props.get("opacity","1"))
        hidden = attrs.get("display")=="none" or attrs.get("visibility") in ("hidden","collapse")
        matrix = multiply(matrix,_matrix(node.get("transform","")))
        for name in ("{http://www.inkscape.org/namespaces/inkscape}label","aria-label","id"):
            if node.get(name):
                label = node.get(name).strip()[:80]
                break
        if any(props.get(key,"none") not in ("none","normal")
               for key in ("mask","filter","mix-blend-mode","stroke-dasharray")):
            doc.warn("Filters, masks, blend modes and stroke dashes simplified")
        if "clip-path" in props and props["clip-path"]!="none" and collector is None:
            if len(clips)>=12:
                raise ValueError("Too many nested SVG clips")
            clip = local(props["clip-path"])
            if clip is None or _tag(clip)!="clipPath" or clip.get("clipPathUnits")=="objectBoundingBox":
                raise ValueError("Use a local SVG clip in document units")
            paths = []
            ct = multiply(matrix,_matrix(clip.get("transform","")))
            for part in clip:
                visit(part,ct,{},1.,(),"",stack,paths)
            clips = (*clips,(paths,clip.get("clip-rule",attrs.get("clip-rule"))=="evenodd"))
        if tag=="use":
            ref = _href(node)
            if ref.startswith("#") and ref[1:] in refs:
                dx,dy = _length(node.get("x"),size[0]),_length(node.get("y"),size[1])
                visit(refs[ref[1:]],multiply(matrix,(1,0,0,1,dx,dy)),attrs,alpha,clips,label,stack,collector)
            else:
                doc.warn("External or missing symbols skipped")
            return
        if tag in ("svg","g","a","switch","symbol"):
            if tag=="symbol" and (len(stack)<2 or _tag(stack[-2])!="use"):
                return
            if tag=="svg" and node is not root:
                doc.warn("Nested SVG viewport simplified")
            if "opacity" in props and alpha<1 and len(node)>1:
                doc.warn("Group opacity approximated per shape")
            for child in node:
                visit(child,matrix,attrs,alpha,clips,label,stack,collector)
            return
        if tag not in LEAVES:
            doc.warn("Unsupported elements skipped. Expand text and images to outlines")
            return
        paths = _geometry(node,tag,matrix,size,budget,board.tolerance)
        if not paths:
            return
        if collector is not None:
            if not hidden:
                collector.extend(paths)
            return

        def paint(key, default):
            value = attrs.get(key,default).strip()
            if value.lower()=="none":
                return None
            if value.lower()=="currentcolor":
                value = attrs.get("color","black")
            opacity = alpha*_fraction(attrs.get(key+"-opacity","1"))
            if value.startswith("url("):
                gradient = local(value)
                if gradient is None or _tag(gradient) not in ("linearGradient","radialGradient"):
                    raise ValueError("Only document-local gradients are supported")
                return _gradient(gradient,refs,rules,matrix,size,paths,opacity,budget,doc)
            return _solid(value,opacity)

        width = _length(attrs.get("stroke-width","1"),hypot(*size)/sqrt(2))
        if attrs.get("vector-effect")!="non-scaling-stroke":
            width *= scale(matrix)
        name = (label or tag.title())+" · "+str(len(board.shapes)+1)
        board.append(Shape(paths,paint("fill","black"),paint("stroke","none"),width,
                           attrs.get("fill-rule")=="evenodd",attrs.get("stroke-linejoin","miter"),
                           attrs.get("stroke-linecap","butt"),_length(attrs.get("stroke-miterlimit","4")),
                           clips,name,hidden))

    visit(root,matrix,{},1.,(),"",())
    return doc.check()
