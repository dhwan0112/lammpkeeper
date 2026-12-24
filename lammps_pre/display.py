import sys

from lammpkeeper.prep import display as _implementation

sys.modules[__name__] = _implementation
