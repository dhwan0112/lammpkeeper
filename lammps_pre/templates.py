import sys

from lammpkeeper.domains.fe_oxidation import prep_templates as _implementation

sys.modules[__name__] = _implementation
