"""Shelf swatches and a native Blender fallback for a particle preset."""
from functools import lru_cache
import json

import numpy as np

from . import particle_styles as styles, particle_sim as sim, particle_render, path_surface


def card(spec,side=192):
    """Generate an actual mark on a square vertical mesh at a readable scale."""
    key = json.dumps(styles.settings(**spec),sort_keys=True)
    return _card(key,side) if side<=256 else swatch(key,side)


@lru_cache(maxsize=60)
def _card(key,side):
    return swatch(key,side)


def swatch(key,side):
    cfg = json.loads(key)
    kind = cfg["kind"]
    coords = [(0,0,0),(1,0,0),(1,0,1),(0,0,1)]
    faces = np.array(((0,1,2),(0,2,3)))
    uv = np.asarray(coords)[:,(0,2)][faces]
    surface = path_surface.Surface(coords,faces,uv,(0,1),np.eye(4))
    domain = sim.Domain(surface)
    drift = np.array([cfg["wind_x"],-cfg["gravity"]])
    offset = np.clip(drift*.25,-.22,.22)
    if kind in {"SPARK","SPLAT"}:
        offset *= .18
    ratio = .50 if kind in {"SCROLL","VINE"} else 1.46 if kind=="SPLAT" else 1.05
    reach = cfg["spread"]+cfg["travel"]*ratio+cfg["width"]*1.25
    zoom = min(4.,(.39+np.linalg.norm(offset)*.64)/reach)
    cfg["width"] = max(cfg["width"],1.4/(side*zoom))
    marks = sim.Simulation(domain,cfg,zoom,39072).launch(surface.uv_point(.5-offset))
    coverage = particle_render.cpu(domain,marks,side,cfg["softness"])
    coverage.flags.writeable = False
    return coverage


def preview(kind):
    pixels = card(styles.settings(kind),144)
    alpha = np.sqrt(pixels)[:,:,None]
    return np.concatenate((alpha*np.array([.96,.91,.83]),alpha),axis=2).astype("f")


def local(brush):
    data = brush.get("spp_particles") if brush else None
    if isinstance(data,str) and 0<len(data)<4096:
        try:
            values = json.loads(data)
            if isinstance(values,dict):
                return styles.settings(**values)
        except (ValueError,RecursionError,TypeError,OverflowError):
            pass
    raise ValueError("Import this particle preset again to restore its settings")
