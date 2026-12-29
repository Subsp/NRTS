"""Reference-plane observations. Never infer a pour from a layer name."""
from .knowledge import K
from .stackup import P

Q = K.PlaneProcess
R = Q.editorProfile


def zone_key(layer):
    return f'ee016a00{layer:08x}'
