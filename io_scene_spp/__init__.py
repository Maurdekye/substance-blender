bl_info = {
    "name": "Painter Project • Avatar Layers",
    "author": "Maurdekye Works",
    "version": (0, 1, 0),
    "blender": (5, 1, 0),
    "location": "File > Import > Substance Painter Project and 3D View > Sidebar > Painter",
    "description": "Import saved .spp meshes and channels, paint and mask layers in Blender",
    "category": "Import-Export",
}

if __package__ and "bpy" not in globals():
    try:
        import bpy
    except ModuleNotFoundError:
        pass
    else:
        from .ui import register, unregister
