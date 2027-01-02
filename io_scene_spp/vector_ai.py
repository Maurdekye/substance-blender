"""Read path operations from ordinary PDF-compatible Illustrator artboards.

Only page dictionaries and the associated path streams are consulted. Private
Illustrator data, actions, files, links, fonts and scripts are never loaded.
"""
import re
import zlib

from .vector_shapes import (BLACK, IDENTITY, Board, Budget, Document, Path, Shape,
                            checked, multiply, scale, transform)

NUMBER = rb"[-+]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)"
REF = rb"([0-9]{1,9})\s+[0-9]{1,6}\s+R\b"
OBJECT = re.compile(rb"(?:\A|[\n\r])([0-9]{1,9})\s+[0-9]{1,6}\s+obj\b")
TOKEN = re.compile(rb"%[^\r\n]*|/[A-Za-z0-9._+#-]+|"+NUMBER+rb"|[a-zA-Z]+\*?|\S")
MAX_CONTENT = 16*1024*1024


def _objects(data):
    starts = {}
    for match in OBJECT.finditer(data):
        if len(starts)>=32768:
            raise ValueError("Too many AI objects")
        number = int(match[1])
        if number in starts:
            raise ValueError("Save the AI file as a new PDF-compatible copy")
        starts[number] = match.end()
    objects = {}
    end = len(data)
    for key,start in reversed(list(starts.items())):
        body = data[start:end]
        end = start
        stop = body.rfind(b"endobj")
        if stop>=0:
            objects[key] = body[:stop].strip()
    return objects


def _dictionary(body):
    return body.partition(b"stream")[0][:65536]


def _reference(body, name):
    match = re.search(rb"/"+name+rb"\s*"+REF,body)
    return int(match[1]) if match else None


def _refs(body, name):
    match = re.search(rb"/"+name+rb"\s*\[([^\]]*)\]",body)
    if match:
        return [int(n) for n in re.findall(REF,match[1])]
    key = _reference(body,name)
    return [] if key is None else [key]


def _body(objects,key):
    try:
        return objects[key]
    except KeyError:
        raise ValueError("Incomplete or compressed AI object table") from None


def _pages(objects):
    root = next((_reference(_dictionary(v),b"Pages") for v in objects.values()
                 if re.search(rb"/Type\s*/Catalog\b",_dictionary(v))),None)
    if root is None:
        raise ValueError("No regular PDF page tree. Save a PDF-compatible AI copy")
    seen = set()
    todo = [(root,None,b"")]
    while todo:
        key,box,resources = todo.pop()
        if key in seen or len(seen)>=1024:
            raise ValueError("Invalid AI page tree")
        seen.add(key)
        body = _dictionary(_body(objects,key))
        for name in (b"CropBox",b"MediaBox",b"ArtBox"):
            found = re.search(rb"/"+name+rb"\s*\[([^\]]{1,170})\]",body)
            if found:
                box = checked(tuple(float(x) for x in re.findall(NUMBER,found[1])))
                break
        if b"/Resources" in body:
            ref = _reference(body,b"Resources")
            resources = _dictionary(_body(objects,ref)) if ref is not None else body
        if re.search(rb"/Type\s*/Pages\b",body):
            kids = _refs(body,b"Kids")
            if len(kids)+len(todo)>1024:
                raise ValueError("Too many AI pages")
            todo.extend((child,box,resources) for child in reversed(kids))
        elif re.search(rb"/Type\s*/Page\b",body):
            if not box or len(box)!=4:
                raise ValueError("Missing artboard bounds")
            yield box,resources,_refs(body,b"Contents"),body


