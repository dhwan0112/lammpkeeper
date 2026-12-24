import sys

from lammpkeeper.post import display as _implementation

sys.modules[__name__] = _implementation
