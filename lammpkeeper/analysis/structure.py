import numpy as np


def analyze_structure(atoms_array, z_fixed=None, z_surface=None):
    if len(atoms_array) == 0:
        return None

    types = atoms_array[:, 1].astype(int)
    z = atoms_array[:, 4]

    result = {}
    for t in sorted(set(types)):
        t_mask = types == int(t)
        result[int(t)] = {
            'count': int(np.sum(t_mask)),
            'z_min': float(z[t_mask].min()) if np.any(t_mask) else 0,
            'z_max': float(z[t_mask].max()) if np.any(t_mask) else 0,
            'z_mean': float(z[t_mask].mean()) if np.any(t_mask) else 0,
        }

    return result
