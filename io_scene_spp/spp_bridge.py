"""Translate Blender layers to native project operations. Keep untouched sources intact."""
from hashlib import sha256
import json

import numpy as np

from . import color_links, color_write, detail, folders, geometry_masks, graph, mask_tools, modes, project, projection, spp_bake, uv_tiles


class CombinedRequired(ValueError):
    """An edit that cannot be represented by the current layer writer."""


def image_id(image):
    if image is None:
        return ""
    if image.packed_file and not image.is_dirty:
        return sha256(image.packed_file.data).hexdigest()
    return sha256(projection.rgba(image)).hexdigest()


def plain(value):
    if isinstance(value,(str,float,bool,int)):
        return value
    return list(value)


def state(layer):
    result = dict(name=layer.name,visible=layer.visible,opacity=layer.opacity,
                  mask=image_id(layer.mask),mask_on=layer.use_mask,invert=layer.invert,
                  steps=len(layer.masks),coverage=image_id(layer.coverage),stroke=layer.use_coverage,
                  geometry=layer.geometry_rule,geometry_on=layer.use_geometry,adjustments={})
    if layer.mask and layer.masks:
        result["steps"] = sha256(mask_tools.coverage(layer)).hexdigest()
    for prop in layer.bl_rna.properties:
        key = prop.identifier
        if (key in ("adjust","hue","saturation","value") or
                key.startswith(("light_","finish_"))):
            value = getattr(layer,key)
            result["adjustments"][key] = image_id(value) if prop.type=="POINTER" else plain(value)
    for key,*_ in graph.CHANNEL_INFO:
        result[key] = dict(value=plain(getattr(layer,key)),enabled=getattr(layer,"use_"+key),
                           blend=layer.blend if key=="color" else getattr(layer,"blend_"+key),
                           opacity=getattr(layer,"opacity_"+key),
                           image=image_id(layer.paint if key=="color" else getattr(layer,"map_"+key)),
                           coverage=image_id(getattr(layer,"cover_"+key,None)))
    if layer.color_link:
        result["color"]["link"] = layer.color_link
    return result


def remember(layer,row):
    """Record the actual imported approximation, including placeholders."""
    layer["spp_origin"] = row["source_uid"]
    layer["spp_initial"] = json.dumps(state(layer),separators=(",",":"))


def resize(values,shape):
    if values.shape==shape:
        return values
    h,w = shape
    src = values[:,:,None]
    result = np.empty(shape,np.float32)
    x = (np.arange(w)+.5)/w
    for y in range(0,h,128):
        rows = result[y:y+128]
        v = (np.arange(y,y+len(rows))+.5)/h
        uv = np.stack(np.meshgrid(x,v),axis=2).reshape(-1,2)
        rows[:] = projection.sample(src,uv).reshape(rows.shape)
    return result


def mask_values(layer,extra=None,*,strokes=True):
    mask = None
    if layer.mask:
        mask = mask_tools.coverage(layer)
        if layer.invert:
            mask = 1.-mask
    if strokes and layer.coverage and layer.use_coverage:
        if layer.mask and not layer.use_mask:
            raise CombinedRequired("Separate disabled mask and active strokes")
        coverage = projection.rgba(layer.coverage)[:,:,0]
        mask = coverage if mask is None else mask*resize(coverage,mask.shape)
    if extra is not None:
        if layer.mask and not layer.use_mask:
            raise CombinedRequired("Disabled mask and shared paint alpha")
        mask = extra if mask is None else mask*resize(extra,mask.shape)
    return mask


def adjust_bitmap(values,key,directx):
    if key=="height":
        return values*.5+.5
    if key=="normal" and directx:
        values = values.copy()
        values[:,:,1] = 1.-values[:,:,1]
    return values


def blend_mode(name):
    if name=="MIX":
        return 25
    for code,mode in modes.LAYER.items():
        if mode==name:
            return code
    raise CombinedRequired("Unsupported blending mode "+name)