def _content(objects, key, limit):
    body = _body(objects,key)
    marker = re.search(rb"stream(?:\r\n|\r|\n)",body)
    if not marker:
        raise ValueError("Missing artboard stream")
    header = body[:marker.start()]
    raw = body[marker.end():]
    length = re.search(rb"/Length\s*(\d{1,9})\b",header)
    ref = _reference(header,b"Length")
    if ref is not None:
        val = _body(objects,ref)
        if not re.fullmatch(rb"\d{1,9}",val):
            raise ValueError("Invalid stream length")
        count = int(val)
    elif length:
        count = int(length[1])
    else:
        raise ValueError("Unknown artboard stream length")
    if count>len(raw) or raw[count:].strip()!=b"endstream":
        raise ValueError("Truncated artboard stream")
    raw = raw[:count]
    if b"/Filter" in header:
        if not re.search(rb"/Filter\s*(?:/FlateDecode\b|\[\s*/FlateDecode\s*\])",header):
            raise ValueError("Unsupported AI stream filter")
        decoder = zlib.decompressobj()
        try:
            raw = decoder.decompress(raw,limit+1)
        except zlib.error:
            raise ValueError("Invalid AI drawing stream") from None
        if not decoder.eof:
            raise ValueError("Incomplete or oversized AI stream")
    if len(raw)>limit:
        raise ValueError("AI path data exceeds 16 MiB")
    return raw


def _state(objects, resources, name, doc):
    ref = _reference(resources,re.escape(name[1:])+rb"\b")
    if ref is None:
        doc.warn("Missing drawing transparency")
        return {}
    body = _dictionary(_body(objects,ref))
    if re.search(rb"/BM\s*/(?!Normal\b)|/SMask\s*(?!\s*/None\b)\S",body):
        doc.warn("Complex blending and soft masks simplified")
    result = {}
    for token,field in ((b"CA","stroke_alpha"),(b"ca","fill_alpha")):
        match = re.search(rb"/"+token+rb"\s*("+NUMBER+rb")",body)
        if match:
            result[field] = max(0.,min(1.,float(match[1])))
    return result


