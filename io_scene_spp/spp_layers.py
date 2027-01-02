"""Construct local uniform, bitmap and mask layers using project-native field types."""
from itertools import count
from struct import unpack_from

# Only declare missing classes. Existing classes must match the document itself.
# A class may be absent in a project that has never used that tool.
def schemas(version):
    flags = 22 if version==91 else 12
    desc = {
        "DataInt2Box":dict(value=6),
        "DataByteArrayBox":dict(value=16),
        "DataBlending":dict(blendingMode=9,channelTypes=flags,opacity=1),
        "DataSourceUniform":dict(channelTypes=flags,color=3,opacity=1,uid=12),
        "DataActionAnchor":dict(channelTypes=flags,enabled=10,label=16,selection=15,tags=11,uid=12),
        "DataLevels":dict(clamp=9,gamma=3,inputMaximum=3,inputMinimum=3,
                          outputMaximum=3,outputMinimum=3,uid=12),
        "DataReference":dict(bindings=17,source=15,sourceLabel=16,uid=12),
        "DataSourceReference":dict(alphaMatte=9,channelTypes=flags,levels=18,mode=9,
                                   opacity=1,reference=18,uid=12),
        "DataSourceBitmap":dict(bitmap=18,channelTypes=flags,opacity=1,uid=12),
        "DataBitmap":dict(alphaType=9,uid=12,urlToBitmapRes=16),
        "DataStackActions":dict(items=19,uid=12),
        "DataStackLayers":dict(items=19,uid=12),
        "DataLayerColor":dict(actions=18,colorTag=9,enabled=10,enabledGeometryMask=10,
            enabledMeshDefault=10,enabledMeshList=17,enabledUVTileDefault=10,
            enabledUVTileList=17,gammaCompensation=10,geometryMaskType=9,label=16,
            maskActions=18,maskEnabled=10,maskInitial=9,perChannelBlending=17,uid=12),
        "DataActionFill":dict(backfaceCulling=10,backfaceCullingAngle=1,backfaceCullingHardness=1,
            channelTypes=flags,cylinderCullingAngle=1,dddEulerAngles=3,dddGrid=18,
            dddPosition=3,dddSize=3,dddWrap=9,depthCulling=10,depthCullingHardness=1,
            enabled=10,filtering=9,label=16,perChannelBlending=17,projection=9,selection=15,
            sideHardness=1,sources=19,tags=11,uid=12,uvGrid=18,uvSamplingWrap=9),
        "Data2DTransformation":dict(GUIPivot=2,GUIScaleRatioLocked=10,rotation=1,translation=2),
        "DataGridDeformation":dict(depth=1,gridSize=6,uid=12,vertices=17),
        "DataGridVertex":dict(position3D=3,positionUV=2,tangentColumnNext=3,
            tangentColumnPrev=3,tangentRowNext=3,tangentRowPrev=3),
    }
    if version==68:
        desc["Data2DTransformation"]["scale"] = 2
        desc["DataActionFill"].update(uvTransformation0=20,uvTransformation1=20)
        desc["DataBitmap"].update(colorSpace=9,colorSpaceACE=16,colorSpaceOCIO=16)
    else:
        desc["Data2DTransformation"].update(physicalSizeBoundedByScaleFactors=10,
            scaleFactors=2,scaleMode=9,scalePhysicalSize=2)
        desc["DataActionFill"].update(uvTransformation=20,cylinderHideCaps=10)
        desc["DataBitmap"]["colorSpaceOverride"] = 20
        desc["DataColorSpaceOverride"] = dict(main=9,workflowACE=16,workflowLegacy=9,workflowOCIO=16)
    if version>=80:
        desc["DataLayerColor"]["explicitPersistentCachePin"] = 10
        desc["DataActionFill"]["uvTransferChannel"] = 11
    desc["DataChannel"] = dict(format=9,type=21,uid=12,userIsColorManaged=10,userName=16)
    if version in (82,91):
        # The automatic resolution layout is observed in revision 82.
        # Revision 91 uses the expanded channel mask type on all sources.
        desc["DataResolutionOverride"] = dict(log2Offset=5,manualValue=6,mode=9)
        desc["DataSourceVectorial"] = dict(artBoardId=16,channelTypes=flags,colorSpaceOverride=20,
            fitToSquare=10,manualViewRectOverride=4,opacity=1,resolutionOverride=20,
            subsetId=16,uid=12,urlToVectorialRes=16,viewRectOverride=9)
    if version==91:
        desc["DataChannel"] = dict(backgroundColor=4,backgroundColorIsOverriden=10,
            colorProfileOverride=9,format=9,shaderModelOverride=9,type=9,uid=12,
            userDescription=16,userIsColor=10,userName=16)
        desc["DataGridDeformation"].update(stickyBackupVertices=17,stickyState=10)
        desc["DataActionFill"].update(changeFlags=11,symmetry=20)
        desc["DataSymmetry"] = dict(count=11,enabled=10,matrix=14,uvFlip=9)
    desc["DataLayerGroup"] = dict(desc["DataLayerColor"],GUIcollapsedState=10,subStack=18)
    if version==68:
        del desc["DataLayerGroup"]["actions"]
    return desc


