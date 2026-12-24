from lammpkeeper.common.legacy import deprecate_package

deprecate_package(
    __name__,
    'lammpkeeper.prep',
    {
        'VERSION': 'lammpkeeper',
        'A_FE_BCC': 'lammpkeeper.domains.fe_oxidation.constants',
        'O2_BOND_LENGTH': 'lammpkeeper.domains.fe_oxidation.constants',
        'MASS_FE': 'lammpkeeper.domains.fe_oxidation.constants',
        'MASS_O': 'lammpkeeper.domains.fe_oxidation.constants',
    },
)
