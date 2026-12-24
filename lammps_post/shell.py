import sys

from lammpkeeper.post import shell as _implementation

sys.modules[__name__] = _implementation
