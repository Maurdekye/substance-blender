"""Serialize supported Painter document trees while preserving their own field schemas."""
from .document import Document, _FORMATS, _I64, _U16, _U32, _STROKE, _TIMELINE


class EditableDocument(Document):
    """Learn field types from this file. Reject ambiguous or lossy conversions."""

    def __init__(self,data):
        super().__init__(data)
        self.types = {}

    def fields(self,name,fields,depth):
        if self.version:
            return super().fields(name,fields,depth)
        # v0 tags appear directly before each value, interleaved with children.
        schema = []
        def field_list():
            for key,kind in fields:
                schema.append((key,kind))
                yield key,kind
        result = super().fields(name,field_list(),depth)
        self.declare(name,schema)
        return result

    def declare(self,name,fields):
        description = tuple(fields)
        if self.types.setdefault(name,description)!=description:
            raise ValueError("Ambiguous document schema for "+name)

    def read(self,expected="DataDocument"):
        doc = self.parse(expected)
        for name,fields in self.schemas:
            self.declare(name,fields)
        if self.write(doc,expected)!=self.data:
            raise ValueError("Document cannot be serialized losslessly")
        return doc

    def write(self,doc,expected="DataDocument"):
        return Writer(self).build(doc,expected)


class Writer:
    def __init__(self,reader):
        self.version = reader.version
        self.types = reader.types
        self.output = bytearray(reader.data[:20 if self.version else 13])
        self.seen = {}
        self.remaining = 2_000_000

    def build(self,doc,expected="DataDocument"):
        if doc.get("_class")!=expected:
            raise ValueError("Expected a Painter document")
        self.value(18,doc,0)
        if self.version:
            _U32.pack_into(self.output,16,len(self.seen))
        return self.output

    def string(self,value):
        encoded = value.encode("utf8")
        if len(encoded)>4_194_304:
            raise ValueError("Document text too long")
        self.output.extend(_U32.pack(len(encoded)))
        self.output.extend(encoded)

    def schema(self,name):
        if name in self.seen:
            self.output.extend(_U32.pack(self.seen[name]))
            return
        fields = self.types[name]
        if len(self.seen)>=4096 or len(fields)>2048:
            raise ValueError("Document has too many classes or fields")
        self.seen[name] = len(self.seen)
        self.output.extend(b"\xff"*4)
        self.string(name)
        self.output.extend(_U32.pack(len(fields)))
        for key,kind in fields:
            self.string(key)
            self.output.extend(_U32.pack(kind))

    def fields(self,name,obj,depth):
        self.remaining -= 1
        fields = self.types[name]
        if self.remaining<0 or depth>100:
            raise ValueError("Excessive document hierarchy")
        if obj.get("_class")!=name or len(fields)+1!=len(obj):
            raise ValueError("Unexpected fields in "+name)
        if self.version==0:
            self.string(name)
            self.output.extend(_U16.pack(len(fields)))
        for key,kind in fields:
            if self.version==0:
                self.string(key)
                self.output.append(kind)
            self.value(kind,obj[key],depth+1)

    def records(self,items,depth):
        name = items[0]["_class"]
        self.schema(name)
        fields = self.types[name]
        if name=="DataStrokeKey" and fields==(("position",2),("time",1),("type",9)):
            fmt = _STROKE
        elif name=="DataTimelineKey" and fields==(("type",9),("value",1),("x",1)):
            fmt = _TIMELINE
        else:
            for item in items:
                self.fields(name,item,depth)
            return
        self.remaining -= len(items)
        for item in items:
            if item.get("_class")!=name or len(item)!=4:
                raise ValueError("Unexpected point fields")
            if fmt==_STROKE:
                self.output.extend(fmt.pack(*item["position"],item["time"],item["type"]))
            else:
                self.output.extend(fmt.pack(item["type"],item["value"],item["x"]))

    def value(self,kind,value,depth):
        out = self.output
        if kind==10:
            out.append(255 if value else 0)
        elif kind==16:
            self.string(value)
        elif kind in (18,20):
            if self.version==0:
                out.append(255 if value is None else 0)
                if value is None:
                    return
            start = len(out)
            out.extend(b"\0"*4)
            if value is None:
                return
            name = value["_class"]
            if self.version:
                self.schema(name)
            self.fields(name,value,depth)
            _U32.pack_into(out,start,len(out))
        elif kind in (17,19):
            if len(value)>self.remaining or depth>100:
                raise ValueError("Excessive array length")
            start = len(out)
            if self.version==0:
                out.extend(b"\0"*4)
            out.extend(_U32.pack(len(value)))
            if self.version==0:
                tag = 20 if kind==17 else 18
                for item in value:
                    out.append(tag)
                    self.value(tag,item,depth+1)
                _U32.pack_into(out,start,len(out))
            elif kind==17 and value:
                self.records(value,depth)
            else:
                for item in value:
                    self.value(18,item,depth+1)
        elif kind==22 and self.version:
            out.extend(value.to_bytes(16,"little"))
        else:
            fmt = _I64 if kind==9 and not self.version else _FORMATS.get(kind)
            if not fmt:
                raise ValueError(f"Unknown document field {kind}")
            out.extend(fmt.pack(*value) if isinstance(value,tuple) else fmt.pack(value))
