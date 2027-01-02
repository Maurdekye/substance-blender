"""A source-preserving Painter Save As transaction. No Blender or external runtime."""
from hashlib import sha256
from struct import pack, unpack_from

from .archive_write import Builder, Source, New, contents, save_copy
from .document import Document
from .document_write import EditableDocument
from .spp_assets import Assets, cache, properties, string
from .spp_checksum import checksum
from .spp_layers import Layers, identifiers
from .textures import channel_flag, header, properties as read_properties


def descriptor(data):
    return sha256(data).hexdigest()


def take(archive,entry,limit=256*1024*1024):
    if isinstance(entry,New):
        return entry.data
    if not isinstance(entry,Source):
        raise ValueError("Expected a byte dataset")
    return archive.dataset(entry.addr,limit)


class Previews:
    """Update cached image data without touching unrelated channels or UV tiles."""
    def __init__(self,archive,tree,indexed):
        self.archive = archive
        self.tree = tree
        self.indexed = indexed
        self.root = tree.get("texture-cache",{})
        self.entries = None
        self.total = 0

    def load_header(self):
        self.entries = {}
        self.prefix = properties([("version",3,3),("version.minor",3,3 if self.indexed else 2)])
        if "header" not in self.root:
            return
        data = take(self.archive,self.root["header"],32*1024*1024)
        info,pos = read_properties(data)
        if info!={"version":3,"version.minor":3 if self.indexed else 2}:
            raise ValueError("Unsupported saved map index version")
        self.prefix = data[:pos]
        count, = unpack_from(">I",data,pos)
        pos += 4
        if count>250_000:
            raise ValueError("Excessive saved map count")
        for _ in range(count):
            n, = unpack_from(">I",data,pos)
            pos += 4
            if n>4096 or n%2 or pos+n+8>len(data):
                raise ValueError("Invalid saved map reference")
            key = data[pos:pos+n].decode("utf-16-be")
            pos += n
            if key in self.entries:
                raise ValueError("Duplicate saved map entry")
            self.entries[key] = data[pos:pos+8]
            pos += 8
        if pos!=len(data):
            raise ValueError("Unsupported saved map reference data")

    def update(self,uid,flag,pixels,point=(0,0)):
        from . import uv_tiles
        if self.entries is None:
            self.load_header()
        tiles = self.root.setdefault(str(uid),{})
        tile = uv_tiles.cache_key(point)
        if len(tiles)==1 and point==uv_tiles.ORIGIN:
            tile = next(iter(tiles))
        if (len(tiles)>1 or point!=uv_tiles.ORIGIN) and tile not in tiles:
            raise ValueError("Missing saved maps for this UV tile")
        maps = tiles.setdefault(tile,{})
        index = flag.bit_length()-1 if self.indexed else flag
        key = str(index)
        if key in maps:
            data = take(self.archive,maps[key])
            fmt = header(data)[0]["internalFormat"]
            del data
        else:
            fmt = {1:35907,2:33327,16:35907,4194304:34842}.get(flag,33323)
            width = 4 if self.indexed else 8
            old = take(self.archive,maps["list"]) if "list" in maps else b""
            if len(old)%(12+width):
                raise ValueError("Unknown cache channel list")
            maps["list"] = New(old+bytes(12)+index.to_bytes(width,"big"))
        data = cache(pixels,fmt)
        if len(data)>256*1024*1024:
            raise ValueError("Saved channel too large. Reduce export resolution")
        self.total += len(data)
        if self.total>1024**3:
            raise ValueError("Too many large saved maps. Save one texture set at a time")
        maps[key] = New(data,True)
        # The renderer-specific cache token is undocumented. A fresh token
        # identifies these new preview bytes. Painter may regenerate the map.
        self.entries[f"texture-cache/{uid}/{tile}/{key}"] = sha256(data).digest()[:8]

    def finish(self):
        if self.entries is not None:
            data = bytearray(self.prefix)
            data.extend(pack(">I",len(self.entries)))
            for key,token in self.entries.items():
                data.extend(string(key))
                data.extend(token)
            self.root["header"] = New(data)
            self.tree["texture-cache"] = self.root


