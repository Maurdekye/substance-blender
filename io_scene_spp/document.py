"""Read version 0 tagged and version 1 class-table Painter documents.
Object numbers in these samples are absolute end offsets. Check them before use.
"""
import struct

_FIXED = {1:"f",2:"2f",3:"3f",4:"4f",5:"i",6:"2i",9:"i",10:"?",11:"I",
          12:"Q",13:"9f",14:"16f",15:"2I",21:"Q"}
_FORMATS = {k: struct.Struct("<"+v) for k,v in _FIXED.items()}
_U32 = struct.Struct("<I")
_U16 = struct.Struct("<H")
_I64 = struct.Struct("<q")
_STROKE = struct.Struct("<3fi")
_TIMELINE = struct.Struct("<iff")


class Document:
    def __init__(self, data):
        self.data = data
        self.pos = 0
        self.schemas = []
        self.budget = 2_000_000

    def number(self, fmt=_U32):
        result = fmt.unpack_from(self.data, self.pos)[0]
        self.pos += fmt.size
        return result

    def byte(self):
        n = self.data[self.pos]
        self.pos += 1
        return n

    def string(self):
        size = self.number()
        start = self.pos
        self.pos += size
        if size > 4_194_304 or self.pos > len(self.data):
            raise ValueError(f"Invalid string at {start}")
        return self.data[start:self.pos].decode("utf8", "replace")

    def schema(self):
        idx = self.number()
        if idx == 0xffffffff:
            name = self.string()
            n = self.number()
            if n > 2048 or len(self.schemas) >= 4096:
                raise ValueError("Excessive document schema")
            fields = [(self.string(), self.number()) for _ in range(n)]
            self.schemas.append((name, fields))
            return name, fields
        return self.schemas[idx]

    def fields(self, name, fields, depth):
        self.budget -= 1
        if self.budget < 0 or depth > 100:
            raise ValueError("Excessive document hierarchy")
        obj = {"_class":name}
        for key, typ in fields:
            try:
                obj[key] = self.value(typ, depth+1)
            except (ValueError, IndexError, struct.error) as exc:
                raise ValueError(f"{name}.{key} at {self.pos}: {exc}") from exc
        return obj

    def records(self, schema, n, depth):
        """Use fixed-width reads only for exact version-one point schemas."""
        name, fields = schema
        if name == "DataStrokeKey" and fields == [("position", 2), ("time", 1), ("type", 9)]:
            fmt = _STROKE
        elif name == "DataTimelineKey" and fields == [("type", 9), ("value", 1), ("x", 1)]:
            fmt = _TIMELINE
        else:
            return [self.fields(*schema, depth) for _ in range(n)]

        start = self.pos
        self.pos += fmt.size * n
        self.budget -= n
        if self.budget < 0 or depth > 100 or self.pos > len(self.data):
            raise ValueError("Invalid point array")
        rows = fmt.iter_unpack(memoryview(self.data)[start:self.pos])
        if fmt == _STROKE:
            return [{"_class":name, "position":(x,y), "time":t, "type":k} for x,y,t,k in rows]
        return [{"_class":name, "type":k, "value":v, "x":x} for k,v,x in rows]

    def value(self, typ, depth):
        if typ == 22 and self.version == 1:
            # Newer files use all 16 bytes for channel flags. Preserve high bits.
            end = self.pos+16
            if end>len(self.data):
                raise ValueError("Truncated 128-bit channel field")
            flags = int.from_bytes(self.data[self.pos:end],"little")
            self.pos = end
            return flags
        if typ == 16:
            return self.string()
        if typ in (18,20):
            if self.version == 0 and self.byte() == 255:
                return None
            end = self.number()
            if not end:
                return None
            if self.version == 0:
                name = self.string()
                fields = ((self.string(),self.byte()) for _ in range(self.number(_U16)))
                obj = self.fields(name, fields, depth)
            else:
                obj = self.fields(*self.schema(), depth)
            if self.pos != end:
                raise ValueError(f"{obj['_class']} expected end {end}, at {self.pos}")
            return obj
        if typ in (17,19):
            end = self.number() if not self.version else None
            n = self.number()
            if n > self.budget:
                raise ValueError(f"Excessive array length {n}")
            if not self.version:
                values = [self.value(self.byte(),depth+1) for _ in range(n)]
                if self.pos != end:
                    raise ValueError(f"Invalid array end {self.pos}, expected {end}")
                return values
            if typ == 17 and n:
                return self.records(self.schema(), n, depth)
            return [self.value(18,depth+1) for _ in range(n)]
        fmt = _I64 if typ==9 and not self.version else _FORMATS.get(typ)
        if fmt is None:
            raise ValueError(f"Unknown property type {typ}")
        value = fmt.unpack_from(self.data,self.pos)
        self.pos += fmt.size
        return value if len(value)>1 else value[0]

    def indexed_channels(self):
        """DataChannel.type is an enum index in new files, a bit field in older ones."""
        tags = {kind for name,fields in self.schemas if name=="DataChannel"
                for key,kind in fields if key=="type"}
        if tags-{9,21} or len(tags)>1:
            raise ValueError("Ambiguous channel numbering")
        return tags=={9}

    def parse(self,expected="DataDocument"):
        if self.number() != 0x1b7c2fdd:
            raise ValueError("Unknown document signature")
        self.version = self.number()
        # One revision 81 project uses -1 for the class-table marker.
        # Require its recorded root type, size and class count. Unknown
        # versions still fail closed instead of guessing the encoding.
        sentinel = self.version==0xffffffff
        if (sentinel and len(self.data)>=24 and
                struct.unpack_from("<II",self.data,8)==(81,18) and
                0 < _U32.unpack_from(self.data,16)[0] <= 4096 and
                _U32.unpack_from(self.data,20)[0]==len(self.data)):
            self.version = 1
        if self.version == 1:
            self.pos = 20
        elif self.version == 0:
            self.pos = 12
            if self.byte() != 18:
                raise ValueError("Expected document object")
        else:
            raise ValueError(f"Unsupported Painter document version {self.version}")
        doc = self.value(18, 0)
        if sentinel and len(self.schemas)!=_U32.unpack_from(self.data,16)[0]:
            raise ValueError("Class count mismatch for revision 81")
        if not doc or doc["_class"] != expected or self.pos != len(self.data):
            raise ValueError("Incomplete Painter document")
        return doc
