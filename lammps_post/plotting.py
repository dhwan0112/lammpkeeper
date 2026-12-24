import sys

from lammpkeeper.post import plotting as _implementation

sys.modules[__name__] = _implementation
