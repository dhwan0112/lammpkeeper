import sys

from lammpkeeper.post import parsers as _implementation

sys.modules[__name__] = _implementation
