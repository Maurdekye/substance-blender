"""Original periodic textures for local Blender materials. No external assets.

Red stores a height field, green roughness modulation, blue accent coverage.
Textures, normals and previews are deterministic for a given preset.
"""
from dataclasses import dataclass
import math

import numpy as np


@dataclass(frozen=True)
class Finish:
    label: str
    category: str
    color: str
    accent: str
    rough: float
    range: float
    variation: float
    spread: float
    metallic: float = 0.
    scale: float = 3.
    accent_mix: float = 1.


FINISHES = {
    "JERSEY": Finish("Jersey", "FABRIC", "ba5950", "e2a076", .7, .15, .2, .21, scale=4.),
    "WOOL": Finish("Herringbone", "FABRIC", "c2b499", "67594e", .82, .12, .26, .14, scale=2.),
    "DENIM": Finish("Denim", "FABRIC", "214364", "879fba", .72, .14, .31, .17, scale=5., accent_mix=.27),
    "CANVAS": Finish("Canvas", "FABRIC", "d9b97e", "b29a6b", .71, .11, .22, .19, scale=4.),
    "RIB": Finish("Rib knit", "FABRIC", "28534e", "93b0a3", .78, .23, .34, .15),
    "SATIN": Finish("Satin", "FABRIC", "83416f", "9c5a93", .25, .043, .12, .19, scale=5.),
    "HIDE": Finish("Leather", "SKIN", "69331f", "bb6738", .34, .05, .28, .21),
    "SUEDE": Finish("Suede", "SKIN", "976940", "bd906b", .8, .1, .22, .16),
    "RUBBER": Finish("Rubber", "TECH", "2b3037", "656978", .70, .045, .13, .14),
    "GRIP": Finish("Grip", "TECH", "c28830", "eebb62", .5, .12, .27, .28),
    "FLECK": Finish("Composite", "TECH", "373a3f", "c4a27e", .22, .018, .09, .17),
    "METAL": Finish("Brushed metal", "TECH", "c4c8cc", "d6c7a3", .28, .013, .09, .24, 1.),
    "POLISH": Finish("Polished metal", "TECH", "ddb76b", "fff3c9", .154, .008, .067, .19, 1.),
    "OXIDE": Finish("Iron oxide", "TECH", "653222", "df8638", .72, .12, .42, .28, .04, 2.),
    "TIMBER": Finish("Walnut", "TECH", "784022", "cf925e", .49, .034, .25, .16, scale=1.),
    "MARBLE": Finish("Marble", "TECH", "e7e4de", "363440", .25, .012, .09, .07, scale=1.),
    "DIGITAL": Finish("Pixel camo", "FABRIC", "424945", "c8bc9e", .69, .15, .2, .19, scale=1.),
    "WOODLAND": Finish("Woodland", "FABRIC", "262322", "918464", .71, .16, .2, .22, scale=1.),
}
PRINTS = {
    "DIGITAL": ("686d58","8d907b"),
    "WOODLAND": ("5e4634","4d603b"),
}
SOURCE = {
    "fabric_cotton_jersey": "JERSEY", "fabric_wool_herringbone": "WOOL",
    "leather_skin": "HIDE", "leather_suede": "SUEDE",
    "metal_brushed": "METAL", "metal_polished": "POLISH",
    "plastic_composite": "FLECK", "plastic_grip": "GRIP", "rubber_raw": "RUBBER",
}


def linear(color):
    if isinstance(color, str):
        color = [int(color[i:i+2], 16) / 255 for i in (0, 2, 4)]
    return tuple(c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4 for c in color[:3])


def saturate(x):
    return np.clip(x, 0., 1.)


def smooth(x):
    x = saturate(x)
    return x * x * (3 - 2 * x)


def noise(rng, u, v, nx, ny=None):
    """Periodically interpolated values in the square [-1, 1]."""
    ny = ny or nx
    lattice = rng.random((ny, nx), dtype=np.float32) * 2 - 1
    x, y = u * nx, v * ny
    fx, fy = smooth(x % 1), smooth(y % 1)
    x0, y0 = np.floor(x).astype(np.int32) % nx, np.floor(y).astype(np.int32) % ny
    x1, y1 = (x0 + 1) % nx, (y0 + 1) % ny
    a = lattice[y0, x0] * (1 - fx) + lattice[y0, x1] * fx
    b = lattice[y1, x0] * (1 - fx) + lattice[y1, x1] * fx
    return a + (b - a) * fy


