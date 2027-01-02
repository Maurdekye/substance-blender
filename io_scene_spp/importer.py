import json
import struct
from pathlib import Path
import bpy
import numpy as np

from . import graph, replay, library, effects, mesh_maps, tips, sets, inks, topology, model_binding, uv_tiles
from .project import load, open_project, walk, describe, direct_actions
from .textures import CHANNELS, header, pixels


def geometry_data(title, parts, materials, report, polygons=False):
    loops,starts,groups,part_ids,removed=topology.layout(parts,polygons)
    if removed:
        report.write(f"\n{title}: omitted {removed} identical duplicate triangles for Blender.")
    mesh = bpy.data.meshes.new(title)
    mesh["spp_part_names"] = json.dumps([p.name for p in parts],separators=(",",":"))
    for material in materials:
        mesh.materials.append(material)
    coords = np.concatenate([part.vertices for part in parts])
    # Convert Y up to Blender Z up with a proper rotation.
    coords = coords[:,(0,2,1)].copy()
    coords[:,1] *= -1
    mesh.vertices.add(len(coords))
    mesh.vertices.foreach_set("co",coords.ravel())
    mesh.loops.add(len(loops))
    mesh.loops.foreach_set("vertex_index",loops)
    mesh.polygons.add(len(starts))
    mesh.polygons.foreach_set("loop_start",starts)
    slots=np.asarray([p.material if materials else 0 for p in parts],np.int32)
    indices = slots[part_ids-1]
    mesh.polygons.foreach_set("material_index",indices)
    topology.write(mesh,topology.POLYGON,groups)
    topology.write(mesh,topology.PART,part_ids)
    if polygons:
        report.write(f"\n{title}: rebuilt {len(starts)} polygon(s) from recorded triangle groups.")
    mesh.update(calc_edges=True)
    for i in range(max(len(p.uv_sets) for p in parts)):
        uv = np.concatenate([p.uv_sets[i] if i<len(p.uv_sets) else
                             np.zeros((len(p.vertices),2),np.float32) for p in parts])
        layer = mesh.uv_layers.new(name="UVMap" if not i else f"UVMap.{i:03d}")
        layer.uv.foreach_set("vector",uv[loops].ravel())
    if mesh.uv_layers:
        mesh.uv_layers.active_index = 0
        mesh.uv_layers[0].active_render = True
    model_binding.color_attributes(mesh,parts)
    if mesh.validate(verbose=False):
        raise ValueError("Embedded mesh failed validation")
    if materials and all(p.normals is not None for p in parts):
        normals = np.concatenate([p.normals for p in parts])[:,(0,2,1)].copy()
        normals[:,1] *= -1
        mesh.polygons.foreach_set("use_smooth",np.ones(len(starts),dtype=np.bool_))
        mesh.normals_split_custom_set_from_vertices(normals.tolist())
    mesh.update()
    return mesh,indices


def new_mesh(context, title, parts, materials, report, polygons=False):
    mesh,indices=geometry_data(title,parts,materials,report,polygons)
    obj=bpy.data.objects.new(title,mesh)
    context.collection.objects.link(obj)
    obj.active_material_index = max(range(len(materials)), key=lambda i: (
        bool(graph.get_image(materials[i],1)), np.count_nonzero(indices==i)))
    return obj


