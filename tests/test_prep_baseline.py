import copy

import _prep_baseline
import _util

EXPECTED_HASHES = {
    ('ace', 'A'): {
        'input': (
            'ace_oxidation.in',
            '4444995841ece30fac5ca1a01e618ef606dd03955c194f7512f298964d28c4d9',
        ),
        'runscript': (
            'run.sh',
            '61d8d8bea7b9d45f9c2d66f98be7dac57fc67c236c16cd92db01030bbc8d4207',
        ),
        'regions': (
            'regions_ace.inc',
            'bef0995dcb4e47fa1f54489206a5520d353320b67483d104e508bcea8d6233f5',
        ),
        'xyz': (
            'structure.xyz',
            'd362732f3f0619aea0b5c3ed76a152a493aafdb46e3db5cca30fed277a37cdf9',
        ),
        'data': (
            'lammps_ace.data',
            '18cb87613fb647d2730599aa1b350eda90ffbf6e1d3f47b7f40b13b7807c55d0',
        ),
    },
    ('ace', 'B'): {
        'input': (
            'ace_oxidation.in',
            '63c0fc864a32d84270fb38cbf43630aa8f3f9503f15828e352556ffe01c834cc',
        ),
        'runscript': (
            'run.sh',
            '45dec531b3269d891f64e90f4b2f65ec92ae128488cbdfef7320d6521b021d27',
        ),
        'regions': (
            'regions_ace.inc',
            'bef0995dcb4e47fa1f54489206a5520d353320b67483d104e508bcea8d6233f5',
        ),
        'xyz': (
            'structure.xyz',
            'd362732f3f0619aea0b5c3ed76a152a493aafdb46e3db5cca30fed277a37cdf9',
        ),
        'data': (
            'lammps_ace.data',
            '18cb87613fb647d2730599aa1b350eda90ffbf6e1d3f47b7f40b13b7807c55d0',
        ),
    },
    ('ace', 'C'): {
        'xyz': (
            'structure.xyz',
            'a11488f99e4b8e3cab4440ad9637598c5a3a2a9b81754aadaa9ab67625a3b709',
        ),
        'data': (
            'lammps_ace.data',
            '73dd0c0d4d20bfaf6d14cd88bc84b618e93fc97114db8f11c406ed33fcaa0aaa',
        ),
    },
    ('reaxff2010', 'A'): {
        'input': (
            'reaxff_oxidation.in',
            'bb0f2e9b97ce754f9ffc9d91ac4511d46e5bdb0f2179cad38b8e05dc8d67854c',
        ),
        'runscript': (
            'run.sh',
            'e1bfab2cca280faf4c50059a14e86a2ebcb16be2aeaccbc7d53b77951a536dfa',
        ),
        'regions': (
            'regions.inc',
            '6d3ac12773e9845e7c44f88f7040f0283c77195e0fef046d6b586faa979a8968',
        ),
        'xyz': (
            'structure.xyz',
            'd362732f3f0619aea0b5c3ed76a152a493aafdb46e3db5cca30fed277a37cdf9',
        ),
        'data': (
            'lammps.data',
            '6e04a51c0bd51ff9e8230efaeee9dd43d9c47a23a50e5f2159b4ec9e9ea53780',
        ),
    },
    ('reaxff2010', 'B'): {
        'input': (
            'reaxff_oxidation.in',
            'ff64269a2049b5656e26fcd779f3c66301c122acd9dfd269e297cd678bd7bfb5',
        ),
        'runscript': (
            'run.sh',
            '71022b0bb941be5a978deb561829a43580d7768eaf6957b3e84f954285e7e098',
        ),
        'regions': (
            'regions.inc',
            '6d3ac12773e9845e7c44f88f7040f0283c77195e0fef046d6b586faa979a8968',
        ),
        'xyz': (
            'structure.xyz',
            'd362732f3f0619aea0b5c3ed76a152a493aafdb46e3db5cca30fed277a37cdf9',
        ),
        'data': (
            'lammps.data',
            '6e04a51c0bd51ff9e8230efaeee9dd43d9c47a23a50e5f2159b4ec9e9ea53780',
        ),
    },
    ('reaxff2010', 'C'): {
        'xyz': (
            'structure.xyz',
            'a11488f99e4b8e3cab4440ad9637598c5a3a2a9b81754aadaa9ab67625a3b709',
        ),
        'data': (
            'lammps.data',
            'e6e05b7295696cce23da7525c2e5d90a3d60038e6fdfd17caaadfa2047bd7be6',
        ),
    },
    ('reaxff2015', 'A'): {
        'input': (
            'reaxff_oxidation.in',
            '8b30cbec676d3cd2a9c11bcc62a852a5c3bd71185c40b6b4fa67ee809ffe6277',
        ),
        'runscript': (
            'run.sh',
            'd679ed6d24a37ed2852f7a259d5c408d894f01db50ea6140031074c4ca044dc9',
        ),
        'regions': (
            'regions.inc',
            'd878ad87e249db76308f0ff02e8a29111a18d200ca5d97ae76c852535cdfe38a',
        ),
        'xyz': (
            'structure.xyz',
            'd362732f3f0619aea0b5c3ed76a152a493aafdb46e3db5cca30fed277a37cdf9',
        ),
        'data': (
            'lammps.data',
            'e35cdd20a3798b7f51206c7ee74a67a45fa2eb3a7791ad414b2d951c4494b9e8',
        ),
    },
    ('reaxff2015', 'B'): {
        'input': (
            'reaxff_oxidation.in',
            'd6dfc70bff75e662d3a7d6c7268d3ea5c198dd167198c15534ce713d26bfa04e',
        ),
        'runscript': (
            'run.sh',
            '75a9e4fc30034d6e31cc32aa07bd0b614dafbcee1289310c828e4dbb083b5b7d',
        ),
        'regions': (
            'regions.inc',
            'd878ad87e249db76308f0ff02e8a29111a18d200ca5d97ae76c852535cdfe38a',
        ),
        'xyz': (
            'structure.xyz',
            'd362732f3f0619aea0b5c3ed76a152a493aafdb46e3db5cca30fed277a37cdf9',
        ),
        'data': (
            'lammps.data',
            'e35cdd20a3798b7f51206c7ee74a67a45fa2eb3a7791ad414b2d951c4494b9e8',
        ),
    },
    ('reaxff2015', 'C'): {
        'xyz': (
            'structure.xyz',
            'a11488f99e4b8e3cab4440ad9637598c5a3a2a9b81754aadaa9ab67625a3b709',
        ),
        'data': (
            'lammps.data',
            '2aee613902e6b7bb3daeb09ac698935438b055d0f4839e07863e1b9c04e63120',
        ),
    },
}