def default_blend(key,mode):
    return key=="height" and mode=="ADD" or key=="normal" and mode=="RNM"


def blend_records(factory,records,flag,opacity,mode,implicit=False):
    remaining = []
    previous = 25
    for old in records:
        bits = old["channelTypes"]
        if bits & flag:
            previous = old["blendingMode"]
            if bits!=flag:
                remaining.append(dict(old,channelTypes=bits & ~flag))
        else:
            remaining.append(old)
    if not implicit:
        remaining.append(factory.blending(flag,opacity,previous if mode is None else blend_mode(mode)))
    return remaining


def edit_uniform(record,factory,flag,value,on,detach=False):
    stack = record.get("actions")
    actions = project.direct_actions(record)
    choices = [(index,act) for index,act in enumerate(actions)
               if act["_class"]=="DataActionFill" and act.get("enabled",True)]
    if len(choices)!=1:
        raise CombinedRequired("This edit needs a single fill source")
    index,fill = choices[0]
    sources = list(fill["sources"])
    matches = [i for i,s in enumerate(sources) if s.get("channelTypes",0)&flag]
    bits = fill["channelTypes"]
    if on:
        if not matches:
            sources.append(factory.uniform(flag,value))
        elif (detach and flag==1 and len(matches)==1 and sources[matches[0]]["_class"]=="DataSourceReference"
              and sources[matches[0]].get("channelTypes")==1):
            sources[matches[0]] = factory.uniform(flag,value)
        elif (len(matches)==1 and sources[matches[0]]["_class"]=="DataSourceUniform" and
              sources[matches[0]]["channelTypes"]==flag):
            rgb = tuple(value) if isinstance(value,list) else (value,)*3
            sources[matches[0]] = dict(sources[matches[0]],color=rgb)
        else:
            raise CombinedRequired("This channel comes from a generator or bitmap")
        bits |= flag
    else:
        bits &= ~flag
    items = list(actions)
    items[index] = dict(fill,sources=sources,channelTypes=bits)
    record["actions"] = dict(stack,items=items)


def is_unit_fill(action):
    if action.get("projection")!=0:
        return False
    transform = action.get("uvTransformation") or action.get("uvTransformation0") or {}
    scale = transform.get("scaleFactors",transform.get("scale",(1.,1.)))
    return (tuple(scale)==(1.,1.) and tuple(transform.get("translation",(0.,0.)))==(0.,0.)
            and not transform.get("rotation",0.))


def bitmap_values(layer,key,dx,paint,generated=None,gain=None,strokes=None):
    """Use an image's own alpha for channels with independent stroke coverage."""
    values = generated if generated is not None else paint if key=="color" else None
    if generated is None and key!="color" and getattr(layer,"map_"+key):
        rgba = projection.rgba(getattr(layer,"map_"+key))
        values = rgba[:,:,:3] if key in ("normal","glow") else rgba[:,:,0]
    alpha = None
    if key=="color" and generated is not None and paint is not None and paint.shape[2]==4:
        alpha = paint[:,:,3]
    if key!="color":
        cover = getattr(layer,"cover_"+key)
        if cover:
            alpha = projection.rgba(cover)[:,:,0]
        elif paint is not None:
            alpha = paint[:,:,3]
    if strokes is not None:
        if key=="color" and values is not None and values.shape[2]==4:
            alpha = values[:,:,3]
            values = values[:,:,:3]
        alpha = strokes if alpha is None else alpha*resize(strokes,alpha.shape)
    if gain is not None and (gain!=1. or key=="normal" and values is None):
        # A default additive height or detail normal has no explicit blend
        # record. Encode partial opacity as source coverage instead.
        if alpha is None:
            alpha = np.full(values.shape[:2] if values is not None else (4,4),gain,np.float32)
        else:
            alpha = alpha*gain
    if alpha is None:
        return adjust_bitmap(values,key,dx) if values is not None else None
    if values is None:
        val = np.asarray(plain(getattr(layer,key)),np.float32)
        if key in ("color","glow"):
            val = np.where(val<=.0031308,12.92*val,1.055*val**(1/2.4)-.055)
        values = np.broadcast_to(val,alpha.shape if val.ndim==0 else (*alpha.shape,3))
    values = adjust_bitmap(values,key,dx)
    result = np.empty((*values.shape[:2],4),np.float32)
    result[:,:,:3] = values if values.ndim==3 else values[:,:,None]
    result[:,:,3] = resize(alpha,values.shape[:2])
    return result


