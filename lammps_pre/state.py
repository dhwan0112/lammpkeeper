import sys

from lammpkeeper.domains.fe_oxidation import prep_state as _implementation

sys.modules[__name__] = _implementation
