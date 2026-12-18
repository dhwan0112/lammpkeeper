from lammpkeeper.analysis.molecules import analyze_pairs
from lammpkeeper.analysis.validation import _type_ids
from lammpkeeper.domains.fe_oxidation.constants import (
    O2_BOND_CUTOFF_A,
)


def detect_o2_dissociation(
    frames,
    col_idx,
    bond_cutoff=O2_BOND_CUTOFF_A,
    dt_fs=1.0,
    o_type=2,
    pbc=(True, True, False),
):
    oxygen = _type_ids(o_type, 'o_type')
    pairs = analyze_pairs(
        frames,
        col_idx,
        oxygen,
        oxygen,
        cutoff_A=bond_cutoff,
        dt_fs=dt_fs,
        pbc=pbc,
    )
    return {
        'time': pairs['time'],
        'n_o2': pairs['n_pairs'],
        'n_dissociated': pairs['n_unpaired'],
        'n_total_o': pairs['n_selected'],
        'frac_in_o2': pairs['frac_paired'],
        'frac_dissociated': pairs['frac_unpaired'],
    }
