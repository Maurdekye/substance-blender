"""Experimental path-based project fills for simple, unchanged vector inputs.

Never place an arbitrary input file in an exported resource. Serialize only the
visible parsed paths and their paints, without links, metadata or hidden art.
"""
import json

import numpy as np

from . import vector_assets as art
from . import vector_shapes as draw


def _num(x):
    if not np.isfinite(x) or abs(x)>1e8:
        raise ValueError("Invalid artwork coordinate")
    return format(float(x),".8f").rstrip("0").rstrip(".") or "0"


def _list(values):
    return " ".join(_num(x) for x in values)


def _path(paths, budget):
    data = []
    for line in paths:
        if len(line)<2:
            continue
        budget.add(len(line))
        close = line[0]==line[-1]
        data.append("M"+" ".join(_list(xy) for xy in (line[:-1] if close else line))+("Z" if close else ""))
    return " ".join(data)


def _color(value):
    return "#"+"".join("%02x"%round(255*min(1.,max(0.,ch))) for ch in value[:3])


def _paint(value,key,definitions):
    if value is None:
        return f'{key}="none"'
    if not isinstance(value,draw.Gradient):
        return f'{key}="{_color(value)}" {key}-opacity="{_num(value[3])}"'
    from .vector_svg import _inverse
    if value.radial:
        tag = "radialGradient"
        params = 'cx="0" cy="0" r="1"'
    else:
        tag = "linearGradient"
        params = 'x1="0" y1="0" x2="1" y2="0"'
    matrix = _list(_inverse(value.inverse))
    spread = value.spread if value.spread in ("reflect","repeat") else "pad"
    gid = "g"+str(len(definitions))
    stops = "".join(f'<stop offset="{_num(pos)}" stop-color="{_color(c)}" stop-opacity="{_num(c[3])}"/>'
                    for pos,c in value.stops)
    definitions.append(f'<{tag} id="{gid}" {params} gradientUnits="userSpaceOnUse" '
                       f'gradientTransform="matrix({matrix})" spreadMethod="{spread}">{stops}</{tag}>')
    return f'{key}="url(#{gid})"'


def svg(artwork,values):
    board = art.board_for(artwork,values)
    left,top,right,bottom = draw.bounds(board,values["square"],values["crop"])
    width,height = right-left,bottom-top
    excluded = set(values["exclude"])
    definitions = []
    nodes = []
    clips = {}
    budget = draw.Budget()
    size = 0
    for i,s in enumerate(board.shapes):
        if i in excluded or s.hidden and not values["show_hidden"]:
            continue
        if s.fill is None and s.stroke is None:
            continue
        before = len(definitions)
        paths = _path(s.paths,budget)
        fill = _paint(s.fill,"fill",definitions)
        stroke = _paint(s.stroke,"stroke",definitions)
        rule = "evenodd" if s.even else "nonzero"
        cap = s.cap if s.cap in ("square","round") else "butt"
        join = s.join if s.join in ("bevel","round") else "miter"
        element = (f'<path id="Path-{i+1}" d="{paths}" {fill} {stroke} fill-rule="{rule}" '
                   f'stroke-linecap="{cap}" stroke-linejoin="{join}" stroke-width="{_num(s.width)}" '
                   f'stroke-miterlimit="{_num(s.miter)}"/>')
        for lines,even in s.clips:
            key = (id(lines),even)
            if key not in clips:
                cid = clips[key] = "c"+str(len(clips))
                rule = "evenodd" if even else "nonzero"
                definitions.append(f'<clipPath id="{cid}" clip-rule="{rule}">'
                                   f'<path d="{_path(lines,budget)}" clip-rule="{rule}"/></clipPath>')
            element = f'<g clip-path="url(#{clips[key]})">{element}</g>'
        size += len(element)+sum(len(x) for x in definitions[before:])
        if size>draw.MAX_BYTES-512:
            raise ValueError("Vector exceeds embedded path budget")
        nodes.append(element)
    if not nodes:
        raise ValueError("No visible vector art")
    # The source rectangle already includes the selected crop and any padding.
    # Retain a non-square viewBox if the user intentionally stretched the page.
    doc = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{_num(width)}" height="{_num(height)}" '
           f'viewBox="{_list((left,top,width,height))}" preserveAspectRatio="none">'
           f'<defs>{"".join(definitions)}</defs>{"".join(nodes)}</svg>')
    return doc.encode("ascii")