def replace_image(record,copy,flag,key,pixels):
    """Replace one ordinary UV bitmap or uniform input without changing its layer ID."""
    actions = project.direct_actions(record)
    found = [(i,a) for i,a in enumerate(actions)
             if a["_class"]=="DataActionFill" and a.get("enabled",True)]
    if (len(found)!=1 or not is_unit_fill(found[0][1]) or
            any(a.get("enabled",True) and a is not found[0][1] for a in actions)):
        raise CombinedRequired("Repainted projection, generated material or stroke action")
    index,fill = found[0]
    sources = list(fill["sources"])
    matches = [i for i,s in enumerate(sources) if s.get("channelTypes",0)&flag]
    if len(matches)>1:
        raise CombinedRequired("Overlapping image inputs")
    if matches:
        previous = sources[matches[0]]
        if (previous["_class"] not in {"DataSourceBitmap","DataSourceUniform"} or
                previous["channelTypes"]!=flag):
            raise CombinedRequired("Repainted filter or multi-channel input")
    url = copy.assets.add(pixels,high=key in ("normal","height"))
    replacement = copy.layers.bitmap(flag,url)
    if matches:
        replacement["uid"] = previous["uid"]
        if previous.get("bitmap"):
            replacement["bitmap"]["uid"] = previous["bitmap"]["uid"]
        sources[matches[0]] = replacement
    else:
        sources.append(replacement)
    items = list(actions)
    items[index] = dict(fill,sources=sources,channelTypes=fill["channelTypes"]|flag)
    record["actions"] = dict(record["actions"],items=items)


