from lammpkeeper import VERSION as VERSION

_AMU_KG = 1.66053906660e-27
DENSITY_CONVERSION = (_AMU_KG * 1e3) / 1e-24

BAR_TO_GPA = 1e-4
ATM_TO_GPA = 1.01325e-4

from lammpkeeper.domains.fe_oxidation.constants import (
    NEAR_SURFACE_A as NEAR_SURFACE_A,
    O2_BOND_CUTOFF_A as O2_BOND_CUTOFF_A,
    Q_OXIDIZED_E as Q_OXIDIZED_E,
    SURFACE_OFFSET_A as SURFACE_OFFSET_A,
)

WONG_PALETTE = [
    '#000000',
    '#E69F00',
    '#56B4E9',
    '#009E73',
    '#F0E442',
    '#0072B2',
    '#D55E00',
    '#CC79A7',
]

CM_PER_INCH = 2.54
