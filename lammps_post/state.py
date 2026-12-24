import sys

from lammpkeeper.post import state as _implementation

sys.modules[__name__] = _implementation
