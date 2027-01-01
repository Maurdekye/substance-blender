"""Keep add-on loader retries safe, including older incomplete registrations."""
import importlib
import sys

import bpy


def remove_handler(group, callback):
    handlers = getattr(bpy.app.handlers,group)
    while callback in handlers:
        handlers.remove(callback)


def drop_properties(ui):
    for host,keys in (
            (bpy.types.Scene,"smart_masks paint prior_brush clip output"),
            (bpy.types.Object,"bindings set_index show_sets"),
            (bpy.types.WindowManager,"asset_type finish_mode finish_category finish_search brush_search brush_category section keys region path particles"),
            (bpy.types.Text,"unassigned_index unassigned")):
        for name in keys.split():
            prop = "spp_"+name
            if hasattr(host,prop):
                delattr(host,prop)
    for prop in ui.PROPS:
        if hasattr(bpy.types.Material,prop):
            delattr(bpy.types.Material,prop)


def rollback(ui):
    """Remove only this package's registered callbacks and classes.

    A failed enable is still inside Blender's restricted data context.
    Normal shutdown also reads scenes and edits screens, so avoid it here.
    """
    if bpy.app.timers.is_registered(ui.deck.resume):
        bpy.app.timers.unregister(ui.deck.resume)
    menus = []
    if hasattr(ui,"spp_export"):
        menus.append((bpy.types.TOPBAR_MT_file_export,ui.spp_export.menu))
    for menu,callback in (*menus,(bpy.types.TOPBAR_MT_file_import,ui.menu),
                          (bpy.types.TOPBAR_MT_editor_menus,ui.deck.topbar),
                          (bpy.types.UI_MT_button_context_menu,ui.stack_tools.button_menu)):
        try:
            menu.remove(callback)
        except (ValueError,AttributeError):
            pass
    ui.interaction.pattern_edit.unregister()
    ui.interaction.unregister()
    ui.shortcuts.unregister()
    ui.thumbs.unregister()
    tool = ui.interaction.region_tool
    bpy.msgbus.clear_by_owner(tool._bus)
    for group,callback in (
            ("load_post",tool.subscribe),("load_pre",tool.restore_cursors),
            ("save_pre",tool.restore_cursors),("save_post",tool.sync_cursors),
            ("save_post_fail",tool.sync_cursors),("depsgraph_update_post",tool.mesh_changed),
            ("undo_post",tool.invalidate),("redo_post",tool.invalidate),
            ("load_pre",ui.stack_tools.clear_clipboard),("load_pre",ui.workspace.reset),
            ("load_post",ui.deck.resume),("save_pre",ui.pack_edits),
            ("undo_post",ui.targets.restore_session),("redo_post",ui.targets.restore_session)):
        remove_handler(group,callback)
    drop_properties(ui)
    for cls in reversed(ui.CLASSES):
        if cls.is_registered:
            bpy.utils.unregister_class(cls)


def retire(previous,package):
    """An older release could leave its submodules in memory on failed enable."""
    if previous.__package__!=package:
        raise RuntimeError("Unexpected Painter add-on module. Restart Blender and retry.")
    if any(getattr(c,"is_registered",False) for c in previous.CLASSES):
        # Identify the old failure point precisely. Never detach a working instance.
        if (previous.deck.resume not in bpy.app.handlers.load_post or
                previous.workspace.reset in bpy.app.handlers.load_pre or
                previous.CLASSES[0].__module__!=package+".smart_masks" or
                previous.CLASSES[0].__name__!="SPP_SmartMask"):
            raise RuntimeError("Another copy is registered. Disable it and restart Blender.")
        rollback(previous)
    root = sys.modules[package]
    # Blender removed the failed package itself, but the imports still refer to
    # its old code. Limit the refresh to direct children of this add-on.
    for name,mod in tuple(sys.modules.items()):
        prefix,_,leaf = name.rpartition(".")
        if prefix==package and name!=__name__:
            if getattr(root,leaf,None) is mod and hasattr(root,leaf):
                delattr(root,leaf)
            del sys.modules[name]
    importlib.invalidate_caches()


def register(package,version):
    previous = sys.modules.get(package+".ui")
    if previous and getattr(previous,"RELEASE",None)!=version:
        retire(previous,package)
    ui = importlib.import_module(package+".ui")
    if any(cls.is_registered for cls in ui.CLASSES):
        raise RuntimeError("An active Painter copy already exists. Disable the other copy first.")
    try:
        ui.register()
    except Exception:
        rollback(ui)
        raise
