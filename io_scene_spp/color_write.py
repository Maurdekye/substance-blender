"""Write shared solid fill references and retain recorded HSL filter settings."""

from . import project

CONTROLS = {"adjust","hue","saturation","value"}


def edit_filter(result,layer,base,now):
    if not layer.get("spp_color_filter"):
        return False
    if any(base[k]!=v for k,v in now.items() if k not in CONTROLS):
        return False
    from . import effects
    actions = list(project.direct_actions(result))
    for i,act in enumerate(actions):
        if str(act.get("uid"))!=layer["spp_color_filter"] or act["_class"]!="DataActionFilterProcedural":
            continue
        proc = act["procedural"]
        if effects.settings(proc)[0]!="hsl_perceptive":
            return False
        values = {"hue":layer.hue,"saturation":layer.saturation*.5,"luminosity":layer.value*.5}
        tweaks = list(proc["tweaks"])
        for j,tweak in enumerate(tweaks):
            key = tweak["identifier"]
            if key in values and isinstance(tweak.get("value"),float):
                tweaks[j] = dict(tweak,value=values.pop(key))
        if values:
            return False
        actions[i] = dict(act,enabled=layer.adjust,procedural=dict(proc,tweaks=tweaks))
        result["actions"] = dict(result["actions"],items=actions)
        return True
    return False


def anchor(factory,output):
    """Find or append a single anchor after a solid fill's local color effects."""
    from . import effects
    actions = list(project.direct_actions(output))
    source = inputs(output)
    if source is None or source[2]["_class"]!="DataSourceUniform":
        return
    found = None
    for act in actions:
        if not act.get("enabled",True) or not act.get("channelTypes",1)&1:
            continue
        kind = act["_class"]
        if kind=="DataActionAnchor":
            found = act["uid"]
        elif kind=="DataActionFilterProcedural":
            if effects.settings(act["procedural"])[0]!="hsl_perceptive":
                return
            found = None
        elif kind!="DataActionFill":
            return
    if found is None:
        node = factory.make("ActionAnchor",channelTypes=1,enabled=True,
                            label=output.get("label",""),selection=(0,0),tags=0)
        found = node["uid"]
        actions.append(node)
        output["actions"] = dict(output["actions"],items=actions)
    if 0<found<=0xffffffff:
        return found


def inputs(output):
    choices = [(i,j,s) for i,a in enumerate(project.direct_actions(output))
               if a["_class"]=="DataActionFill" and a.get("enabled",True)
               and a.get("channelTypes",0)&1 for j,s in enumerate(a["sources"])
               if s.get("channelTypes",0)&1]
    if len(choices)==1 and choices[0][2]["channelTypes"]==1:
        return choices[0]


def replace(output,i,j,value):
    actions = list(project.direct_actions(output))
    sources = list(actions[i]["sources"])
    sources[j] = value
    actions[i] = dict(actions[i],sources=sources)
    output["actions"] = dict(output["actions"],items=actions)


def write(stack):
    """Resolve after every output record has been allocated, including folders."""
    from .spp_bridge import CombinedRequired
    layers = stack.mat.spp_layers
    lookup = {layers[i].anchor_id:i for i in stack.outputs if layers[i].anchor_id}
    for i,record in stack.outputs.items():
        layer = layers[i]
        if not layer.color_link or not layer.use_color:
            continue
        root = lookup.get(layer.color_link)
        value = inputs(record)
        if value is None:
            raise CombinedRequired("The linked fill is not a single color source")
        ai,si,src = value
        if src["_class"]=="DataSourceBitmap":
            if stack.bake_edits:
                continue
            raise CombinedRequired("Use Bake edited layers for an adjusted color link")
        if root is None or root<=i:
            uid = None
        else:
            uid = anchor(stack.factory,stack.outputs[root])
        if uid is None:
            if not stack.bake_edits:
                raise CombinedRequired("Put the original solid fill below its color links")
            replace(record,ai,si,stack.factory.uniform(1,tuple(layer.color)))
            stack.dirty.add(1)
            continue
        if src["_class"]=="DataSourceReference":
            if tuple(src["reference"]["source"])==(uid,0):
                continue
            new = dict(src,reference=dict(src["reference"],source=(uid,0)))
        elif src["_class"]=="DataSourceUniform":
            new = stack.factory.color_reference(uid)
        else:
            raise CombinedRequired("Unsupported linked base color")
        replace(record,ai,si,new)
        stack.dirty.add(1)