def source_rows(mat, data, bitmaps, directx=False, tile=uv_tiles.ORIGIN):
    from . import color_links, geometry_masks
    for stack in data["stacks"]:
        for depth, source in walk(stack["stack"]["items"]):
            row = mat.spp_source.add()
            row.name = describe(source)
            bitmaps.collect(row,source)
            row.depth = depth
            row.folder = "subStack" in source
            if row.folder and source.get("GUIcollapsedState"):
                row["collapsed"] = True
            row.enabled = source.get("enabled",True)
            geometry_masks.record(row,source)
            color_links.capture(row,source)
            if (len(data.get("uvTiles",()))>1 and source.get("enabledGeometryMask")
                    and source.get("geometryMaskType")==0):
                excluded = any(tuple(t["value"])==tile for t in source.get("enabledUVTileList",()))
                if excluded==source.get("enabledUVTileDefault",True):
                    row.enabled = False
                    row["outside_origin"] = True
            if "uid" in source:
                row["source_uid"] = str(source["uid"])
            row.masked = bool(source.get("maskActions"))
            row.mask_enabled = source.get("maskEnabled",True)
            row.has_effect = any(a["_class"].startswith("DataActionFilter") or
                                 any(s["_class"]=="DataSourceProcedural" for s in a.get("sources",[]))
                                 for stack_name in ("actions",)
                                 for a in replay.actions(source.get(stack_name)))
            for blend in source.get("perChannelBlending",[]):
                for key,_,flag,*_ in graph.CHANNEL_INFO:
                    if blend["channelTypes"] & flag:
                        row["strength_"+key]=blend["opacity"]
                        row["blend_"+key]=int(blend.get("blendingMode",25))
            row.initial = bool(source.get("maskInitial",0))
            boundaries=[]
            row.paint_ops = replay.recipe(source.get("actions"),False,boundaries)
            if boundaries:
                row.paint_breaks=json.dumps(boundaries,separators=(",",":"))
            if row.paint_ops:
                seen=set()
                for command in json.loads(row.paint_ops):
                    rgb=command[1]
                    if rgb and inks.in_color(command) and tuple(rgb) not in seen:
                        seen.add(tuple(rgb))
                        row.swatches.add().color=rgb[:3]
                        if len(seen)>=24:
                            break
            effects.record_mask(row,source.get("maskActions"))
            row.tip_settings=tips.presets(row)
            row.blank = (not row.folder and isinstance(source.get("actions"),dict)
                         and not any(replay.actions(source.get("actions"))))
            # Retain solid fill settings for a reusable editable layer.
            for action in direct_actions(source):
                if not action.get("enabled",True):
                    continue
                if action["_class"]=="DataActionFilterProcedural":
                    name,values=effects.settings(action.get("procedural") or {})
                    if name=="baked_lighting_environment" and action.get("channelTypes",0) & 1:
                        row["environment"]=[float(values.get(k,default)) for k,default in
                                            (("horizontal_rotation",0),("vertical_rotation",0),
                                             ("exposure",0),("ambient_occlusion_intensity",1))]
                    if name=="blur" and action.get("channelTypes",0) & 2:
                        row["height_blur"]=float(values.get("intensity",1))/256.
                    if name=="hsl_perceptive":
                        row["hsv"]=[values.get("hue",.5),2*values.get("saturation",.5),
                                    2*values.get("luminosity",.5)]
                    continue
                if action["_class"]!="DataActionFill":
                    continue
                for value in action["sources"]:
                    if value["_class"]=="DataSourceProcedural":
                        effects.fill_values(row,value,action["channelTypes"])
                        from . import surface
                        name,values=effects.settings(value["procedural"])
                        surface.record(row,action,value,name,values)
                        if value["channelTypes"] & action["channelTypes"] & 2:
                            generator=effects.height_generator(action,value)
                            if generator:
                                row.height_pattern=json.dumps(generator)
                    if value["_class"]!="DataSourceUniform":
                        continue
                    for key,_,flag,default,_ in graph.CHANNEL_INFO:
                        if value["channelTypes"]==flag and action["channelTypes"] & flag:
                            data_value = list(value["color"]) if isinstance(default,tuple) else value["color"][0]
                            if key=="normal" and directx:
                                data_value[1] = 1.-data_value[1]
                            row[key] = data_value
                            row.fill = True
    color_links.resolve_rows(mat.spp_source)
    if isinstance(mat,bpy.types.Material):
        from . import stored_channels
        stored_channels.mark(mat.spp_source,data)


def destinations(context, project, target):
    if target in {"NEW","PARTS"}:
        return {i:[] for i in range(len(project.materials))}
    obj=context.active_object
    if not obj or obj.type!="MESH" or not obj.data.uv_layers or not obj.material_slots:
        raise ValueError("Select an avatar mesh with UVs and existing material slots")
    found={}
    for i,m in enumerate(project.materials):
        names={m.name,project.sets[m.uid]["sceneMaterialName"]}
        slots=[s for s in obj.material_slots if s.material and s.material.name in names]
        if slots and project.cache.get(m.uid):
            found[i]=slots
    if not found:
        raise ValueError("No exact slot names with saved images. Import as a new mesh to inspect names.")
    if len({slot.as_pointer() for slots in found.values() for slot in slots})!=sum(map(len,found.values())):
        raise ValueError("Ambiguous material names")
    return found


