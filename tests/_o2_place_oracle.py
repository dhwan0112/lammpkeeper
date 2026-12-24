import numpy as np


def place_o2_oracle(slab_data, regions, state):
    n_mol = state.n_o2
    if not isinstance(n_mol, (int, np.integer)) or isinstance(n_mol, bool) or n_mol < 0:
        raise ValueError('O2 count must be a nonnegative integer')
    if not np.isfinite(state.vacuum) or state.vacuum <= 0:
        raise ValueError('vacuum must be finite and positive')
    if n_mol == 0:
        return np.zeros((0, 3))

    cell = slab_data['cell']
    Lx, Ly = cell[0][0], cell[1][1]
    z_lo = regions['z_wall_lower'] + 1.0
    z_hi = regions['z_wall_lower'] + state.vacuum - 2.0

    if z_hi <= z_lo:
        raise ValueError('vacuum too small for O2 placement')

    rng = np.random.default_rng(state.seed)
    bond = state.o2_bond
    min_sep = state.o2_separation
    if not np.isfinite(bond) or bond <= 0 or not np.isfinite(min_sep) or min_sep <= 0:
        raise ValueError('O2 bond length and separation must be finite and positive')

    centers = []
    max_trials = n_mol * 1000
    for _ in range(max_trials):
        if len(centers) >= n_mol:
            break
        c = np.array([rng.uniform(0, Lx), rng.uniform(0, Ly), rng.uniform(z_lo, z_hi)])
        ok = True
        for e in centers:
            dx = c - e
            dx[0] -= Lx * round(dx[0] / Lx)
            dx[1] -= Ly * round(dx[1] / Ly)
            if np.linalg.norm(dx) < min_sep:
                ok = False
                break
        if ok:
            centers.append(c)

    if len(centers) < n_mol:
        raise ValueError(
            f'could only place {len(centers)}/{n_mol} O2 molecules; '
            'increase vacuum or reduce count/separation'
        )

    o_positions = []
    for c in centers:
        cos_theta = rng.uniform(-1.0, 1.0)
        phi = rng.uniform(0, 2 * np.pi)
        sin_theta = np.sqrt(max(0.0, 1.0 - cos_theta * cos_theta))
        d = np.array([sin_theta * np.cos(phi), sin_theta * np.sin(phi), cos_theta])
        half = d * bond / 2
        o_positions.extend([c + half, c - half])

    positions = np.array(o_positions) if o_positions else np.zeros((0, 3))
    z_wall = regions['z_wall_lower']
    below = positions[:, 2] <= z_wall
    if np.any(below):
        raise ValueError(
            f'{int(below.sum())} O atom(s) of the placed O2 lie at or below the lower '
            f'O wall z = {z_wall:.4f} A (lowest {positions[:, 2].min():.4f} A), outside '
            f'the gas thermostat region; O2 bond {bond:g} A is too long for the 1 A '
            'placement margin'
        )
    return positions
