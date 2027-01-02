bl_info = {
    "name": "Painter Project • Avatar Layers",
    "author": "Maurdekye Works",
    "version": (0, 29, 0),
    "blender": (5, 1, 0),
    "location": "File > Import > Substance Painter Project, Painter workspace and 3D View > Sidebar > Painter",
    "description": "Import .spp projects, rebuild layers, paint, mask, project decals and export maps",
    "category": "Import-Export",
}


def register():
    from . import activation
    activation.register(__package__,bl_info["version"])


def unregister():
    from . import ui
    ui.unregister()
