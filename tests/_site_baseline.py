import contextlib
import copy
import hashlib
import io
import json
import os
import tempfile

import _prep_baseline
import _util

DOCS = os.path.join(_util.REPO_ROOT, 'docs', 'examples')
ARGON_CONFIG = os.path.join(DOCS, 'argon_box.json')
ARGON_FF = os.path.join(DOCS, 'forcefields', 'lj_argon.json')
PRESET = 'ace'
CASE = 'A'

OVERRIDES = {
    'default': {},
    'queue': {'queue': 'otherq'},
    'ncpus': {'ncpus': 16},
    'walltime_hr': {'walltime_hr': 24},
    'memory_gb': {'memory_gb': 32},
    'job_name': {'job_name': 'custom_job'},
    'modules_one': {'modules': ['foo/1.0']},
    'modules_three': {
        'modules': ['gcc/11.2.0', 'openmpi/4.1.5', 'lammps/2Aug2023'],
    },
    'lammps_bin': {'lammps_bin': '/opt/other/lmp'},
}
ROUTES = ('state', 'config')


def digest(data):
    return hashlib.sha256(data).hexdigest()


def state_for(case):
    state = _prep_baseline.make_state(PRESET, CASE)
    for key, value in OVERRIDES[case].items():
        setattr(state, key, copy.deepcopy(value))
    return state


def shared_build():
    _util.require_numpy()
    from lammps_pre.builders import build_all

    with contextlib.redirect_stdout(io.StringIO()):
        return build_all(_prep_baseline.make_state(PRESET, CASE))


def _read_runscript(directory):
    with open(os.path.join(directory, 'run.sh'), 'rb') as handle:
        return handle.read()


def render_state(case, build=None):
    _util.require_numpy()
    from lammps_pre.writers import write_all

    state = state_for(case)
    build = shared_build() if build is None else build
    with tempfile.TemporaryDirectory() as tmp:
        with contextlib.redirect_stdout(io.StringIO()):
            write_all(build, state, tmp)
        return _read_runscript(tmp)


def _cli(argv):
    from lammps_pre.cli import main

    out = io.StringIO()
    code = 0
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        try:
            main(argv)
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue()


def _write_json(directory, name, data):
    path = os.path.join(directory, name)
    with open(path, 'w', encoding='utf-8') as handle:
        json.dump(data, handle)
    return path


def config_for(case):
    parameters = dict(_prep_baseline.CASES[CASE]['attrs'])
    parameters.update(copy.deepcopy(OVERRIDES[case]))
    return {
        'schema_version': 1,
        'recipe': 'fe_oxidation',
        'forcefield': PRESET,
        'parameters': parameters,
    }


def render_config(case):
    _util.require_numpy()
    with tempfile.TemporaryDirectory() as tmp:
        path = _write_json(tmp, 'run.json', config_for(case))
        out = os.path.join(tmp, 'out')
        code, text = _cli(['--config', path, '--write', out])
        if code != 0:
            raise AssertionError(f'config route for {case} failed ({code}):\n{text}')
        return _read_runscript(out)


def argon_config():
    with open(ARGON_CONFIG, 'r', encoding='utf-8') as handle:
        data = json.load(handle)
    data['ff_files'] = [ARGON_FF]
    return data


def render_argon():
    _util.require_numpy()
    with tempfile.TemporaryDirectory() as tmp:
        path = _write_json(tmp, 'argon.json', argon_config())
        out = os.path.join(tmp, 'out')
        code, text = _cli(['--config', path, '--write', out])
        if code != 0:
            raise AssertionError(f'argon route failed ({code}):\n{text}')
        return _read_runscript(out)