class Stack:
    """Build one texture set. Nothing is assigned to its document until it succeeds."""
    def __init__(self,copy,mat,render,bake_edits,uid=None,tile=uv_tiles.ORIGIN):
        self.render = render
        self.bake_edits = bake_edits
        self.original_inputs = []
        self.copy = copy
        self.factory = copy.layers
        self.mat = mat
        self.uid = int(mat.spp_uid) if uid is None else uid
        self.original = copy.stack(self.uid)["stack"]["items"]
        self.rows = {str(r["uid"]):r for _,r in project.walk(self.original)}
        self.outputs = {}
        self.shared = {l.color_link for l in mat.spp_layers if l.color_link}
        self.channels = copy.channels(self.uid)
        self.tile = tile
        self.other_tiles = copy.other_tiles(self.uid,tile)
        self.dirty = set()
        self.used = set()
        self.added = 0
        self.modified = 0
        self.rebuilt = False
        self.dx = copy.normals==0

    def mark_all(self):
        self.dirty.update(self.channels.intersection(graph.CHANNELS))

    def mask(self,layer,extra=None,*,strokes=True):
        values = mask_values(layer,extra,strokes=strokes)
        if values is None:
            return None
        return self.factory.mask(self.copy.assets.add(values))

    def edited_mask(self,result,layer):
        """Keep previous mask inputs and anchors below an opaque bitmap edit."""
        old = result.get("maskActions")
        replacement = self.mask(layer)
        if not old or replacement is None:
            result["maskActions"] = replacement
            result["maskInitial"] = 0 if replacement else 1
            return
        # An action stack is stored bottom first. Preserve the stack UID and
        # avoid mutating the shallow copy of the parsed source layer.
        last, = replacement["items"]
        last["label"] = "Blender mask"
        result["maskActions"] = dict(old,items=[*old["items"],last])

    def existing(self,layer,children):
        uid = layer.get("spp_origin")
        if not uid or uid not in self.rows or not layer.get("spp_initial"):
            raise CombinedRequired("An imported layer is missing its source identifier")
        if uid in self.used:
            raise CombinedRequired("Duplicate of an imported layer")
        self.used.add(uid)
        result = self.rows[uid].copy()
        baseline = json.loads(layer["spp_initial"])
        baseline.setdefault("geometry","")
        baseline.setdefault("geometry_on",True)
        now = state(layer)
        previous_link = baseline["color"].get("link")
        if previous_link and previous_link==layer.color_link:
            # The consumer tracks the source. Its cached RGB is not an edit.
            now["color"]["value"] = baseline["color"]["value"]
        if children is not None:
            result["subStack"] = dict(result["subStack"],items=children)
        if baseline==now:
            return result
        if self.other_tiles:
            excluded = {tuple(t["value"]) for t in result.get("enabledUVTileList",())}
            all_tiles = {self.tile,*self.other_tiles}
            enabled_tiles = all_tiles-excluded if result.get("enabledUVTileDefault",True) else all_tiles & excluded
            if not (result.get("enabledGeometryMask") and result.get("geometryMaskType")==0
                    and enabled_tiles=={self.tile}):
                raise CombinedRequired("A source layer also affects other UV tiles")
        self.modified += 1
        if any(baseline[k]!=now[k] for k in ("geometry","geometry_on")):
            if self.other_tiles:
                raise CombinedRequired("Part selections on other UV tiles")
            if not geometry_masks.matches_source(layer):
                raise CombinedRequired("Choose mesh names from the original project for "+layer.name)
            geometry_masks.write(self.factory,result,layer)
            self.mark_all()
        if baseline["name"]!=now["name"]:
            result["label"] = layer.name
        if baseline["visible"]!=now["visible"]:
            result["enabled"] = layer.visible
            self.mark_all()
        if baseline["adjustments"]!=now["adjustments"]:
            if not color_write.edit_filter(result,layer,baseline["adjustments"],now["adjustments"]):
                raise CombinedRequired("Edited procedural material or color filter")
            self.dirty.add(1)
        if any(baseline[k]!=now[k] for k in ("mask","invert","steps","coverage","stroke")):
            self.edited_mask(result,layer)
            self.mark_all()
        if baseline["mask_on"]!=now["mask_on"] or result.get("maskActions") and not baseline["mask"]:
            result["maskEnabled"] = layer.use_mask
            self.mark_all()
        for key,_,flag,*_ in graph.CHANNEL_INFO:
            base,cur = baseline[key],now[key]
            changed = base["image"]!=cur["image"] or base["coverage"]!=cur["coverage"]
            mode = cur["blend"] if base["blend"]!=cur["blend"] else None
            weight = (mode or cur["opacity"]!=base["opacity"] or
                      (flag in self.channels and baseline["opacity"]!=now["opacity"]))
            strength = layer.opacity*cur["opacity"]
            implicit = not layer.folder and default_blend(key,cur["blend"])
            # An explicit normal or height blend would turn a default
            # detail/additive channel into Mix on the next import. For a
            # supported fill, bake its new weight into that input's alpha.
            rewrite = weight and implicit and cur["enabled"] and (strength!=1. or key=="normal")
            if rewrite or changed and cur["enabled"] and (cur["image"] or cur["coverage"]):
                paint = projection.rgba(layer.paint) if layer.paint else None
                pixels = bitmap_values(layer,key,self.dx,paint,gain=strength if implicit else None)
                if pixels is None:
                    raise CombinedRequired("Changed stroke channel")
                replace_image(result,self.copy,flag,key,pixels)
                self.dirty.add(flag)
            elif (changed or base["enabled"]!=cur["enabled"] or base["value"]!=cur["value"] or
                  base.get("link")!=cur.get("link")):
                value = cur["value"]
                if key=="normal" and self.dx:
                    value[1] = 1.-value[1]
                edit_uniform(result,self.factory,flag,value,cur["enabled"],detach=bool(base.get("link")))
                self.dirty.add(flag)
            if weight:
                result["perChannelBlending"] = blend_records(self.factory,result["perChannelBlending"],
                                                               flag,strength,mode,implicit)
                self.dirty.add(flag)
        return result

    def recovered(self,layer,children):
        """Keep supported source records. Optionally bake only incompatible edits."""
        uid = layer.get("spp_origin")
        duplicate = uid in self.used
        try:
            return self.existing(layer,children)
        except CombinedRequired:
            row = self.rows.get(uid)
            if (not self.bake_edits or self.other_tiles or layer.folder or
                    not self.rebuilt or not row or row["_class"]!="DataLayerColor" or
                    not layer.get("spp_initial")):
                raise
            # Never discard an action stack. The new fill gets independent
            # IDs. Keep the source record exactly once in the hidden group.
            fresh = self.new(layer,None)
            if fresh is None:
                raise CombinedRequired("No visible inputs to save for "+layer.name) from None
            if not duplicate:
                self.original_inputs.append(row)
            self.mark_all()
            return fresh

    def new(self,layer,children):
        if layer.light_normals and not layer.folder:
            raise CombinedRequired("Lighting outside a folder")
        separate = any(getattr(layer,"cover_"+k) for k,*_ in graph.CHANNEL_INFO[1:])
        paint = projection.rgba(layer.paint) if layer.paint else None
        if paint is not None and not separate and not paint[:,:,3].any() and not layer.folder:
            return None
        if layer.folder:
            flags = [item for item in graph.CHANNEL_INFO if self.render.contributes(layer,item[0])]
        else:
            flags = [item for item in graph.CHANNEL_INFO if getattr(layer,"use_"+item[0])]
        if not flags and not layer.folder:
            return None
        # A disabled mask must never disable brush coverage. In that case
        # carry the strokes in each input and save the mask independently.
        strokes = None
        if layer.mask and not layer.use_mask and layer.use_coverage and layer.coverage:
            if layer.folder:
                raise CombinedRequired("Disabled folder mask and separate strokes")
            strokes = projection.rgba(layer.coverage)[:,:,0]
        mask = self.mask(layer,strokes=strokes is None)
        sources,blends = [],[]
        overrides = []
        for key,_,flag,*_ in flags:
            mode = layer.blend if key=="color" else getattr(layer,"blend_"+key)
            strength = layer.opacity*getattr(layer,"opacity_"+key)
            default = not layer.folder and default_blend(key,mode)
            if layer.folder:
                adjustment = key=="color" and (layer.adjust or layer.light_normals)
                if adjustment or mode not in modes.LAYER.values():
                    if not self.bake_edits:
                        raise CombinedRequired("A folder adjustment needs the layers below it")
                    pixels = adjust_bitmap(self.render.blend(layer,key),key,self.dx)
                    url = self.copy.assets.add(pixels,high=key in ("normal","height"))
                    sources.append(self.factory.bitmap(flag,url))
                    if key in ("normal","height"):
                        overrides.append(self.factory.blending(flag,1.,25))
                    mode = "MIX"
                    self.dirty.add(flag)
                    del pixels
            else:
                adjusted_fill = (key=="color" and layer.adjust and color_links.solid(layer)
                                 and layer.anchor_id in self.shared and strokes is None)
                if self.bake_edits and not default and mode not in modes.LAYER.values():
                    generated = self.render.blend(layer,key)
                    mode = "MIX"
                elif adjusted_fill:
                    # A linked, constant fill stays editable when the local HSL
                    # operation must be evaluated for this project version.
                    generated = None
                else:
                    generated = self.render.generated(layer,key)
                pixels = bitmap_values(layer,key,self.dx,paint,generated,
                                       strength if default else None,strokes)
                if pixels is not None:
                    vector = None
                    if (key=="color" and layer.fill_image and getattr(self.copy,"keep_vectors",False)
                            and "spp_vector_settings" in layer.fill_image):
                        from . import vector_write
                        if generated is None and strokes is None:
                            vector = vector_write.candidate(self.copy,layer,paint)
                        self.copy.vector_counts[int(vector is None)] += 1
                    if vector is not None:
                        sources.append(vector)
                    else:
                        url = self.copy.assets.add(pixels,high=key in ("normal","height"))
                        sources.append(self.factory.bitmap(flag,url))
                else:
                    value = color_links.color(layer) if adjusted_fill else plain(getattr(layer,key))
                    if key=="normal" and self.dx:
                        value[1] = 1.-value[1]
                    sources.append(self.factory.uniform(flag,value))
                self.dirty.add(flag)
                del pixels,generated
            if default:
                continue
            if mode!="MIX" or strength!=1. or key in {"height","normal"} and not layer.folder:
                blends.append(self.factory.blending(flag,strength,blend_mode(mode)))
        if layer.folder and sources:
            # A topmost fill captures only affected channels at full factor.
            # Hiding it reveals the live children underneath.
            children.append(self.factory.layer("Baked folder result",sources,blends=overrides))
            self.added += 1
            sources = []
        self.added += 1
        output = self.factory.layer(layer.name,sources,children=children,enabled=layer.visible,
                                    blends=blends,mask=mask,mask_enabled=layer.use_mask)
        if layer.geometry_rule:
            if self.other_tiles:
                raise CombinedRequired("A new mesh selection would also affect other UV tiles")
            if hasattr(self.copy,"mesh_names"):
                _,items = geometry_masks.parse(layer.geometry_rule)
                if not set(items).issubset(self.copy.mesh_names[self.uid]):
                    raise CombinedRequired("Selected meshes changed on "+layer.name)
            elif not geometry_masks.matches_source(layer):
                raise CombinedRequired("Choose mesh names from the original project for "+layer.name)
            geometry_masks.write(self.factory,output,layer)
        if self.other_tiles:
            self.factory.restrict_tiles(output,self.other_tiles)
        return output

    def branch(self,first,last,depth):
        if depth>32:
            raise CombinedRequired("Too many nested folders")
        layers = self.mat.spp_layers
        i = first
        items = []
        while i<last:
            layer = layers[i]
            if layer.depth!=depth:
                raise CombinedRequired("Invalid folder depth")
            end = folders.end(layers,i) if layer.folder else i+1
            if layer.source=="REBUILD":
                if self.rebuilt or depth:
                    raise CombinedRequired("Nested or repeated reconstruction")
                self.rebuilt = True
                if layer.visible:
                    if (layer.mask or layer.geometry or layer.opacity!=1. or layer.adjust or
                            detail.preview_mode(layer,verify=True)=="CUSTOM"):
                        raise CombinedRequired("Adjusted reconstruction or saved detail matching")
                    items.extend(reversed(self.branch(i+1,end,depth+1)))
                else:
                    items.extend(reversed(self.original))
            else:
                children = self.branch(i+1,end,depth+1) if layer.folder else None
                if layer.get("spp_origin") or layer.source=="RECOVERED":
                    rec = self.recovered(layer,children)
                elif layer.source=="OTHER":
                    raise CombinedRequired("Additional source stack on another set")
                else:
                    rec = self.new(layer,children)
                if rec is not None:
                    self.outputs[i] = rec
                    items.append(rec)
            i = end
        return items[::-1]

    def translate(self):
        result = self.branch(0,len(self.mat.spp_layers),0)
        color_write.write(self)
        if not self.rebuilt:
            result = self.original+result
        else:
            # Layer additions, deletions and reordering also change the result.
            before = [(depth,r["uid"]) for depth,r in project.walk(self.original)]
            after = [(depth,r["uid"]) for depth,r in project.walk(result) if str(r["uid"]) in self.rows]
            if before!=after:
                if self.other_tiles:
                    raise CombinedRequired("Moving source layers affects other UV tiles")
                self.mark_all()
        if self.original_inputs:
            keep = self.factory.layer("Before Blender • Edited sources",
                                      children=list(reversed(self.original_inputs)),enabled=False)
            result.insert(0,keep)
        return result


