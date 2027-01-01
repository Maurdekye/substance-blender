bl_info = {
    "name": "Painter Project • Avatar Layers",
    "author": "Maurdekye Works",
    "version": (0, 14, 0),
    "blender": (5, 1, 0),
    "location": "File > Import > Substance Painter Project, Painter workspace and 3D View > Sidebar > Painter",
    "description": "Import .spp projects, rebuild layers, paint, mask, project decals and export maps",
    "category": "Import-Export",
}

if __package__ and "bpy" not in globals():
    try:
        import bpy
    except ModuleNotFoundError:
        pass
    else:
        from .ui import register, unregister