def cells(rng, x, y, divisions):
    """Return nearest site distance, boundary distance and stable cell random."""
    xy = rng.uniform(.12, .88, (divisions, divisions, 3)).astype(np.float32)
    x, y = x * divisions, y * divisions
    i, j = np.floor(x).astype(np.int32), np.floor(y).astype(np.int32)
    x, y = x % 1, y % 1
    near = second = np.full(x.shape, 10., np.float32)
    pick = np.zeros_like(near)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            pt = xy[(j + dy) % divisions, (i + dx) % divisions]
            q = (pt[:, :, 0] + dx - x) ** 2 + (pt[:, :, 1] + dy - y) ** 2
            pick = np.where(q < near, pt[:, :, 2], pick)
            second = np.minimum(second, np.maximum(near, q))
            near = np.minimum(near, q)
    return np.sqrt(near), np.sqrt(second) - np.sqrt(near), pick


def weave(kind, u, v, fine, lint):
    strands = {"WOOL": 96, "DENIM": 96, "CANVAS": 56, "SATIN": 100}[kind]
    x = u * strands + .15 * lint
    y = v * strands + .1 * fine
    i, j = np.floor(x), np.floor(y)
    if kind == "CANVAS":
        across = (i + j) % 2 == 0
    elif kind == "WOOL":
        direction = np.minimum(i % 24, 23 - (i % 24))
        across = (direction + j) % 4 < 2
    elif kind == "DENIM":
        across = (i - j) % 4 == 0
    else:
        across = (i + 2 * j) % 5 == 0
    tx, ty = x % 1 - .5, y % 1 - .5
    axis = np.where(across, tx, ty)
    edge = np.where(across, ty, tx)
    twist = np.sin(math.tau * (2 * edge + axis + .1 * fine))
    thread = np.sqrt(saturate(1 - 4 * edge ** 2)) * (1 - .55 * axis ** 2)
    bump = .09 + .8 * thread + .075 * twist + .072 * fine + .055 * lint
    if kind == "WOOL":
        bump = .1 + bump * .46
    accent = across.astype(np.float32) * (.55 + .45 * thread)
    if kind == "DENIM":
        accent *= smooth((.55 - np.abs(edge)) * 3) * (.86 + .14 * fine)
    rough = .5 + .46 * fine + .12 * lint + (.74 - thread) * .28
    return bump, rough, accent


def knit(kind, u, v, fine, lint):
    ribs = kind == "RIB"
    x = u * (24 if ribs else 36) + .04 * fine
    y = v * (34 if ribs else 42) + .08 * lint
    # Two legs of each loop converge at the foot of the next row.
    t = (y + .19 * np.cos(math.tau * x)) % 1
    spacing = .13 + .205 * smooth(t)
    a = np.abs(x % 1 - .5)
    thread = (a - spacing) / .205
    strand = np.sqrt(saturate(1 - thread ** 2))
    crown = np.sin(np.pi * t) ** .45
    twist = np.cos(math.tau * (t * 3 + thread * .81 + fine * .15))
    shape = strand * (.45 + .55 * crown) + .16 * crown + .08 * twist + .085 * fine
    accent = smooth((fine + lint - 1) * 3) * .26
    if ribs:
        rib = .5 + .5 * np.cos(math.pi * x)
        bump = .1 + .38 * shape + .43 * rib
        accent += .10 * rib * strand
    else:
        bump = .06 + .36 * shape + .045 * lint
    return bump, .8 + .15 * lint + .25 * fine - .13 * (strand - .5), accent


def texture(kind, size=512):
    """One seamless tile. Sampling at pixel centers avoids duplicated borders."""
    if kind not in FINISHES or not 16 <= size <= 2048:
        raise ValueError("Invalid material or tile size")
    axis = (np.arange(size, dtype=np.float32) + .5) / size
    return fields(kind, *np.meshgrid(axis, axis))