def _matches(image, pixels, tolerance):
    if pixels.shape!=image.shape:
        return False
    for y in range(0,len(image),64):
        a,b = image[y:y+64],pixels[y:y+64]
        alpha = a[:,:,3:]
        if (not np.isfinite(a).all() or not np.isfinite(b).all() or
                np.max(np.abs(alpha-b[:,:,3:]))>tolerance or
                np.max(np.abs(a[:,:,:3]*alpha-b[:,:,:3]*b[:,:,3:]))>tolerance):
            return False
    return True


def _eligible(layer):
    if not (layer.paint and layer.fill_image and layer.fill_settings and art.vector(layer.fill_image)):
        return False
    cfg = json.loads(layer.fill_settings)
    return (cfg["channel"]=="color" and cfg["mapping"]=="UV" and cfg["gain"]==1 and
            cfg["scale_u"]==cfg["scale_v"]==1 and cfg["rotation"]==cfg["u"]==cfg["v"]==0 and
            not layer.adjust and not layer.finish_tile and not layer.coverage)


def _urls(data):
    if isinstance(data,dict):
        if art.vector_key(data):
            yield data["urlToVectorialRes"]
        for item in data.values():
            yield from _urls(item)
    elif isinstance(data,list):
        for item in data:
            yield from _urls(item)


def _original(copy,artwork,options):
    from .archive_write import Source
    from .vector_assets import KEY
    names = artwork[3]
    if (not names or artwork[1]!="ai" or options["crop"] or options["exclude"] or
            options["show_hidden"] or options["board"]>len(names)):
        return None
    resources = copy.tree.get("resources",{})
    if not hasattr(copy,"vector_urls"):
        copy.vector_urls = tuple(dict.fromkeys(_urls(copy.doc)))
    for url in copy.vector_urls:
        key = KEY.search(url)[1]
        if key not in resources or not key.endswith(".ai"):
            continue
        prior = resources[key]
        if isinstance(prior,Source) and copy.archive.dataset(prior.addr,draw.MAX_BYTES)==artwork[0]:
            index = options["board"]-1
            if not index:
                return url,options["square"],""
            if names[index] and names.count(names[index])==1:
                return url,options["square"],names[index]
    return None


def candidate(copy,layer,paint):
    if paint is None or not getattr(copy,"keep_vectors",False):
        return None
    if copy.layers.version not in (82,91) or not copy.layers.vector_available():
        return None
    try:
        if not _eligible(layer):
            return None
        artwork,values = art.packed(layer.fill_image)
        if values["resolution"]!="AUTO" or paint.shape[0]!=paint.shape[1]:
            return None
        size = len(paint)
        # Compare the quantized source, including its coverage. Do not replace
        # hand-painted pixels simply because the artwork link still exists.
        source = art.render(artwork,values,size)
        np.multiply(source,255.,out=source)
        # Blender rounds byte channels halfway up, including gradient stops.
        source += .5
        np.floor(source,out=source)
        source /= 255.
        if not _matches(source,paint,.00001):
            return None
        del source
        old = _original(copy,artwork,values)
        if old is None:
            data = svg(artwork,values)
            clean = (data,"svg","",())
            check = art.render(clean,dict(art.DEFAULTS,square=False),size)
            if not _matches(check,paint,1.01/255):
                return None
    except (TypeError,ValueError,KeyError,IndexError,ArithmeticError,RecursionError):
        return None
    if old:
        url,square,name = old
    else:
        url,square,name = copy.assets.add_vector(data),False,""
    return copy.layers.vector(url,square,name)



def report(counts):
    if not counts or not sum(counts):
        return ""
    kept,baked = counts
    return f" • vector fills {kept} as paths, {baked} as pixels"
