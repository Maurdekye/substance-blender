"""Make a new revision 91 .spp, with an optional local project template."""
from copy import deepcopy
from itertools import count
from struct import pack, unpack_from

from .archive_write import contents, New
from .document_write import EditableDocument
from .scene_write import encode
from .spp_assets import properties
from .spp_checksum import checksum
from .spp_layers import Layers, identifiers
from .spp_save import ProjectCopy, take


# Types are wire numbers in the class table, not Blender property types.
SCHEMA = {
    "DataDocument":dict(colorManagementACE=18,colorManagementOCIO=18,colorManagementWorkflow=9,
        materials=19,meshSystemSizeOverride=1,normalMapSyscoord=9,projectWorkflow=9,
        tangentSpaceMode=9,uid=12,usePhysicalSizeAsDefault=10),
    "DataMaterial":dict(additionalAmbientOcclusionMapBlending=9,additionalMaps=17,
        additionalNormalMapBlending=9,description=16,height2NormalMethod=9,normalMapBitmap=18,
        paddingMode=9,resolutionLog2=6,sceneMaterialName=16,sceneMaterialUID=12,shaderId=12,
        stacks=19,uid=12,useUVTiles=10,uvTiles=17),
    "DataMaterialStack":dict(channels=19,label=16,selections=19,shaderModel=9,stack=18,
        type=9,typeMetadata=16,uid=12),
    "DataActionGroup":dict(channelTypes=22,enabled=10,label=16,perChannelBlending=17,
        selection=15,subStack=18,tags=11,uid=12),
}


def defaults():
    """Build our own metallic/roughness setup. No external shader or preset data."""
    reader = EditableDocument(pack("<5I",0x1b7c2fdd,1,91,18,0))
    reader.version = 1
    factory = Layers(reader,{})
    factory.schemas.update(SCHEMA)
    factory.serial = count(1)
    make = factory.make
    doc = make("Document",colorManagementACE=None,colorManagementOCIO=None,
               colorManagementWorkflow=0,materials=[],meshSystemSizeOverride=0.,
               normalMapSyscoord=1,projectWorkflow=0,tangentSpaceMode=0,
               usePhysicalSizeAsDefault=False)
    channels = [factory.channel(flag) for flag in (1,2,128,8192,4194304)]
    flags = (1<<128)-1
    group = make("ActionGroup",channelTypes=flags,enabled=True,label="",
                 perChannelBlending=[factory.blending(flags,1.)],selection=(0,0),
                 subStack=make("StackActions",items=[]),tags=0)
    layer = make("LayerColor",label="Layer 1",actions=make("StackActions",items=[group]),
                 colorTag=0,enabled=True,enabledGeometryMask=True,enabledMeshDefault=True,
                 enabledMeshList=[],enabledUVTileDefault=True,enabledUVTileList=[],
                 explicitPersistentCachePin=False,gammaCompensation=False,geometryMaskType=0,
                 maskActions=None,maskEnabled=True,maskInitial=1,perChannelBlending=[])
    stack = make("MaterialStack",channels=channels,label="",selections=[],shaderModel=2,
                 stack=make("StackLayers",items=[layer]),type=0,typeMetadata="")
    space = make("ColorSpaceOverride",main=0,workflowACE="",workflowLegacy=0,workflowOCIO="")
    bitmap = make("Bitmap",alphaType=0,colorSpaceOverride=space,urlToBitmapRes="")
    material = make("Material",additionalAmbientOcclusionMapBlending=4,additionalMaps=[],
                    additionalNormalMapBlending=26,description="",height2NormalMethod=1,
                    normalMapBitmap=bitmap,paddingMode=1,resolutionLog2=(10,10),
                    sceneMaterialName="default_material",sceneMaterialUID=0,
                    shaderId=0,stacks=[stack],useUVTiles=False,uvTiles=[])
    return {"paint":{"document.bin":New(reader.write(doc)),
                     "default_material.bin":New(reader.write(material,"DataMaterial"))},
            "resources":{".alg_meta":{}},"resources.toc":New(bytes(4))}


def read(archive,item,kind):
    data = take(archive,item,16*1024**2)
    if not isinstance(item,New) and pack(">QQ",*checksum(data))!=item.digest:
        raise ValueError("Template checksum mismatch")
    if len(data)<24 or unpack_from("<III",data,4)!=(1,91,18):
        raise ValueError("Choose a revision 91 project template or leave Template empty")
    reader = EditableDocument(data)
    obj = reader.read(kind)
    return reader,obj


def allocate(item,serial):
    if isinstance(item,dict):
        if "uid" in item:
            item["uid"] = next(serial)
        for value in item.values():
            allocate(value,serial)
    elif isinstance(item,list):
        for value in item:
            allocate(value,serial)


class NewProject(ProjectCopy):
    """Share the layer, asset, cache and atomic write paths with imported projects."""

    def __init__(self,parts,materials,sizes,archive=None):
        self.archive = archive
        tree = contents(archive) if archive is not None else defaults()
        paint = tree.get("paint")
        if not isinstance(paint,dict) or set(paint)!={"document.bin","default_material.bin"}:
            raise ValueError("Expected a blank .spt with a default material")
        reader,doc = read(archive,paint["document.bin"],"DataDocument")
        template,default = read(archive,paint["default_material.bin"],"DataMaterial")
        if (doc["materials"] or doc["projectWorkflow"] or doc["colorManagementWorkflow"] or
                len(default["stacks"])!=1 or default["useUVTiles"] or default["uvTiles"] or
                default["additionalMaps"] or default["stacks"][0]["selections"]):
            raise ValueError("Choose a single-stack, untiled standard color template")
        for name,fields in template.types.items():
            reader.declare(name,fields)
        if len(materials)!=len(sizes) or len({m.uid for m in materials})!=len(materials):
            raise ValueError("Missing or duplicate texture set")
        serial = count(1+max(max(identifiers(doc)),max(identifiers(default))))
        for material,size in zip(materials,sizes):
            if size not in (128,256,512,1024,2048,4096):
                raise ValueError("Use a power-of-two bake size through 4096")
            copy = deepcopy(default)
            copy["stacks"][0]["stack"]["items"] = []
            copy["sceneMaterialName"] = material.name
            copy["sceneMaterialUID"] = material.uid
            copy["resolutionLog2"] = (size.bit_length()-1,)*2
            allocate(copy,serial)
            doc["materials"].append(copy)
        raw = reader.write(doc)
        self.reader = EditableDocument(raw)
        self.doc = self.reader.read()
        scene,meta = encode(parts,materials)
        self.tree = {k:tree[k] for k in ("resources","resources.toc","baking","editor") if k in tree}
        self.tree["paint"] = {"document.bin":New(raw,True),
                              "default_material.bin":paint["default_material.bin"],
                              "scene.assbin":New(scene,True),
                              ".alg_meta":{"scene.assbin":New(meta)}}
        # Version fields describe the target file schema. Do not embed a local model path.
        self.tree["projectsettings.ini"] = New(properties([
            (f"versionAt{stage}/{key}",2,num) for stage in ("Creation","LastSave")
            for key,num in (("major",12),("minor",1),("patch",0))]))
        self.prepare()
        self.base_flags = {}
        self.mesh_names = {m.uid:set() for m in materials}
        for part in parts:
            self.mesh_names[materials[part.material].uid].add(part.name)