def fields(kind, u, v):
    rng = np.random.default_rng(1427 + sum(map(ord, kind)))
    fine = noise(rng, u, v, 287)
    lint = noise(rng, u, v, 43)
    wash = noise(rng, u, v, 8)
    if kind in {"JERSEY", "RIB"}:
        bump, rough, accent = knit(kind, u, v, fine, lint)
    elif kind in {"CANVAS", "WOOL", "SATIN", "DENIM"}:
        bump, rough, accent = weave(kind, u, v, fine, lint)
    elif kind == "HIDE":
        radius, gap, pick = cells(rng, u + .006 * lint, v + .008 * wash, 34)
        plate = smooth(gap * 5.3)
        crease = smooth((.09 - np.abs(wash)) * 13) * .11
        bump = .19 + plate * .47 + .18 * pick + .06 * fine - .11 * radius - crease
        rough = .31 + .35 * fine + .32 * (1 - plate) + .21 * pick
        accent = smooth((bump - .56) * 3.8) * .34
    elif kind == "SUEDE":
        nap = noise(rng, u + .039 * wash, v, 165, 43)
        bump = .47 + .16 * nap + .21 * fine + .075 * lint
        rough = .61 + .19 * nap + .38 * fine
        accent = saturate(.20 + .12 * wash + .22 * nap)
    elif kind == "GRIP":
        x, y = u * 32, v * 36
        dx = (x + .5 * (np.floor(y) % 2)) % 1 - .5
        dist = np.sqrt(dx ** 2 + ((y % 1 - .5) * .89) ** 2)
        spot = smooth((.415 - dist) * 9)
        bump = .15 + .66 * spot + .058 * fine
        rough = .72 - .39 * spot + .19 * fine
        accent = .26 * spot
    elif kind == "FLECK":
        radius, _, seed = cells(rng, u + .006 * wash, v + .004 * lint, 41)
        speck = smooth((seed * .28 - radius) * 26)
        bump = .47 + .11 * (speck - .5) + .08 * fine
        rough = .54 - .32 * speck + .21 * fine
        accent = speck * (seed > .56)
    elif kind == "RUBBER":
        bump = .5 + .085 * lint + .16 * fine + .04 * wash
        rough = .48 + .29 * lint + .27 * fine
        accent = smooth((fine - .59) * 4) * .14
    elif kind in PRINTS:
        bump, rough, _ = weave("CANVAS",u,v,fine,lint)
        if kind=="DIGITAL":
            a,b = np.floor(u*84)/84,np.floor(v*84)/84
            large = noise(rng,a,b,15,12)
            medium = noise(rng,a,b,36,29)
            dither = noise(rng,a,b,84)
            value = large+.61*medium+.51*dither
            accent = np.clip(np.floor(2+value*2.35),0,3)/3.
        else:
            a,b = u+.03*wash+.011*lint,v+.052*wash+.009*lint
            large = noise(rng,a,b,5,8)
            islands = noise(rng,a-.03*large,b+.08*large,12,16)
            streaks = noise(rng,a,b,9,25)
            value = large+.4*islands+.23*streaks
            accent = np.clip(np.floor(2.2+value*2.3),0,3)/3.
    elif kind == "TIMBER":
        # Bent bands with periodic anisotropic grain and fine dark pores.
        flow = noise(rng, u, v, 3, 11)
        axis = v + .031 * wash + .019 * flow
        fibers = noise(rng, u, axis, 13, 231)
        heart = smooth(.5+.5*np.cos((axis*13+.14*lint+.12*fibers)*math.tau))
        pores = smooth((.46 - fibers)*2.8)
        bump = .53 + .21 * fibers - .09 * heart + .07 * fine - .18 * pores
        rough = .41 + .12 * flow + .17 * fibers + .13 * pores
        accent = smooth(.28+.29*heart+.19*fibers+.19*flow+.1*wash)
    elif kind == "MARBLE":
        cloud = noise(rng, u, v, 4)
        rift = noise(rng, u+.065*cloud, v+.094*wash, 5, 2)
        filament = np.abs(rift + .26*wash+.086*lint+.013*fine)
        vein = smooth(1.-filament*21.) + .26*smooth(1.-filament*4.)
        bump = .5+.04*lint+.04*cloud-.12*vein+.02*fine
        rough = .43+.18*wash+.21*vein+.11*fine
        accent = smooth(.075+.85*vein+.12*cloud+.11*lint)
    elif kind == "OXIDE":
        rust = noise(rng, u+.032*wash, v+.043*wash, 21)
        crust = smooth(.55 + rust*.75 + .34*wash+.26*lint+.27*fine)
        pits = smooth(.55-.57*fine-.41*lint)
        bump = .28+.56*crust+.25*fine-.26*pits
        rough = .51+.23*lint+.23*pits+.24*fine
        accent = smooth(.25+.35*crust+.23*lint+.15*wash+.33*fine)
    elif kind == "POLISH":
        # A fine polished surface with sparse directional scuffs. Choosing
        # integer bases keeps the scratches seamless in both dimensions.
        wear = np.zeros_like(u)
        for a,b in ((1,0),(1,1),(2,-1),(1,3)):
            x,y = a*u+b*v,a*v-b*u
            scratches = noise(rng,x,y,10,115)
            wear = np.maximum(wear,smooth((scratches-.54)*5.))
        bump = .50+.08*fine+.065*lint+.031*wash-.23*wear
        rough = .38+.072*lint+.096*wash+.6*wear
        accent = .46*wear
    elif kind == "METAL":
        cut = noise(rng, u, v, 8, 365)
        mark = noise(rng, u, v, 3, 97)
        bump = .50 + .23 * cut + .08 * mark
        rough = .47 + .47 * cut + .16 * mark + .08 * fine
        accent = smooth((.8 - mark) * .49) * .1
    out = np.ones((*u.shape, 4), np.float32)
    out[:, :, 0], out[:, :, 1], out[:, :, 2] = map(saturate, (bump, rough, accent))
    return out


