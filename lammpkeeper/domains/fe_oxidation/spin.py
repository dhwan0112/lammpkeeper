import numpy as np
from lammpkeeper.common.mapping import label_to_type

from lammpkeeper.analysis.validation import (
    _dt_param,
)


def analyze_spin_evolution(frames, col_idx, dt_fs=1.0):
    dt_fs = _dt_param(dt_fs, 'Spin evolution')
    ti = col_idx['type']
    ace = label_to_type('ace')

    time, n_up, n_down, n_o = [], [], [], []
    for fr in frames:
        atoms = fr['atoms']
        types = atoms[:, ti].astype(int)
        time.append(fr['timestep'] * dt_fs / 1000)
        n_up.append(int(np.sum(types == ace['Fe_up'])))
        n_down.append(int(np.sum(types == ace['Fe_down'])))
        n_o.append(int(np.sum(types == ace['O'])))

    n_up = np.array(n_up)
    n_down = np.array(n_down)
    n_o = np.array(n_o)
    total_fe = n_up + n_down
    total_atoms = total_fe + n_o
    up_frac = np.divide(
        n_up, total_fe, where=total_fe > 0, out=np.zeros_like(n_up, dtype=float)
    )
    down_frac = np.divide(
        n_down, total_fe, where=total_fe > 0, out=np.zeros_like(n_down, dtype=float)
    )
    o_frac = np.divide(
        n_o, total_atoms, where=total_atoms > 0, out=np.zeros_like(n_o, dtype=float)
    )

    return {
        'time': np.array(time),
        'n_up': n_up,
        'n_down': n_down,
        'n_o': n_o,
        'total_fe': total_fe,
        'total_atoms': total_atoms,
        'up_fraction': up_frac,
        'down_fraction': down_frac,
        'o_fraction': o_frac,
    }
