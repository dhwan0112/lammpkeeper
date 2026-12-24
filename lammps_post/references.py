import sys

from lammpkeeper.post import references as _implementation

sys.modules[__name__] = _implementation