def normals(tile):
    """OpenGL tangent directions with wrapping across the UV tile."""
    h = tile[:, :, 0]
    n = np.ones_like(tile)
    for k in (0, 1):
        n[:, :, k] = (np.roll(h, 1, 1-k) - np.roll(h, -1, 1-k)) * .85
    n[:, :, :3] /= np.linalg.norm(n[:, :, :3], axis=2, keepdims=True)
    n[:, :, :3] = n[:, :, :3] * .5 + .5
    return n


def printed(band,inks):
    """Four editable dyes with linear interpolation at texture sample boundaries."""
    scale = saturate(band)*3
    k = np.minimum(scale.astype(np.int32),2)
    t = (scale-k).astype(np.float32)[:,:,None]
    colors = np.array(inks,np.float32)
    return colors[k]*(1-t)+colors[k+1]*t


def preview(kind, side=96, values=None, *, tile=None):
    """Analytic lit swatch for the material shelf. Memory independent of canvas size."""
    spec = FINISHES[kind]
    values = values or {}
    axis = ((np.arange(side, dtype=np.float32) + .5) / side - .5) * 2.12
    x, y = np.meshgrid(axis, axis)
    r = np.sqrt(x ** 2 + y ** 2)
    z = np.sqrt(saturate(1. - r ** 2))
    shrink = 1 - z * .22
    u, v = x * shrink * .096 + .5, y * shrink * .096 + .5
    if tile is None:
        tile = fields(kind, u, v)
    h, rough, accent = (tile[:, :, i] for i in range(3))
    tint, thread = np.asarray(values.get("color",linear(spec.color)), np.float32), np.asarray(values.get("accent",linear(spec.accent)), np.float32)
    accent *= spec.accent_mix
    if kind in PRINTS:
        albedo = printed(accent,(tint,*map(linear,PRINTS[kind]),thread))
    else:
        albedo = tint * (1 - accent[:, :, None]) + thread * accent[:, :, None]
    albedo *= (1 + 2 * spec.variation * (h - .5))[:, :, None]
    roughness = saturate(values.get("rough",spec.rough) + spec.spread * (rough - .5))
    dy, dx = np.gradient(h)
    power = min(2.1, spec.range * 15 + .45)
    n = np.stack((x - dx * z * power, y - dy * z * power, z), axis=2)
    n /= np.maximum(1e-6, np.linalg.norm(n, axis=2, keepdims=True))
    light = saturate(n @ np.asarray([-.55, .63, .55], np.float32))
    high = saturate(n @ np.asarray([-.32, .36, .875], np.float32))
    rim = saturate(n @ np.asarray([.9, .33, -.08], np.float32))
    lighting = .16 + .98 * light + .65 * rim ** 3 + .18 * z
    color = albedo * lighting[:, :, None]
    specular = high ** (10 + 92 * (1 - roughness) ** 2)
    color += ((.36 * (1 - roughness) ** 2 + .025 + values.get("metal",spec.metallic)) * specular)[:, :, None]
    color += (rim ** 12)[:, :, None] * np.asarray([.04, .073, .105], np.float32)
    alpha = smooth((1 - r) * side * .48 + .5)
    out = np.zeros_like(tile)
    out[:, :, :3] = saturate(color) ** (1. / 2.2) * alpha[:, :, None]
    out[:, :, 3] = alpha
    return out