EXPECTED_FILENAMES = {
    'ace': {
        'data': 'lammps_ace.data',
        'regions': 'regions_ace.inc',
        'input': 'ace_oxidation.in',
        'runscript': 'run.sh',
        'xyz': 'structure.xyz',
    },
    'reaxff2010': {
        'data': 'lammps.data',
        'regions': 'regions.inc',
        'input': 'reaxff_oxidation.in',
        'runscript': 'run.sh',
        'xyz': 'structure.xyz',
    },
    'reaxff2015': {
        'data': 'lammps.data',
        'regions': 'regions.inc',
        'input': 'reaxff_oxidation.in',
        'runscript': 'run.sh',
        'xyz': 'structure.xyz',
    },
}

EXPECTED_JOB_NAMES = {
    ('ace', 'A'): 'ace_o2_4_300K',
    ('ace', 'B'): 'ace_o2_4_800K',
    ('reaxff2010', 'A'): 'rx2010_o2_4_300K',
    ('reaxff2010', 'B'): 'rx2010_o2_4_800K',
    ('reaxff2015', 'A'): 'rx2015_o2_4_300K',
    ('reaxff2015', 'B'): 'rx2015_o2_4_800K',
}

EXPECTED_FF_PRESETS = {
    'ace': {
        'label': 'ACE',
        'reference': 'Bienvenu et al., npj Comput. Mater. (2025) 11:81',
        'unit_system': 'metal',
        'atom_style': 'atomic',
        'pair_style': 'pace product',
        'potential_file': 'ACE_Fe-O.yace',
        'pair_coeff': '* * ACE_Fe-O.yace Fe Mn O',
        'dt': 0.00025,
        'dt_display_fs': 0.25,
        'T_damp': 0.1,
        'T_damp_display_fs': 100.0,
        'rc': 7.0,
        'atom_types': {1: 'Fe_up', 2: 'Fe_down', 3: 'O'},
        'masses': {1: 55.845, 2: 55.845, 3: 15.999},
        'has_spin': True,
        'has_qeq': False,
        'thermo_interval': 50,
        'dump_interval': 2000,
        'thermo_fields': 'step c_temp_mobile pe ke etotal pxx pyy pzz c_o_z_min '
        'c_o_z_max',
        'dump_fields': 'id type element x y z vx vy vz',
        'eq_ps': 100,
        'ox_ps': 500,
        'spin_ps': 20,
        'min_etol': 1e-06,
        'min_ftol': 1e-08,
        'min_maxiter': 5000,
        'min_maxeval': 50000,
        'ncpus': 48,
        'memory_gb': 96,
        'walltime_hr': 120,
        'nproc_x': 6,
        'nproc_y': 8,
    },
    'reaxff2010': {
        'label': 'ReaxFF-2010',
        'reference': 'Aryanpour et al., J. Phys. Chem. A 114, 6298 (2010)',
        'unit_system': 'real',
        'atom_style': 'charge',
        'pair_style': 'reaxff NULL safezone 3.0 mincap 200',
        'potential_file': 'ffield.reax.Fe_O_C_H',
        'pair_coeff': '* * ffield.reax.Fe_O_C_H Fe O',
        'dt': 0.25,
        'dt_display_fs': 0.25,
        'T_damp': 25.0,
        'T_damp_display_fs': 25.0,
        'rc': 5.0,
        'atom_types': {1: 'Fe', 2: 'O'},
        'masses': {1: 55.845, 2: 15.999},
        'has_spin': False,
        'has_qeq': True,
        'thermo_interval': 500,
        'dump_interval': 1000,
        'thermo_fields': 'step c_temp_mobile pe ke etotal press pxx pyy pzz '
        'c_o_z_min c_o_z_max',
        'dump_fields': 'id type x y z vx vy vz q',
        'eq_ps': 200,
        'ox_ps': 200,
        'spin_ps': 0,
        'min_etol': 0.0001,
        'min_ftol': 1e-06,
        'min_maxiter': 2000,
        'min_maxeval': 20000,
        'ncpus': 24,
        'memory_gb': 48,
        'walltime_hr': 72,
        'nproc_x': None,
        'nproc_y': None,
    },
    'reaxff2015': {
        'label': 'ReaxFF-2015',
        'reference': 'Shin et al., ACS Catal. 5, 7226 (2015)',
        'unit_system': 'real',
        'atom_style': 'charge',
        'pair_style': 'reaxff NULL safezone 3.0 mincap 200',
        'potential_file': 'ffield.reax.Shin2015',
        'pair_coeff': '* * ffield.reax.Shin2015 Fe O',
        'dt': 0.25,
        'dt_display_fs': 0.25,
        'T_damp': 25.0,
        'T_damp_display_fs': 25.0,
        'rc': 5.0,
        'atom_types': {1: 'Fe', 2: 'O'},
        'masses': {1: 55.845, 2: 15.999},
        'has_spin': False,
        'has_qeq': True,
        'thermo_interval': 500,
        'dump_interval': 1000,
        'thermo_fields': 'step c_temp_mobile pe ke etotal press pxx pyy pzz '
        'c_o_z_min c_o_z_max',
        'dump_fields': 'id type x y z vx vy vz q',
        'eq_ps': 200,
        'ox_ps': 200,
        'spin_ps': 0,
        'min_etol': 0.0001,
        'min_ftol': 1e-06,
        'min_maxiter': 2000,
        'min_maxeval': 20000,
        'ncpus': 24,
        'memory_gb': 48,
        'walltime_hr': 72,
        'nproc_x': None,
        'nproc_y': None,
    },
}


