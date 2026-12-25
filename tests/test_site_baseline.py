import _site_baseline
import _util
import test_prep_baseline

EXPECTED_RUNSCRIPTS = {
    'default': (
        7886,
        '61d8d8bea7b9d45f9c2d66f98be7dac57fc67c236c16cd92db01030bbc8d4207',
    ),
    'queue': (
        7882,
        '1297f0a8e9cac012a96a36efde12b3998569dc315eefd833d265baf5fea232fa',
    ),
    'ncpus': (
        7886,
        '7bd60186f7c1ff8252227da1e91854a6dae095b988755ccf410b0857130e10db',
    ),
    'walltime_hr': (
        7885,
        'abeabd4cbc3ea5b52200b9af87c82c0265fd42d68eadfd1ebf6b9e6cba2a54d5',
    ),
    'memory_gb': (
        7886,
        '09b7e87284d89a9248f6029d14bcc13483dc36f294e594f64affee43c6f391b6',
    ),
    'job_name': (
        7883,
        '409436ca64c3efdd7c19b27b541d96c59fbfac28e20f7a31865bed626f30f839',
    ),
    'modules_one': (
        7870,
        'b8dfbd260b56162a42059dd3a6ac04a9f376f782ada8e553203c69caf6c14bda',
    ),
    'modules_three': (
        7903,
        'd7a66a41dad8b94aa9ad7d77171ff2a7fddde78e66d223e7ccb2b763e322919d',
    ),
    'lammps_bin': (
        7872,
        '6e26edfcba2e59145e12b63ae508dec88ee094cf0ac6a1b956e69417f959ef90',
    ),
}
EXPECTED_ARGON = (
    7830,
    '3f3c29350ce94aa744b374bfc26684981cbd7765a04fd35ca1ffaddc075772ec',
)
SIGNATURES = {
    'default': (
        '#PBS -N ace_o2_4_300K\n',
        '#PBS -q colo-chmlu\n',
        '#PBS -l select=1:ncpus=48:mpiprocs=48:mem=96gb\n',
        '#PBS -l walltime=120:00:00\n',
        'module load gcc/9.2.0 openmpi/4.1.2 2>/dev/null',
        'LAMMPS_EXECUTABLE="${HOME}/local/lammps/bin/lmp"\n',
    ),
    'queue': ('#PBS -q otherq\n',),
    'ncpus': (
        '#PBS -l select=1:ncpus=16:mpiprocs=16:mem=96gb\n',
        'NPROCS=${NCPUS:-16}; fi\n',
    ),
    'walltime_hr': ('#PBS -l walltime=24:00:00\n',),
    'memory_gb': ('#PBS -l select=1:ncpus=48:mpiprocs=48:mem=32gb\n',),
    'job_name': ('#PBS -N custom_job\n',),
    'modules_one': ('module load foo/1.0 2>/dev/null',),
    'modules_three': (
        'module load gcc/11.2.0 openmpi/4.1.5 lammps/2Aug2023 2>/dev/null',
    ),
    'lammps_bin': ('LAMMPS_EXECUTABLE="/opt/other/lmp"\n',),
}
ARGON_SIGNATURES = (
    '#PBS -N ar_md_864\n',
    '#PBS -l select=1:ncpus=1:mpiprocs=1:mem=4gb\n',
    'lammps_input_script="md.in"\n',
    'LAMMPS_VARS="-var T 90 -var SEED 12345"\n',
)


def _problems(label, data, expected, signatures):
    size, digest = expected
    problems = []
    got = _site_baseline.digest(data)
    if got != digest or len(data) != size:
        problems.append(
            f'{label}: run.sh sha256 {got} ({len(data)} bytes) != frozen '
            f'{digest} ({size} bytes)'
        )
    text = data.decode('utf-8')
    for needle in signatures:
        if needle not in text:
            problems.append(f'{label}: run.sh lacks {needle!r}')
    return problems


def test_case_tables_agree():
    assert set(EXPECTED_RUNSCRIPTS) == set(_site_baseline.OVERRIDES)
    assert set(SIGNATURES) == set(_site_baseline.OVERRIDES)
    digests = [digest for _, digest in EXPECTED_RUNSCRIPTS.values()]
    assert len(set(digests + [EXPECTED_ARGON[1]])) == len(digests) + 1


def test_default_case_is_the_frozen_ace_case_a_runscript():
    frozen = test_prep_baseline.EXPECTED_HASHES[('ace', 'A')]['runscript'][1]
    assert EXPECTED_RUNSCRIPTS['default'][1] == frozen


def test_overrides_set_on_the_state_are_frozen():
    _util.require_numpy()
    build = _site_baseline.shared_build()
    problems = []
    for case in _site_baseline.OVERRIDES:
        data = _site_baseline.render_state(case, build)
        problems += _problems(
            f'state {case}', data, EXPECTED_RUNSCRIPTS[case], SIGNATURES[case]
        )
    assert not problems, 'run.sh changed:\n' + '\n'.join(problems)


def test_overrides_set_through_run_config_parameters_are_frozen():
    _util.require_numpy()
    problems = []
    for case in _site_baseline.OVERRIDES:
        data = _site_baseline.render_config(case)
        problems += _problems(
            f'config {case}', data, EXPECTED_RUNSCRIPTS[case], SIGNATURES[case]
        )
    assert not problems, 'run.sh changed:\n' + '\n'.join(problems)


def test_argon_generic_md_runscript_is_frozen():
    _util.require_numpy()
    data = _site_baseline.render_argon()
    problems = _problems('argon', data, EXPECTED_ARGON, ARGON_SIGNATURES)
    assert not problems, 'run.sh changed:\n' + '\n'.join(problems)


def test_overrides_and_argon_are_frozen_without_ase():
    _util.require_numpy()
    from lammps_pre import builders

    saved = builders.HAS_ASE
    builders.HAS_ASE = False
    try:
        build = _site_baseline.shared_build()
        problems = []
        for case in _site_baseline.OVERRIDES:
            expected = EXPECTED_RUNSCRIPTS[case]
            data = _site_baseline.render_state(case, build)
            problems += _problems(f'state {case}', data, expected, SIGNATURES[case])
            data = _site_baseline.render_config(case)
            problems += _problems(f'config {case}', data, expected, SIGNATURES[case])
        data = _site_baseline.render_argon()
        problems += _problems('argon', data, EXPECTED_ARGON, ARGON_SIGNATURES)
    finally:
        builders.HAS_ASE = saved
    assert not problems, 'run.sh changed without ASE:\n' + '\n'.join(problems)
