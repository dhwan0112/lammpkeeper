import contextlib
import io
import os
import shlex
import warnings
from collections import Counter
from pathlib import Path

from _util import REPO_ROOT, require, require_numpy, skip

FIXTURE_DIR = Path(REPO_ROOT) / 'tests' / 'fixtures' / 'spce_water'
INPUT = FIXTURE_DIR / 'in.spce'
DATA = FIXTURE_DIR / 'data.spce'
DUMP = FIXTURE_DIR / 'traj.dump'
N_MOLECULES = 216
N_FRAMES = 81
BOX_LENGTH = 18.644
OO_PEAK_WINDOW = (2.70, 2.85)
OO_MIN_WINDOW = (3.20, 3.50)
OH_INTRA_WINDOW = (0.90, 1.10)
D_WINDOW_CM2_PER_S = (1.5e-5, 3.5e-5)
D_FIT_PS = (5.0, 40.0)

_CACHE = {}


def _require_fixture():
    require_numpy()
    require(
        all(p.exists() for p in (INPUT, DATA, DUMP)), 'spce_water fixture not found'
    )


def _slow_only():
    if os.environ.get('LKPR_SLOW') != '1':
        skip('LKPR_SLOW=1 not set (opt-in SPC/E RDF/MSD reference)')


def _load_state():
    if 'state' not in _CACHE:
        from lammps_post.shell import LammpsPostShell
        from lammps_post.state import SessionState

        shell = LammpsPostShell.__new__(LammpsPostShell)
        shell.state = SessionState()
        shell.noninteractive = True
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            with contextlib.redirect_stdout(io.StringIO()):
                shell.do_load(f'input {shlex.quote(str(INPUT))}')
                shell.do_load(f'data {shlex.quote(str(DATA))}')
                shell.do_load(f'dump {shlex.quote(str(DUMP))} --all-columns')
        _CACHE['state'] = shell.state
    return _CACHE['state']


def _peak(r, g, window):
    import numpy as np

    mask = (r >= window[0]) & (r <= window[1])
    return float(r[mask][np.argmax(g[mask])])


def _minimum(r, g, window):
    import numpy as np

    mask = (r >= window[0]) & (r <= window[1])
    return float(r[mask][np.argmin(g[mask])])


def _diffusion_cm2_per_s(time_ps, msd, window_ps):
    import numpy as np

    mask = (time_ps >= window_ps[0]) & (time_ps <= window_ps[1])
    slope = np.polyfit(time_ps[mask], msd[mask], 1)[0]
    return float(slope / 6.0 * 1e-4)


def test_spce_fixture_is_small_and_complete():
    _require_fixture()
    names = {p.name for p in FIXTURE_DIR.iterdir()}
    for required in (
        'in.spce',
        'spce_box.data',
        'spce_mol.txt',
        'annotate_masses.py',
        'data.spce',
        'traj.dump',
        'log.lammps',
        'README.md',
    ):
        assert required in names, required
    total = sum(p.stat().st_size for p in FIXTURE_DIR.iterdir())
    assert total < 3 * 1024 * 1024, total


def test_spce_input_carries_no_comment_lines():
    _require_fixture()
    for name in ('in.spce', 'spce_box.data', 'spce_mol.txt'):
        for line in (FIXTURE_DIR / name).read_text().splitlines():
            assert not line.lstrip().startswith('#'), (name, line)


def test_spce_loads_with_explicit_metadata():
    _require_fixture()
    from lammps_post.parsers import parse_data_species

    state = _load_state()
    assert parse_data_species(DATA) == {1: 'O', 2: 'H'}
    assert state.atom_types == {1: 'O', 2: 'H'}
    assert state.species_map.resolve('O') == frozenset({1})
    assert state.species_map.resolve('H') == frozenset({2})
    md = state.run_metadata
    assert md.units.value == 'real' and md.units.status == 'explicit'
    assert md.atom_style.value == 'full'
    assert md.pair_style.value.split()[0] == 'lj/cut/coul/long'
    assert md.ff_family.value == 'generic' and md.ff_family.status == 'explicit'
    assert md.dt_fs.value == 2.0 and md.dt_fs.status == 'explicit'
    assert state.dt_fs == 2.0
    assert state.ff_info['forcefield'] == 'generic'
    assert state.ff_info['unit_system'] == 'real'
    assert len(state.dump_frames) == N_FRAMES
    assert state.dump_frames[0]['timestep'] == 50000
    assert state.dump_frames[N_FRAMES - 1]['timestep'] == 70000
    assert set(state.dump_col_idx) >= {'id', 'mol', 'type', 'x', 'y', 'z'}