def export_set(context,copy,mat,combined,size,bake_edits=False,*,uid=None):
    tile = uv_tiles.location(mat) if uid is None else uv_tiles.ORIGIN
    uid = int(mat.spp_uid) if uid is None else uid
    stack = copy.stack(uid)["stack"]
    original = stack["items"]
    size = int(mat.spp_size) if size=="AUTO" else int(size)
    size = min(size,4096)
    split = uv_tiles.ATTR in mat and len(copy.sets[uid].get("uvTiles",()))>1
    if split:
        # Every tile was reconstructed from the initial stack. A preceding tile
        # may have added its own layers since then. Translate against the same
        # input each time, then merge additions at their actual stack positions.
        if not hasattr(copy,"tile_sources"):
            copy.tile_sources = {}
        base,seen = copy.tile_sources.setdefault(uid,(original,[]))
        stack["items"] = base
    else:
        base = original
    with spp_bake.Render(context,mat,size,ignore_solo=not combined) as render:
        stats = translate_set(copy,mat,combined,uid,stack,base,render,bake_edits,tile)
    if split:
        if seen and combined:
            result = stack["items"]
            if base:
                # Retain the original stack once. Other tiles still use it.
                copy.layers.restrict_tiles(original[0],seen+[tile])
            stack["items"] = original+[result[-1]]
        elif seen:
            stack["items"] = uv_tiles.merge(base,original,stack["items"])
        seen.append(tile)
    return stats


