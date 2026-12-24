import contextlib
import io
import os
import re
import subprocess
import sys
import tempfile
import warnings

import _util
import test_prep_generic_md as generic

FIXTURES = os.path.join(_util.REPO_ROOT, 'tests', 'fixtures')
FEO_NAMES = {'equilibrate', 'oxidation'}
SLAB = ['--slab', '4x4x8', '--o2', '4']
MADE_UP = """units metal
atom_style atomic
timestep 0.001
print "========== Stage 1: A =========="
run 100
print "========== Stage 2: B =========="
run 200
run 300
"""
KEYWORDS = """units metal
atom_style atomic
timestep 0.001
print "========== Stage 7: Equilibration =========="
run 100
print "========== Stage 9: Oxidation =========="
run 200
"""


def _input(path, text):
    with open(path, 'w', encoding='utf-8') as handle:
        handle.write(text)
    return path


def _labels(path):
    from lammpkeeper.post.parsers import parse_input

    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        config = parse_input(path)
    return [run['stage'] for run in config['runs']], config


def _generated(tmp, ff):
    out = os.path.join(tmp, ff)
    result = subprocess.run(
        [sys.executable, '-m', 'lammps_pre', '--ff', ff] + SLAB + ['--write', out],
        cwd=_util.REPO_ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    name = 'ace_oxidation.in' if ff == 'ace' else 'reaxff_oxidation.in'
    with open(os.path.join(out, name), encoding='utf-8') as handle:
        text = handle.read()
    text = re.sub(r'(?m)^run\s+\$\{\w+\}', 'run 10', text)
    return _input(os.path.join(out, 'literal.in'), text)


def test_argon_input_gets_no_feo_label():
    _util.require_numpy()
    with tempfile.TemporaryDirectory() as tmp:
        code, text, out = generic._argon(tmp)
        assert code == 0, text
        labels, config = _labels(os.path.join(out, 'md.in'))
    assert len(labels) == 2
    assert not set(labels) & FEO_NAMES, labels
    assert labels == ['run1', 'run2'], labels
    assert config['label_notes'], config['label_notes']


def test_made_up_input_gets_neutral_labels():
    _util.require_numpy()
    with tempfile.TemporaryDirectory() as tmp:
        labels, config = _labels(_input(os.path.join(tmp, 'ab.in'), MADE_UP))
    assert labels == ['run1', 'run2', 'run3'], labels
    assert len(config['label_notes']) == 1
    assert 'run1' in config['label_notes'][0]


def test_keyword_markers_keep_their_names_without_a_note():
    _util.require_numpy()
    with tempfile.TemporaryDirectory() as tmp:
        labels, config = _labels(_input(os.path.join(tmp, 'kw.in'), KEYWORDS))
    assert labels == ['equilibrate', 'oxidation'], labels


def test_feo_fixture_inputs_keep_their_labels():
    _util.require_numpy()
    expected = {
        ('ace_examples', 'regular_MD', 'run_md.lammps'): ['init', 'init'],
        ('ace_examples', 'spin_equilibration_MD', 'run_spin_eq_md.lammps'): [
            'init',
            'init',
        ],
        ('spce_water', 'in.spce'): ['init', 'init'],
    }
    for parts, labels in expected.items():
        found, config = _labels(os.path.join(FIXTURES, *parts))
        assert found == labels, (parts, found)


def test_generated_feo_inputs_keep_their_labels():
    _util.require_numpy()
    expected = {
        'ace': ['spin_eq', 'equilibrate', 'oxidation', 'oxidation'],
        'reaxff2010': ['equilibrate', 'oxidation'],
        'reaxff2015': ['equilibrate', 'oxidation'],
    }
    with tempfile.TemporaryDirectory() as tmp:
        for ff, labels in expected.items():
            found, config = _labels(_generated(tmp, ff))
            assert found == labels, (ff, found)
            assert config['reaction_type'] == 'Fe oxidation (slab + O₂ gas)', ff


def test_feo_inputs_carry_no_label_note():
    _util.require_numpy()
    paths = [
        os.path.join(FIXTURES, 'ace_examples', 'regular_MD', 'run_md.lammps'),
        os.path.join(FIXTURES, 'spce_water', 'in.spce'),
    ]
    with tempfile.TemporaryDirectory() as tmp:
        paths += [_generated(tmp, ff) for ff in ('ace', 'reaxff2010')]
        paths.append(_input(os.path.join(tmp, 'kw.in'), KEYWORDS))
        for path in paths:
            _, config = _labels(path)
            assert config.get('label_notes') == [], (path, config.get('label_notes'))


def test_feo_fixture_logs_keep_their_stage_names():
    _util.require_numpy()
    from lammpkeeper.post.parsers import parse_log

    expected = {
        ('ace_examples', 'regular_MD'): ['init', 'equilibrate', 'minimize'],
        ('ace_examples', 'spin_equilibration_MD'): ['init', 'equilibrate', 'minimize'],
        ('spce_water',): ['init', 'minimize'],
    }
    for parts, names in expected.items():
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            log = parse_log(os.path.join(FIXTURES, *parts, 'log.lammps'))
        assert list(log['stage_times']) == names, (parts, list(log['stage_times']))


ARGON_LOG = """units metal
print "========== Stage 1: Energy Minimization =========="
minimize 1e-06 1e-08 1000 10000
Step Temp PotEng
0 90 -1.0
5 90 -1.1
Loop time of 1.5 on 1 procs for 5 steps with 4 atoms
print "========== Stage 2: NVT (5000 steps at 90 K) =========="
run 5000
Step Temp PotEng
0 90 -1.1
10 91 -1.1
Loop time of 2.5 on 1 procs for 10 steps with 4 atoms
print "========== Stage 3: NVE (10000 steps) =========="
run 10000
Step Temp PotEng
10 91 -1.1
20 92 -1.1
Loop time of 3.5 on 1 procs for 10 steps with 4 atoms
"""


def test_generic_log_stage_names_are_neutral_and_consumers_work():
    _util.require_numpy()
    from lammpkeeper.analysis.thermo import analyze_stage_performance
    from lammpkeeper.post.parsers import parse_log

    with tempfile.TemporaryDirectory() as tmp:
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            log = parse_log(_input(os.path.join(tmp, 'log.lammps'), ARGON_LOG))
        assert log is not None
        names = set(log['stage_times']) | set(log['stages'])
        assert not names & FEO_NAMES, names
        times = analyze_stage_performance(log)
        assert times and abs(sum(times.values()) - 7.5) < 1e-9, times
        if _util.have_module('matplotlib'):
            import matplotlib

            matplotlib.use('Agg')
            from lammpkeeper.post.plotting import plot_performance

            out = os.path.join(tmp, 'plots')
            os.makedirs(out)
            with contextlib.redirect_stdout(io.StringIO()):
                plot_performance(times, out)
            assert os.listdir(out)
