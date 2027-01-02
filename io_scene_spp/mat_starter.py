"""Original layered materials for avatar clothing, hardware and props."""
from . import finishes, mask_presets, mat_recipe


def row(label,**kw):
    item = dict(name=label,depth=1,folder=False,enabled=True,mask_on=True,blend={},mask=None,
                values={},fields=[],detail=None,adjust=None,note="")
    item.update(kw)
    return item


def coat(name,mask,color,amount,rough,height=None,metal=None):
    values = dict(color=finishes.linear(color),rough=rough)
    if height is not None:
        values["height"] = height
    if metal is not None:
        values["metal"] = metal
    return row(name,mask=mask_presets.STOCK[mask],values=values,
               blend={k:["ADD" if k=="height" else "MIX",amount] for k in values})


def stack(name,kind,base,accent,density,*layers):
    spec = finishes.FINISHES[kind]
    values = dict(color=finishes.linear(base),rough=spec.rough,metal=spec.metallic)
    detail = dict(kind=kind,flags=1|2|128|4194304|8388608,
                  accent=finishes.linear(accent),scale=(density,density),offset=(0.,0.),rotation=0.,
                  amplitude=spec.range,variation=spec.variation,spread=spec.spread,
                  normal=.46,ao=.24,dyes=list(map(finishes.linear,finishes.PRINTS.get(kind,()))))
    return mat_recipe.validate([row(name,folder=True,depth=0),*layers,
                                row(spec.label,values=values,detail=detail)])


STOCK = {
    "INDIGO":stack("Faded indigo","DENIM","183049","416a83",.89,
        coat("Ochre thread","DOUBLE","e7a750",.94,.66,.14),
        coat("Rubbed seams","WEAR","ded9b7",.49,.84,-.04),
        coat("Washed panels","STONEWASH","7197a7",.76,.79)),
    "TIDAL":stack("Sea glass","CANVAS","15505a","347d79",.95,
        coat("Pale thread","STITCH","f2dfbc",.92,.53,.12),
        coat("Chambray","FOLDS","123d48",.31,.68,-.03),
        coat("Faded dye","BLEACH","69bab3",.44,.72)),
    "SHERPA":stack("Winter wool","WOOL","ded2bb","faf2dc",.83,
        coat("Pilling","LINT","fff9f2",.85,.94,.2),
        coat("Burgundy seam","PIPING","6f213c",.92,.63,.06),
        coat("Soft creases","FOLDS","b69d85",.34,.91)),
    "LACQUER":stack("Chipped enamel","METAL","b1372c","e67b48",.67,
        coat("Exposed steel","RUB","d5c9ac",.92,.26,-.11,.96),
        coat("Scratches","SCRAPE","fca869",.53,.38,-.1,.69),
        coat("Red enamel","SUNLIGHT","e34e30",.74,.24,None,.14)),
    "VIOLET":stack("Plum velvet","SUEDE","381939","722c5c",1.,
        coat("Pile highlights","VELOUR","eca2bd",.63,.97,.034),
        coat("Fine fibers","LINT","e399b5",.44,.84,.05),
        coat("Fold shading","FOLDS","170e20",.66,.79,-.054)),
    "SAFARI":stack("Trail print","WOODLAND","2e352b","aa956e",1.4,
        coat("Seam thread","STITCH","dabb79",.8,.68,.12),
        coat("Ground stains","MUD","763c26",.5,.85,.045),
        coat("Sun fade","SUN","cdb77c",.19,.66)),
    "CHECK":stack("Red flannel","WOOL","962925","bf4332",.81,
        coat("Loose fibers","LINT","fae8c3",.24,.77,.12),
        coat("Tartan","PLAID","171d2b",.93,.89),
        coat("Warm wash","SUN","fd693c",.19,.8)),
    "MOTO":stack("Road leather","HIDE","241c18","713216",.94,
        coat("Topstitch","DOUBLE","f5b565",.89,.51,.17),
        coat("Worn edges","RUB","bd7d3e",.87,.65,-.044),
        coat("Scuffs","SCRAPE","965838",.54,.63,-.13)),
    "NIGHT":stack("Night run","DIGITAL","131b2d","3b6471",1.32,
        coat("Reflective stripe","STRIPE","b7f4da",.95,.19,.035,.72),
        coat("Blue dye","CLOUD","123148",.62,.6),
        coat("Wet specks","SPECKLE","151c29",.7,.11,.044)),
    "PEARL":stack("Pearl satin","SATIN","b4847c","fdcc9c",1.,
        coat("Gold flecks","FLECK","ffe4a0",.94,.19,.09,.87),
        coat("Soft folds","FOLDS","6d3234",.39,.31,-.07),
        coat("Warm light","SUNLIGHT","f2b59d",.56,.2)),
    "SCHOOL":stack("Argyle knit","RIB","395869","637e7d",.88,
        coat("Fuzz","KNIT","f7ecba",.17,.81,.035),
        coat("Woven diamonds","TARTAN","df8d51",.96,.71,.026),
        coat("Deep folds","FOLDS","283045",.61,.83,-.09)),
    "GLACIER":stack("Glacier shell","FLECK","1870a0","74dced",1.22,
        coat("Rain beads","RAIN","b9def2",.45,.09,.078),
        coat("Light piping","PIPING","91ded9",.84,.29,.095),
        coat("Blue fade","HEM","152b57",.71,.42)),
    "COPPER":stack("Aged copper","POLISH","bf7448","cf9466",1.,
        coat("Polished rims","POLISH","ffa578",.83,.23,.024,1.),
        coat("Verdigris","PATINA","488b75",.96,.75,.061,.12),
        coat("Oxidation","BLEACH","6a3526",.71,.53,.021,.48)),
    "GILT":stack("Antique gold","POLISH","e8b75c","faca67",.9,
        coat("Light scratches","SCRAPE","fae39d",.46,.29,-.12,.93),
        coat("Dark recesses","CREASES","542512",.86,.76,None,.49),
        coat("Tarnish","BLEACH","b5672d",.6,.53,-.01,.86)),
    "IRON":stack("Salted iron","OXIDE","552c20","c96125",.8,
        coat("Rim scratches","RUB","b6a88e",.97,.28,-.11,.9),
        coat("Salt crystals","SALT","efdab2",.53,.94,.09,.05),
        coat("Bare iron","CLOUD","565355",.83,.44,-.08,.92)),
    "BOOTS":stack("Trail sole","GRIP","222525","586269",.72,
        coat("Dried mud","MUD","875333",.9,.87,.19),
        coat("Mineral dust","DUST","aa8e6d",.55,.82,.035),
        coat("Worn tread","RUB","706760",.63,.42,-.04)),
    "BONE":stack("Veined ivory","MARBLE","ede2cd","70584d",1.2,
        coat("Golden flecks","FLECK","dfa34c",.79,.31,.069,.73),
        coat("Warm patina","PATINA","ac7360",.3,.51),
        coat("Smoky edge","RUB","695d50",.4,.63,-.05)),
    "CEDAR":stack("Worn cedar","TIMBER","58301c","db9851",1.,
        coat("Nicks","SCRAPE","f6bd79",.67,.8,-.11),
        coat("Pale edges","RUB","d79756",.68,.48),
        coat("Oil stains","CLOUD","3d1d12",.48,.3)),
}