def extra_inputs(archive,mat,caches,cap,budget,report):
    """Keep auxiliary cached channels as read-only starting points for template outputs."""
    from . import output_maps, output_template as spec
    cap = min(2048,cap)
    for flag,addr in caches.items():
        if flag in CHANNELS or flag<=0 or flag&(flag-1):
            continue
        code = flag.bit_length()-1
        key = spec.INPUTS.get(code,"input_"+str(code))
        if key not in spec.EXTRA:
            continue
        name = spec.Channel(key).label
        try:
            data = archive.dataset(addr)
            meta,_ = header(data)
            cost = min(meta["width"],cap)*min(meta["height"],cap)
            if budget+cost>24_000_000:
                raise ValueError("Extra channel memory limit reached")
            image = graph.convert(mat.spp_set+" • "+name,flag,pixels(data),cap,False)
            output_maps.set_input(mat,key,image)
            budget += cost
            report.write(f"\nExtra export input • {name} on {mat.spp_set}")
        except (ValueError,KeyError,IndexError,TypeError,RuntimeError,struct.error) as exc:
            report.write(f"\nSkipped extra export input • {name} on {mat.spp_set}. {str(exc)[:90]}")
    return budget


def apply(context, path, cap, target, normals, inputs=True, maps=0, unassigned=True, polygons=False, restore=False, separate_tiles=False):
    with open_project(path) as archive:
        project = load(archive)
        dest = destinations(context,project,target)
        title = Path(path).stem
        directx = (project.normal==0 if normals=="AUTO" else normals=="DX")
        wm = context.window_manager
        if separate_tiles and target!="NEW":
            raise ValueError("Choose New mesh to separate UV tiles")
        plan = uv_tiles.layout(project,dest,separate_tiles)
        tables = {}
        wm.progress_begin(0,len(plan))
        created = []
        changed = []
        missing = []
        count = 0
        owners = [bpy.data.objects,bpy.data.meshes,bpy.data.materials,bpy.data.images,bpy.data.texts]
        before = [set(kind) for kind in owners]
        try:
            report = bpy.data.texts.new("SPP • "+title)
            report["spp_file"] = str(Path(path).resolve())
            report["spp_document"] = project.fingerprint
            report.write(project.report())
            report.write(f"\n\nImport cap {cap} px. Treated source normals as "+
                         ("DirectX." if directx else "OpenGL."))
            bitmaps=library.Library(archive,cap,report,inputs)
            budget=0
            map_pixels=0
            extra_pixels=0
            for step,(index,slots,tile,caches) in enumerate(plan):
                wm.progress_update(step)
                source=project.materials[index]
                data=project.sets[source.uid]
                name=data["sceneMaterialName"] or source.name
                base_name=name
                split=separate_tiles and (len(data.get("uvTiles",()))>1 or tile!=uv_tiles.ORIGIN)
                if split:
                    tables.setdefault(index,{})[tile]=step
                    name=f"{name} • {uv_tiles.number(tile)}"
                mat=bpy.data.materials.new(name)
                if split:
                    mat[uv_tiles.ATTR]=list(tile)
                    mat["spp_set_base"]=base_name
                    td=next(t for t in data["uvTiles"] if tuple(t["indices"])==tile)
                    mat["spp_tile_label"]=(td.get("label") or td.get("description") or "")[:120]
                created.append(mat)
                mat.spp_report=report
                mat.spp_set=name
                mat.spp_uid=str(source.uid)
                mat["spp_tile_count"] = len(data.get("uvTiles",()))
                source_rows(mat,data,bitmaps,directx,tile)
                mat["spp_dx"]=directx
                parts=[p for p in project.surfaces if p.material==index]
                mat["spp_part_names"] = json.dumps(list(dict.fromkeys(p.name for p in parts)),separators=(",",":"))
                if split:
                    parts=uv_tiles.recording(parts,tile)
                if parts and (target in {"MATCH","PARTS"} or polygons):
                    # Preserve names and UVs even when the active object is only one part.
                    mat.spp_recording=geometry_data("Recorded • "+name,parts,[],report)[0]
                if maps and tile==uv_tiles.ORIGIN and "resources" in archive.group(archive.root):
                    map_size=min(cap or 4096,4096) if maps==-1 else maps
                    slots_needed = 1 if maps==-1 else len(mesh_maps.NAMES)
                    if map_pixels+slots_needed*map_size*map_size<=128_000_000:
                        resources=archive.group(archive.group(archive.root)["resources"])
                        map_count=mesh_maps.unpack(archive,resources,data,mat,map_size,directx,only_ids=maps==-1)
                        map_pixels+=map_size*map_size*map_count
                    else:
                        report.write(f"\nMesh map memory limit on {name}. Use Read Mesh Maps on that set.")
                extra_pixels = extra_inputs(archive,mat,caches,cap,extra_pixels,report)
                textures={}
                for flag,addr in caches.items():
                    if flag not in CHANNELS:
                        continue
                    blob=archive.dataset(addr)
                    meta,_=header(blob)
                    budget+=min(meta["width"],cap)*min(meta["height"],cap)
                    if budget>600_000_000:
                        raise ValueError("Large texture set. Choose a smaller import size.")
                    tex=graph.convert(name+" • "+CHANNELS[flag],flag,pixels(blob),cap,directx,
                                      format_id=meta["internalFormat"])
                    textures[flag]=tex
                    count+=1
                if not textures:
                    missing.append(name)
                mat["spp_shader_defaults"] = True
                graph.initialize(mat,textures,source.diffuse)
                if 1 in textures:
                    mat.spp_size=str(min(4096,max(256,2**(max(textures[1].size).bit_length()-1))))
            if unassigned:
                in_scene={source.uid for source in project.materials}
                for uid,data in project.sets.items():
                    if uid in in_scene:
                        continue
                    spare=report.spp_unassigned.add()
                    spare.name=data["sceneMaterialName"] or "Unassigned"
                    spare.uid=str(uid)
                    try:
                        source_rows(spare,data,bitmaps,directx)
                        report.write(f"\nUnassigned set • {spare.name} • {len(spare.spp_source)} rows")
                    except (KeyError,IndexError,ValueError,TypeError,RuntimeError) as exc:
                        report.write(f"\nUnassigned set {spare.name} incomplete. {str(exc)[:130]}")
            bitmaps.finish()
            if target in {"NEW","PARTS"}:
                model_binding.begin(report,project,restore)
                if target=="PARTS":
                    original = {id(s):i for i,s in enumerate(project.surfaces)}
                    by_name={}
                    for part in project.surfaces:
                        by_name.setdefault(part.name or title,[]).append(part)
                    objects=[]
                    for name,parts in by_name.items():
                        used=sorted({p.material for p in parts})
                        remap={value:i for i,value in enumerate(used)}
                        for p in parts:
                            p.material=remap[p.material]
                        obj = new_mesh(context,name,parts,[created[i] for i in used],report,polygons)
                        model_binding.attach(report,project,obj,[original[id(p)] for p in parts])
                        objects.append(obj)
                else:
                    objects=[new_mesh(context,title,project.surfaces,created,report,polygons)]
                    if tables:
                        uv_tiles.localize(objects[0].data,tables)
                        report.write(f"\nSeparate UV tiles • {len(plan)-len(dest)} extra slots. UVs are local to each tile.")
                    model_binding.attach(report,project,objects[0],list(range(len(project.surfaces))))
                obj=max(objects,key=lambda item:len(item.data.polygons))
                for old in context.selected_objects:
                    old.select_set(False)
                context.view_layer.objects.active=obj
                obj.select_set(True)
            else:
                obj=context.active_object
                for mat,slots in zip(created,dest.values()):
                    for slot in slots:
                        changed.append((slot,slot.link,slot.material))
                        slot.link='OBJECT'
                        slot.material=mat
                obj.active_material_index=next(i for i,s in enumerate(obj.material_slots)
                                               if s.material in created)
            for current in (objects if target in {"NEW","PARTS"} else [obj]):
                unusable=sets.uv_audit(current)
                if unusable and target in {"NEW","PARTS"}:
                    from . import uv_repair
                    unusable = uv_repair.recover(current,unusable,report)
                for index in sorted(unusable):
                    if index < len(current.material_slots):
                        report.write("\nNo usable UV area on " + current.name + " • " +
                                     current.material_slots[index].name + ". Check the active UV map.")
            return obj,len(created),count,missing
        except Exception:
            for slot,link,old in reversed(changed):
                slot.material=old
                slot.link=link
            for kind,known in zip(owners,before):
                for item in set(kind)-known:
                    kind.remove(item,do_unlink=True)
            raise
        finally:
            wm.progress_end()
