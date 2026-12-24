import sys

from lammpkeeper.domains.fe_oxidation import prep_writers as _implementation

sys.modules[__name__] = _implementation