def _check(preset, case, rendered):
    problems = []
    for role, (name, digest) in EXPECTED_HASHES[(preset, case)].items():
        got = rendered[role]
        if got['name'] != name:
            problems.append(
                f"{preset} case {case} {role}: file name {got['name']} != {name}"
            )
        if got['sha256'] != digest:
            problems.append(
                f"{preset} case {case} {role} ({name}): sha256 {got['sha256']} "
                f"!= frozen {digest} ({got['size']} bytes)"
            )
        executable = bool(got['mode'] & 0o111)
        if (role == 'runscript') != executable:
            problems.append(
                f"{preset} case {case} {role} ({name}): mode {oct(got['mode'])}"
            )
        if role == 'runscript' and got['mode'] != 0o755:
            problems.append(
                f"{preset} case {case} {role} ({name}): mode {oct(got['mode'])} != 0o755"
            )
    return problems


def _check_all():
    problems = []
    for preset in _prep_baseline.PRESETS:
        for case in _prep_baseline.CASES:
            rendered = _prep_baseline.render(preset, case)
            problems.extend(_check(preset, case, rendered))
    return problems


def test_prep_output_hashes_frozen():
    _util.require_numpy()
    problems = _check_all()
    assert not problems, 'prep output changed:\n' + '\n'.join(problems)


def test_prep_output_hashes_without_ase():
    _util.require_numpy()
    from lammps_pre import builders

    saved = builders.HAS_ASE
    builders.HAS_ASE = False
    try:
        problems = _check_all()
    finally:
        builders.HAS_ASE = saved
    assert not problems, 'prep output changed without ASE:\n' + '\n'.join(problems)


def test_ff_presets_frozen():
    from lammps_pre.state import FF_PRESETS

    assert sorted(FF_PRESETS) == sorted(EXPECTED_FF_PRESETS), sorted(FF_PRESETS)
    for name in EXPECTED_FF_PRESETS:
        assert FF_PRESETS[name] == EXPECTED_FF_PRESETS[name], name
    assert FF_PRESETS == copy.deepcopy(EXPECTED_FF_PRESETS)


def test_prep_filenames_and_job_names_frozen():
    from lammps_pre.writers import get_filenames

    for preset in _prep_baseline.PRESETS:
        state = _prep_baseline.make_state(preset, 'A')
        assert get_filenames(state) == EXPECTED_FILENAMES[preset], preset
        for case in ('A', 'B'):
            state = _prep_baseline.make_state(preset, case)
            got = state.get_job_name()
            want = EXPECTED_JOB_NAMES[(preset, case)]
            assert got == want, f'{preset} case {case}: {got} != {want}'
