"""Build one reusable border map from all UV islands sharing an exported material."""
import numpy as np
from . import projection


def coverage(scene,material,size):
    result=np.zeros((size,size),bool)
    seen=set()
    for obj in scene.objects:
        if obj.type!="MESH":
            continue
        for slot,entry in enumerate(obj.material_slots):
            if entry.material!=material or (obj.data,slot) in seen:
                continue
            seen.add((obj.data,slot))
            if not obj.data.uv_layers.active:
                continue
            for tri in projection.geometry(obj.data,slot)[1]:
                for y,x,_ in projection.fragments(tri,size):
                    result[y,x]=True
    if not result.any():
        raise ValueError("No UV pixels for border padding. Check the active UV map or set padding to zero")
    return result


def border(covered,width):
    """Grow an eight-connected band. Each new pixel copies one interior texel.

    Axial neighbors win ties before diagonals. The sentinel frame keeps opposite
    sides of the tile separate. The returned pairs work on any channel count.
    """
    h,w=covered.shape
    stride=w+2
    owners=np.full((h+2,stride),-2,np.int32)
    inner=owners[1:-1,1:-1]
    inner[:]=-1
    inner[covered]=0
    edge=np.zeros_like(covered)
    for y in range(3):
        for x in range(3):
            if y!=1 or x!=1:
                edge|=owners[y:y+h,x:x+w]==-1
    edge&=covered
    front=np.flatnonzero(edge).astype(np.int32)
    del edge
    y,x=divmod(front,w)
    front=(y+1)*stride+x+1
    labels=owners.ravel()
    labels[front]=y*w+x
    result=[]
    for _ in range(width):
        if not front.size:
            break
        batch=[]
        for offset in (1,-1,stride,-stride,stride+1,stride-1,1-stride,-1-stride):
            target=front+offset
            target=target[labels[target]==-1]
            labels[target]=labels[target-offset]
            batch.append(target)
        front=np.concatenate(batch)
        y,x=divmod(front,stride)
        result.append(((y-1)*w+x-1,labels[front]))
    return result


def apply(data,mapping):
    w=data.shape[1]
    for dst,src in mapping:
        for i in range(0,len(dst),131072):
            section=slice(i,i+131072)
            data[divmod(dst[section],w)]=data[divmod(src[section],w)]
    return data
