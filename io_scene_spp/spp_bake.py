"""Evaluate only the channels that need a materialized source or cache."""
from contextlib import ExitStack

from . import exporter, surface


class Render(ExitStack):
    """Reuse one private bake scene for inputs and final maps, allocated on demand."""

    def __init__(self,context,material,size,*,ignore_solo=True):
        super().__init__()
        self.context = context
        self.material = material
        self.ignore_solo = ignore_solo
        self.size = size
        self.read = None
        self.baked_blends = 0
        self.indices = {layer.as_pointer():i for i,layer in enumerate(material.spp_layers)}

    def channel(self,key,**options):
        if self.read is None:
            self.read = self.enter_context(exporter.baker(
                self.context,self.material,self.size,ignore_solo=self.ignore_solo))
        return self.read(key,**options)

    def contributes(self,layer,key):
        index = self.indices[layer.as_pointer()]
        return bool(self.material.node_tree.nodes.get(f"SPP {index} {key}"))

    def blend(self,layer,key):
        self.baked_blends += 1
        return self.channel(key,blended=self.indices[layer.as_pointer()])

    def generated(self,layer,key):
        """Get the unmasked layer input before opacity or blending, in file color space."""
        index = self.indices[layer.as_pointer()]
        if key=="color" and layer.adjust:
            return self.channel(key,adjusted=index)
        if surface.generated(layer,key):
            return self.channel(key,surface=index)
        return None