def translate_set(copy,mat,combined,uid,stack,original,render,bake_edits,tile=uv_tiles.ORIGIN):
    if combined:
        flags = copy.channels(uid).intersection(graph.CHANNELS)
        for layer in mat.spp_layers:
            if not layer.folder:
                flags.update(flag for key,_,flag,*_ in graph.CHANNEL_INFO if getattr(layer,"use_"+key))
        if not flags:
            raise ValueError("No supported Painter channels to bake")
        result = []
        other_tiles = copy.other_tiles(uid,tile)
        if original:
            previous = copy.layers.layer("Before Blender",children=original,enabled=bool(other_tiles))
            if other_tiles:
                copy.layers.restrict_tiles(previous,[tile])
            result.append(previous)
        sources = []
        added,modified = 1,0
    else:
        converter = Stack(copy,mat,render,bake_edits,uid,tile)
        result = converter.translate()
        flags = converter.dirty
        flags.update(getattr(copy,"base_flags",{}).get(uid,()))
        added,modified = converter.added,converter.modified
    if flags:
        copy.add_channels(uid,flags)
        for key,_,flag,*_ in graph.CHANNEL_INFO:
            if flag not in flags:
                continue
            values = render.channel(key)
            if key=="normal" and copy.normals==0:
                values[:,:,1] = 1.-values[:,:,1]
            copy.views.update(uid,flag,values,tile)
            if combined:
                pixels = adjust_bitmap(values,key,False)
                url = copy.assets.add(pixels,high=key in ("height","normal"))
                sources.append(copy.layers.bitmap(flag,url))
            del values
        if combined:
            output = copy.layers.layer("Blender appearance",sources)
            if other_tiles:
                copy.layers.restrict_tiles(output,other_tiles)
            result.append(output)
    stack["items"] = result
    held = 0 if combined else len(converter.original_inputs)
    return added,modified,len(flags),held,render.baked_blends