def test_spce_molecule_count_from_mol_column():
    _require_fixture()
    import numpy as np

    state = _load_state()
    ci = state.dump_col_idx
    for index in (0, N_FRAMES - 1):
        atoms = state.dump_frames[index]['atoms']
        assert len(atoms) == 3 * N_MOLECULES
        per_molecule = {}
        for mol, kind in zip(atoms[:, ci['mol']], atoms[:, ci['type']]):
            per_molecule.setdefault(int(mol), Counter())[int(kind)] += 1
        assert len(per_molecule) == N_MOLECULES
        assert all(c == Counter({1: 1, 2: 2}) for c in per_molecule.values())
        assert np.array_equal(
            np.unique(atoms[:, ci['mol']]), np.arange(1, N_MOLECULES + 1)
        )


def test_spce_rigid_geometry_matches_model():
    _require_fixture()
    import numpy as np

    state = _load_state()
    ci = state.dump_col_idx
    atoms = state.dump_frames[N_FRAMES - 1]['atoms']
    box = np.array([BOX_LENGTH] * 3)
    xyz = atoms[:, [ci['x'], ci['y'], ci['z']]]
    oxygen, hydrogens = {}, {}
    for row, (mol, kind) in enumerate(zip(atoms[:, ci['mol']], atoms[:, ci['type']])):
        if int(kind) == 1:
            oxygen[int(mol)] = row
        else:
            hydrogens.setdefault(int(mol), []).append(row)
    lengths, angles = [], []
    for mol, o_row in oxygen.items():
        vecs = []
        for h_row in hydrogens[mol]:
            d = xyz[h_row] - xyz[o_row]
            d -= box * np.round(d / box)
            vecs.append(d)
            lengths.append(np.linalg.norm(d))
        cosine = vecs[0] @ vecs[1] / (np.linalg.norm(vecs[0]) * np.linalg.norm(vecs[1]))
        angles.append(np.degrees(np.arccos(cosine)))
    assert abs(np.mean(lengths) - 1.0) < 0.005 and np.ptp(lengths) < 0.01
    assert abs(np.mean(angles) - 109.47) < 0.1 and np.ptp(angles) < 0.3


def test_spce_oo_rdf_first_peak_and_minimum():
    _require_fixture()
    _slow_only()
    import numpy as np
    from lammps_post import analysis as A

    state = _load_state()
    rdf = A.compute_rdf(
        state.dump_frames,
        state.dump_col_idx,
        type_a=1,
        type_b=1,
        r_max=8.0,
        n_bins=160,
        max_frames=N_FRAMES,
        label_a='O',
        label_b='O',
        pbc=(True, True, True),
    )
    r, g = np.asarray(rdf['r']), np.asarray(rdf['g'])
    assert rdf['n_frames'] == N_FRAMES
    peak = _peak(r, g, (2.0, 4.0))
    assert OO_PEAK_WINDOW[0] <= peak <= OO_PEAK_WINDOW[1], peak
    assert 2.5 < g[(r > 2.6) & (r < 2.9)].max() < 3.6
    minimum = _minimum(r, g, (3.0, 4.2))
    assert OO_MIN_WINDOW[0] <= minimum <= OO_MIN_WINDOW[1], minimum
    assert g[r < 2.3].max() < 0.01
    assert abs(g[r > 7.0].mean() - 1.0) < 0.1


def test_spce_oh_rdf_intramolecular_peak():
    _require_fixture()
    _slow_only()
    import numpy as np
    from lammps_post import analysis as A

    state = _load_state()
    rdf = A.compute_rdf(
        state.dump_frames,
        state.dump_col_idx,
        type_a=1,
        type_b=2,
        r_max=4.0,
        n_bins=80,
        max_frames=N_FRAMES,
        label_a='O',
        label_b='H',
        pbc=(True, True, True),
    )
    r, g = np.asarray(rdf['r']), np.asarray(rdf['g'])
    peak = _peak(r, g, (0.5, 1.5))
    assert OH_INTRA_WINDOW[0] <= peak <= OH_INTRA_WINDOW[1], peak
    assert g[(r > 1.2) & (r < 1.5)].max() < 0.01
    inter = _peak(r, g, (1.5, 2.6))
    assert 1.6 <= inter <= 2.0, inter


