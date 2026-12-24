import sys

from lammpkeeper.prep import shell as _implementation

sys.modules[__name__] = _implementation