def _draw(board, stream, resources, objects, budget, doc):
    flip = (1.,0.,0.,-1.,-board[1][0],board[1][3])
    board = board[0]
    path = Path(budget,board.tolerance)
    state = dict(matrix=flip,fill=BLACK[:3],stroke=BLACK[:3],fill_alpha=1.,stroke_alpha=1.,
                 width=1.,miter=10.,join="miter",cap="butt",clips=())
    stack = []
    operands = []
    pending = None
    names = []
    cache = {}
    page_clip = True

    def numbers(n):
        if len(operands)!=n or not all(isinstance(v,float) for v in operands):
            raise ValueError("Invalid operands in AI drawing")
        return checked(operands)

    def point(i=0):
        return transform(state["matrix"],*operands[i:i+2])

    def paint(key):
        return (*state[key],state[key+"_alpha"])

    for match in TOKEN.finditer(stream):
        budget.spend()
        word = match[0]
        if word.startswith(b"%"):
            continue
        if word[:1] in b"+-.0123456789/":
            if len(operands)>=64 or len(word)>256:
                raise ValueError("Oversized AI command")
            operands.append(word if word.startswith(b"/") else float(word))
            continue
        if word==b"q":
            if len(stack)>=96:
                raise ValueError("AI group nesting is too deep")
            stack.append(state.copy())
        elif word==b"Q":
            if not stack:
                raise ValueError("Unbalanced AI drawing groups")
            state = stack.pop()
        elif word==b"cm":
            state["matrix"] = multiply(state["matrix"],numbers(6))
        elif word in (b"rg",b"RG",b"k",b"K",b"g",b"G"):
            if word.lower()==b"k":
                c,m,y,k = numbers(4)
                color = [1-min(1,x+k) for x in (c,m,y)]
                doc.warn("CMYK colors converted without a profile")
            elif word.lower()==b"g":
                color = numbers(1)*3
            else:
                color = numbers(3)
            state["stroke" if word.isupper() else "fill"] = tuple(max(0.,min(1.,x)) for x in color)
        elif word==b"gs":
            if len(operands)!=1 or not isinstance(operands[0],bytes):
                raise ValueError("Invalid AI graphics state")
            name = operands[0]
            if name not in cache:
                budget.spend(len(resources)//32)
                cache[name] = _state(objects,resources,name,doc)
            state.update(cache[name])
        elif word in (b"w",b"M"):
            state["width" if word==b"w" else "miter"] = max(0.,numbers(1)[0])
        elif word in (b"J",b"j"):
            style = int(numbers(1)[0])
            if style in range(3):
                if word==b"J":
                    state["cap"] = ("butt","round","square")[style]
                else:
                    state["join"] = ("miter","round","bevel")[style]
        elif word in (b"m",b"l"):
            numbers(2)
            (path.move if word==b"m" else path.line)(point())
        elif word==b"c":
            numbers(6)
            path.cubic(point(),point(2),point(4))
        elif word in (b"v",b"y"):
            numbers(4)
            if word==b"v":
                path.cubic(path.current(),point(),point(2))
            else:
                path.cubic(point(),point(2),point(2))
        elif word==b"re":
            x,y,w,h = numbers(4)
            path.move(point())
            for p in ((x+w,y),(x+w,y+h),(x,y+h)):
                path.line(transform(state["matrix"],*p))
            path.close()
        elif word==b"h":
            path.close()
        elif word in (b"W",b"W*"):
            pending = word==b"W*"
        elif word in (b"n",b"S",b"s",b"f",b"F",b"f*",b"B",b"B*",b"b",b"b*"):
            if word[:1] in (b"s",b"b") and path.paths:
                path.close()
            if word!=b"n":
                fill = paint("fill") if word not in (b"S",b"s") else None
                stroke = paint("stroke") if word[:1] in (b"S",b"s",b"b",b"B") else None
                label = names[-1] if names else "Path"
                board.append(Shape(path.paths,fill,stroke,state["width"]*scale(state["matrix"]),
                                   word.endswith(b"*"),state["join"],state["cap"],state["miter"],
                                   state["clips"],label+" "+str(len(board.shapes)+1)))
            if pending is not None:
                if len(state["clips"])>=16:
                    raise ValueError("Too many nested AI clipping paths")
                # Illustrator writes the page boundary as the first clip. The
                # chosen artwork bounds replace it when users extend the crop.
                if not (page_clip and _page_border(board,path.paths)):
                    state["clips"] += ((path.paths,pending),)
                pending = None
            page_clip = False
            path = Path(budget,board.tolerance)
        elif word in (b"BDC",b"BMC"):
            if len(names)>=64:
                raise ValueError("Too many nested AI layers")
            label = "Path"
            if len(operands)==2 and isinstance(operands[1],bytes):
                budget.spend(len(resources)//32)
                key = _reference(resources,re.escape(operands[1][1:])+rb"\b")
                if key in objects:
                    found = re.search(rb"/Name\s*\(([^()]{1,90})\)",_dictionary(objects[key]))
                    if found:
                        label = found[1].decode("utf8","replace")
            names.append(label)
        elif word==b"EMC":
            if names:
                names.pop()
        elif word in (b"BT",b"BI",b"Do",b"sh"):
            raise ValueError("AI contains non-path art. Expand text, images and effects to outlines")
        elif word not in (b"ri",b"i",b"BX",b"EX"):
            doc.warn("Some AI commands were skipped")
        operands.clear()
    if stack:
        raise ValueError("Unbalanced AI drawing groups")


def _page_border(board, paths):
    if len(paths)!=1 or len(paths[0])!=5:
        return False
    return all(any(abs(x-u)<.01 and abs(y-v)<.01 for x,y in paths[0][:4])
               for u in (0,board.width) for v in (0,board.height))


def parse(data):
    if not data.startswith(b"%PDF-"):
        raise ValueError("Save in Illustrator with Create PDF Compatible File enabled")
    objects = _objects(data)
    budget = Budget()
    doc = Document()
    remaining = MAX_CONTENT
    seen = {}
    for box,resources,keys,body in _pages(objects):
        if len(doc.boards)>=128 or len(keys)>1024:
            raise ValueError("Too many AI artboards or drawing streams")
        if re.search(rb"/Rotate\s*[-+]?[1-9]",body):
            raise ValueError("Rotated AI pages require a flattened page transform")
        board = Board(box[2]-box[0],box[3]-box[1],"Artboard "+str(len(doc.boards)+1))
        parts = []
        for key in keys:
            if key not in seen:
                seen[key] = _content(objects,key,remaining)
            remaining -= len(seen[key])
            if remaining<0:
                raise ValueError("Too much AI path data")
            parts.append(seen[key])
        _draw((board,box),b"\n".join(parts),resources,objects,budget,doc)
        doc.boards.append(board)
    return doc.check()
