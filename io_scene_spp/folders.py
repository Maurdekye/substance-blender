"""A flat, top-first layer list. A folder's children are the following deeper rows."""


def end(layers,i):
    j=i+1
    while j<len(layers) and layers[j].depth>layers[i].depth:
        j+=1
    return j


def previous(layers,i):
    j=i-1
    while j>=0 and layers[j].depth>layers[i].depth:
        j-=1
    if j>=0 and layers[j].depth==layers[i].depth:
        return j
    return None


def move(mat,action):
    layers=mat.spp_layers
    i=mat.spp_index
    stop=end(layers,i)
    depth=layers[i].depth
    prev=previous(layers,i)
    dest=i
    if action=="DELETE":
        # Deleting a folder ungroups children without discarding artwork.
        for k in range(i+1,stop):
            layers[k].depth-=1
        layers.remove(i)
        dest=max(0,min(i,len(layers)-1))
    elif action=="UP" and prev is not None:
        dest=prev
        for k in range(stop-i):
            layers.move(i+k,dest+k)
    elif action=="DOWN" and stop<len(layers) and layers[stop].depth==depth:
        new_end=end(layers,stop)
        dest=new_end-(stop-i)
        for _ in range(stop-i):
            layers.move(i,new_end-1)
    elif action=="INDENT":
        if prev is None or not layers[prev].folder:
            raise ValueError("Move the layer beneath a folder first")
        for k in range(i,stop):
            layers[k].depth+=1
    elif action=="OUTDENT":
        if not depth:
            raise ValueError("Already at the top level")
        parent=i-1
        while layers[parent].depth>=depth:
            parent-=1
        new_end=end(layers,parent)
        for k in range(i,stop):
            layers[k].depth-=1
        dest=new_end-(stop-i)
        for _ in range(stop-i):
            layers.move(i,new_end-1)
    mat.spp_index=dest


def visibility(layers):
    """Yield false for descendants of folded folders without changing shading."""
    hide_children_of=None
    for layer in layers:
        if hide_children_of is not None and layer.depth>hide_children_of:
            yield False
            continue
        hide_children_of=layer.depth if layer.folder and layer.folded else None
        yield True
