import sys

from lammpkeeper.post import analysis as _implementation

sys.modules[__name__] = _implementation