def test_spce_oxygen_msd_is_diffusive_with_literature_scale_d():
    _require_fixture()
    _slow_only()
    import numpy as np
    from lammps_post import analysis as A

    state = _load_state()
    pbc = (True, True, True)
    result = A.analyze_msd(
        state.dump_frames,
        state.dump_col_idx,
        species_type=1,
        dt_fs=state.dt_fs,
        pbc=pbc,
    )
    time_ps, msd = np.asarray(result['time']), np.asarray(result['msd'])
    assert time_ps[0] == 0.0 and abs(time_ps[-1] - 40.0) < 1e-9

    d_all = _diffusion_cm2_per_s(time_ps, msd, D_FIT_PS)
    assert D_WINDOW_CM2_PER_S[0] <= d_all <= D_WINDOW_CM2_PER_S[1], d_all

    early = _diffusion_cm2_per_s(time_ps, msd, (5.0, 20.0))
    late = _diffusion_cm2_per_s(time_ps, msd, (20.0, 40.0))
    assert 0.6 < late / early < 1.6, (early, late)

    mask = time_ps >= D_FIT_PS[0]
    exponent = np.polyfit(np.log(time_ps[mask]), np.log(msd[mask]), 1)[0]
    assert 0.85 <= exponent <= 1.15, exponent

    com_free = A.analyze_msd(
        state.dump_frames,
        state.dump_col_idx,
        species_type=1,
        dt_fs=state.dt_fs,
        pbc=pbc,
        remove_com=True,
        masses={1: 15.9994, 2: 1.008},
    )
    d_com = _diffusion_cm2_per_s(
        np.asarray(com_free['time']), np.asarray(com_free['msd']), D_FIT_PS
    )
    assert abs(d_com - d_all) / d_all < 0.05, (d_com, d_all)


OH_BOND_CUTOFF_A = 1.2


def _water_species(state):
    species = {name: {kind} for kind, name in state.atom_types.items()}
    assert set(species) == {'O', 'H'}
    return species


def _mol_by_id(state, frame):
    ci = state.dump_col_idx
    atoms = frame['atoms']
    return {int(i): int(m) for i, m in zip(atoms[:, ci['id']], atoms[:, ci['mol']])}


def test_spce_generic_molecule_count_matches_mol_column():
    _require_fixture()
    from lammpkeeper.analysis.molecules import analyze_molecules

    state = _load_state()
    species = _water_species(state)
    result = analyze_molecules(
        state.dump_frames,
        state.dump_col_idx,
        species,
        {('O', 'H'): OH_BOND_CUTOFF_A},
        dt_fs=state.dt_fs,
        pbc=state.pbc,
    )
    assert state.pbc == (True, True, True)
    assert len(result['n_molecules']) == N_FRAMES
    assert set(result['n_molecules'].tolist()) == {N_MOLECULES}
    assert set(result['n_atoms'].tolist()) == {3 * N_MOLECULES}
    water = (('H', 2), ('O', 1))
    assert set(result['composition_counts']) == {water}
    assert result['composition_counts'][water].tolist() == [N_MOLECULES] * N_FRAMES
    assert all(h == {3: N_MOLECULES} for h in result['size_histogram'])
    for index, frame in enumerate(state.dump_frames):
        reference = _mol_by_id(state, frame)
        found = result['molecule_by_id'][index]
        assert set(found) == set(reference)
        relabel = {}
        for atom, label in found.items():
            assert relabel.setdefault(label, reference[atom]) == reference[atom]
        assert len(set(relabel.values())) == N_MOLECULES


def test_spce_generic_molecule_cutoff_has_margin():
    _require_fixture()
    from lammpkeeper.analysis.molecules import find_molecules

    state = _load_state()
    species = _water_species(state)
    frame = state.dump_frames[N_FRAMES - 1]
    reference = _mol_by_id(state, frame)
    for cutoff in (1.1, 1.5):
        found = find_molecules(
            frame,
            state.dump_col_idx,
            species,
            {('O', 'H'): cutoff},
            pbc=state.pbc,
        )
        assert found['n_molecules'] == N_MOLECULES, cutoff
        by_label = {}
        for atom, label in found['molecule_by_id'].items():
            by_label.setdefault(label, set()).add(reference[atom])
        assert all(len(v) == 1 for v in by_label.values()), cutoff
    merged = find_molecules(
        frame, state.dump_col_idx, species, {('O', 'H'): 2.2}, pbc=state.pbc
    )
    assert merged['n_molecules'] < N_MOLECULES


def test_spce_generic_oh_pairs_follow_molecules():
    _require_fixture()
    from lammpkeeper.analysis.molecules import analyze_pairs

    state = _load_state()
    species = _water_species(state)
    result = analyze_pairs(
        state.dump_frames,
        state.dump_col_idx,
        species['O'],
        species['H'],
        OH_BOND_CUTOFF_A,
        dt_fs=state.dt_fs,
        pbc=state.pbc,
    )
    assert set(result['n_pairs'].tolist()) == {N_MOLECULES}
    assert set(result['n_a'].tolist()) == {N_MOLECULES}
    assert set(result['n_b'].tolist()) == {2 * N_MOLECULES}
    assert set(result['n_unpaired'].tolist()) == {N_MOLECULES}
    for index in (0, N_FRAMES // 2, N_FRAMES - 1):
        reference = _mol_by_id(state, state.dump_frames[index])
        ids = result['pair_ids'][index]
        assert len(ids) == N_MOLECULES
        assert len({int(i) for pair in ids for i in pair}) == 2 * N_MOLECULES
        assert all(reference[int(a)] == reference[int(b)] for a, b in ids)