class ProjectCopy:
    def __init__(self,archive,fingerprint):
        self.archive = archive
        self.tree = contents(archive)
        old = self.tree["paint"]["document.bin"]
        data = take(archive,old,128*1024*1024)
        if descriptor(data)!=fingerprint:
            raise ValueError("This project differs from the imported version. Select its original copy")
        if pack(">QQ",*checksum(data))!=old.digest:
            raise ValueError("The source document checksum does not match")
        self.reader = EditableDocument(data)
        self.doc = self.reader.read()
        self.prepare()

    def prepare(self):
        self.keep_vectors = False
        self.vector_counts = [0,0]
        self.layers = Layers(self.reader,self.doc)
        self.assets = Assets(self.archive,self.tree,self.layers.version)
        self.indexed = self.reader.indexed_channels()
        self.views = Previews(self.archive,self.tree,self.indexed)
        self.sets = {m["sceneMaterialUID"]:m for m in self.doc["materials"]}
        self.normals = self.doc["normalMapSyscoord"]

    def stack(self,uid):
        m = self.sets.get(int(uid))
        if m is None:
            raise ValueError("Missing source texture set")
        if len(m["stacks"])!=1:
            raise ValueError("Editing a texture set with multiple material stacks is not supported yet")
        return m["stacks"][0]

    def other_tiles(self,uid,point=(0,0)):
        from . import uv_tiles
        tiles = [tuple(t["indices"]) for t in self.sets[int(uid)].get("uvTiles",())]
        if not tiles:
            if point!=uv_tiles.ORIGIN:
                raise ValueError("This texture set has no additional tiles")
            return []
        cached = self.tree.get("texture-cache",{}).get(str(uid),{})
        if point!=uv_tiles.ORIGIN:
            uv_tiles.coordinates(self.sets[int(uid)],cached)
        elif len(tiles)>1 and cached and uv_tiles.cache_key(point) not in cached:
            raise ValueError("This UV texture set has no identifiable origin tile")
        if point not in tiles or len(set(tiles))!=len(tiles):
            raise ValueError("Missing or ambiguous UV tile. Reimport with Separate UV tiles")
        return [t for t in tiles if t!=point]

    def channels(self,uid):
        return {channel_flag(c["type"],self.indexed) for c in self.stack(uid)["channels"]}

    def add_channels(self,uid,flags):
        stack = self.stack(uid)
        for flag in sorted(set(flags)-self.channels(uid)):
            stack["channels"].append(self.layers.channel(flag))

    def save(self,source,path):
        self.assets.finish()
        self.views.finish()
        doc = self.reader.write(self.doc)
        changed = (isinstance(self.tree["paint"]["document.bin"],New) or
                   isinstance(self.tree["paint"].get("scene.assbin"),New) or
                   doc!=self.reader.data or self.assets.urls or self.assets.vectors or
                   self.views.entries is not None)
        if changed:
            if len(doc)>128*1024*1024:
                raise ValueError("New Painter document is too large")
            ids = set()
            for uid in identifiers(self.doc):
                if uid in ids:
                    raise ValueError("Duplicate project ID. Use the combined appearance option for duplicated source layers")
                ids.add(uid)
            old = self.tree["paint"]["document.bin"]
            if isinstance(old,New) or doc!=self.reader.data:
                self.tree["paint"]["document.bin"] = New(doc,old.chunked)

        def write(stream):
            if changed:
                Builder(stream,self.archive).write_tree(self.tree)
            else:
                # In the absence of an edit retain even physical byte offsets.
                buf = self.archive.buf
                for pos in range(0,len(buf),4*1024*1024):
                    stream.write(buf[pos:pos+4*1024*1024])

        def verify(result):
            tree = contents(result)
            pending = [(self.tree,tree)]
            while pending:
                expected,actual = pending.pop()
                if expected.keys()!=actual.keys():
                    raise ValueError("Exported project directory mismatch")
                for key,item in expected.items():
                    entry = actual[key]
                    if isinstance(item,dict):
                        pending.append((item,entry))
                    elif isinstance(item,New):
                        if take(result,entry)!=item.data:
                            raise ValueError("Exported project data mismatch")
                    elif item.digest!=entry.digest:
                        raise ValueError("Original resource checksum changed")
            raw = take(result,tree["paint"]["document.bin"])
            if raw!=doc:
                raise ValueError("Exported layer data mismatch")
            Document(raw).parse()
            scene = self.tree["paint"].get("scene.assbin")
            if isinstance(scene,New):
                from .project import load
                project = load(result)
                if {m.uid for m in project.materials}!=getattr(self,"model_uids",self.sets.keys()):
                    raise ValueError("Model and texture set IDs differ after writing")

        save_copy(source,path,write,verify)
        return bool(changed)