def identifiers(tree):
    if isinstance(tree,dict):
        if "uid" in tree:
            yield tree["uid"]
        if tree.get("_class") not in {"DataStrokeKey","DataTimelineKey"}:
            for value in tree.values():
                if isinstance(value,(dict,list)):
                    yield from identifiers(value)
    elif isinstance(tree,list):
        for obj in tree:
            yield from identifiers(obj)


class Layers:
    def __init__(self,reader,doc):
        self.version = unpack_from("<I",reader.data,8)[0]
        if self.version not in {68,78,80,81,82,91}:
            raise ValueError(f"Saving Painter data revision {self.version} is untested")
        self.reader = reader
        self.schemas = schemas(self.version)
        self.serial = count(1+max(identifiers(doc),default=0))

    def make(self,name,**values):
        key = "Data"+name
        schema = self.schemas[key]
        actual = self.reader.types.get(key)
        if actual is None:
            self.reader.declare(key,sorted(schema.items()))
        elif dict(actual)!=schema:
            raise ValueError(f"Unsupported {key} fields in the source project")
        if "uid" in schema:
            values["uid"] = next(self.serial)
        return dict(_class=key,**{k:values[k] for k in schema})

    def transform(self):
        return self.make("2DTransformation",GUIPivot=(.5,.5),GUIScaleRatioLocked=True,
                         physicalSizeBoundedByScaleFactors=False,rotation=0.,scale=(1.,1.),
                         scaleFactors=(1.,1.),scaleMode=0,scalePhysicalSize=(10.,10.),
                         translation=(0.,0.))

    def grid(self):
        # A flat, undeformed 3 x 3 grid with one-third tangent lengths.
        points = [self.make("GridVertex",position3D=(x-1,y-1,0.),positionUV=(x*.5,y*.5),
                  tangentColumnNext=((x<2)/3,0.,0.),tangentColumnPrev=(-(x>0)/3,0.,0.),
                  tangentRowNext=(0.,(y<2)/3,0.),tangentRowPrev=(0.,-(y>0)/3,0.))
                  for y in range(3) for x in range(3)]
        return self.make("GridDeformation",depth=.1,gridSize=(3,3),stickyState=False,
                         stickyBackupVertices=[],vertices=points)

    def uniform(self,flag,value):
        values = tuple(value) if isinstance(value,(list,tuple)) else (float(value),)*3
        return self.make("SourceUniform",channelTypes=flag,color=values,opacity=1.)

    def color_reference(self,uid):
        ref = self.make("Reference",bindings=[],source=(uid,0),sourceLabel="")
        zero,one = (0.,)*3,(1.,)*3
        levels = self.make("Levels",clamp=0,gamma=one,inputMaximum=one,inputMinimum=zero,
                           outputMaximum=one,outputMinimum=zero)
        return self.make("SourceReference",alphaMatte=0,channelTypes=1,levels=levels,
                         mode=2,opacity=1.,reference=ref)

    def bitmap(self,flag,url):
        override = None
        if self.version!=68:
            override = self.make("ColorSpaceOverride",main=0,workflowACE="",workflowOCIO="",
                                 workflowLegacy=0)
        bitmap = self.make("Bitmap",alphaType=0,urlToBitmapRes=url,
                           colorSpace=0,colorSpaceACE="",colorSpaceOCIO="",colorSpaceOverride=override)
        return self.make("SourceBitmap",bitmap=bitmap,channelTypes=flag,opacity=1.)

    def vector_available(self):
        for key in ("DataSourceVectorial","DataColorSpaceOverride","DataResolutionOverride"):
            if key not in self.schemas:
                return False
            if key in self.reader.types and dict(self.reader.types[key])!=self.schemas[key]:
                return False
        return True

    def vector(self,url,square=False,board=""):
        if not self.vector_available():
            raise ValueError("Unsupported vector source layout")
        color = self.make("ColorSpaceOverride",main=0,workflowACE="",workflowOCIO="",workflowLegacy=0)
        resolution = self.make("ResolutionOverride",log2Offset=0,manualValue=(1024,1024),mode=0)
        return self.make("SourceVectorial",artBoardId=board,channelTypes=1,colorSpaceOverride=color,
                         fitToSquare=square,manualViewRectOverride=(0.,0.,0.,0.),opacity=1.,
                         resolutionOverride=resolution,subsetId="",urlToVectorialRes=url,viewRectOverride=0)

    def channel(self,flag):
        number = flag.bit_length()-1 if self.version==91 else flag
        fmt = {1:0,2:5,16:0,4194304:6}.get(flag,1)
        return self.make("Channel",backgroundColor=(0.,0.,0.,1.),backgroundColorIsOverriden=False,
                         colorProfileOverride=0,format=fmt,shaderModelOverride=0,type=number,
                         userDescription="",userIsColor=True,userIsColorManaged=False,userName="")

    def blending(self,flags,strength,mode=25):
        return self.make("Blending",channelTypes=flags,blendingMode=mode,opacity=strength)

    def fill(self,sources,mask=False):
        symmetry = None
        if self.version==91:
            symmetry = self.make("Symmetry",count=0,enabled=False,uvFlip=0,
                                 matrix=tuple(float(i%5==0) for i in range(16)))
        all_channels = (1<<(128 if self.version==91 else 64))-1
        return self.make("ActionFill",backfaceCulling=False,backfaceCullingAngle=.5,
                         backfaceCullingHardness=.5,changeFlags=0,
                         channelTypes=0 if mask else all_channels,
                         cylinderCullingAngle=1.,cylinderHideCaps=False,
                         dddEulerAngles=(0.,0.,0.),dddGrid=self.grid(),dddPosition=(0.,0.,0.),
                         dddSize=(1.,1.,1.),dddWrap=1,depthCulling=True,depthCullingHardness=.75,
                         enabled=True,filtering=2,label="",perChannelBlending=[],projection=0,
                         selection=(0,0),sideHardness=.5,sources=sources,symmetry=symmetry,
                         tags=0,uvGrid=None,uvSamplingWrap=3,uvTransferChannel=0,
                         uvTransformation=self.transform(),uvTransformation0=self.transform(),
                         uvTransformation1=self.transform())

    def mask(self,url):
        return self.make("StackActions",items=[self.fill([self.bitmap(1,url)],mask=True)])

    def restrict_tiles(self,layer,exclude):
        """Geometry mask mode zero uses the listed tiles as exceptions."""
        layer["geometryMaskType"] = 0
        layer["enabledGeometryMask"] = True
        layer["enabledUVTileDefault"] = True
        layer["enabledUVTileList"] = [self.make("Int2Box",value=tile) for tile in exclude]
        return layer

    def layer(self,label,sources=(),*,children=None,enabled=True,blends=(),mask=None,mask_enabled=True):
        folder = children is not None
        if not folder and not sources:
            raise ValueError("A fill layer needs at least one source")
        actions = None
        if not folder or self.version!=68:
            actions = self.make("StackActions",items=[] if folder else [self.fill(list(sources))])
        sub = self.make("StackLayers",items=children) if folder else None
        return self.make("LayerGroup" if folder else "LayerColor",label=label,actions=actions,
                         subStack=sub,GUIcollapsedState=False,colorTag=0,enabled=enabled,
                         enabledGeometryMask=True,enabledMeshDefault=True,enabledMeshList=[],
                         enabledUVTileDefault=True,enabledUVTileList=[],explicitPersistentCachePin=False,
                         gammaCompensation=False,geometryMaskType=0,maskActions=mask,
                         maskEnabled=mask_enabled,maskInitial=0 if mask else 1,
                         perChannelBlending=list(blends))
