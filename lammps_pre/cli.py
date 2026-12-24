import sys

from lammpkeeper.prep import cli as _implementation

sys.modules[__name__] = _implementation
