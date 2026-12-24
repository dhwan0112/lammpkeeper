from lammpkeeper.common.legacy import deprecate_package

deprecate_package(
    __name__,
    'lammpkeeper.post',
    {
        name: 'lammpkeeper.post'
        for name in (
            'VERSION',
            'DENSITY_CONVERSION',
            'BAR_TO_GPA',
            'ATM_TO_GPA',
            'NEAR_SURFACE_A',
            'O2_BOND_CUTOFF_A',
            'Q_OXIDIZED_E',
            'SURFACE_OFFSET_A',
            'WONG_PALETTE',
            'CM_PER_INCH',
            '_AMU_KG',
        )
    },
)
