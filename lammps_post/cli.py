import sys

from lammpkeeper.post import cli as _implementation

sys.modules[__name__] = _implementation
