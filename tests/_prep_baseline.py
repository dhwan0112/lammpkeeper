import contextlib
import hashlib
import io
import os
import re
import stat
import tempfile

import _util

PRESETS = ('ace', 'reaxff2010', 'reaxff2015')
ROLES = ('input', 'runscript', 'regions', 'xyz', 'data')
DATA_XYZ = ('xyz', 'data')

CASES = {
    'A': {
        'attrs': {'nx': 4, 'ny': 4, 'nz': 8, 'n_o2': 4},
        'roles': ROLES,
    },
    'B': {
        'attrs': {
            'nx': 4,
            'ny': 4,
            'nz': 8,
            'n_o2': 4,
            'boundary': 'p p fs',
            'ncpus': 12,
            'ox_ps': 0.5,
            'temperature': 800,
        },
        'roles': ROLES,
    },
    'C': {
        'attrs': {'nx': 10, 'ny': 10, 'nz': 20, 'n_o2': 40},
        'roles': DATA_XYZ,
    },
}

VERSION_PLACEHOLDER = 'lammps-pre v<VERSION>'
BUILDER_PLACEHOLDER = '# Builder: <BUILDER> |'


def normalise(data):
    from lammps_pre import VERSION

    text = data.decode('utf-8')
    text = text.replace(f'lammps-pre v{VERSION}', VERSION_PLACEHOLDER)
    text = re.sub(
        r'^# Builder: [^|\n]*\|', BUILDER_PLACEHOLDER, text, flags=re.MULTILINE
    )
    return text.encode('utf-8')


def make_state(preset, case):
    from lammps_pre.state import PreState

    state = PreState()
    state.set_ff(preset)
    for key, value in CASES[case]['attrs'].items():
        setattr(state, key, value)
    return state


def render(preset, case, directory=None):
    _util.require_numpy()
    from lammps_pre.builders import build_all
    from lammps_pre.writers import get_filenames, write_all

    state = make_state(preset, case)
    names = get_filenames(state)
    with contextlib.redirect_stdout(io.StringIO()):
        build = build_all(state)
        with contextlib.ExitStack() as stack:
            if directory is None:
                directory = stack.enter_context(tempfile.TemporaryDirectory())
            write_all(build, state, directory)
            out = {}
            for role in CASES[case]['roles']:
                path = os.path.join(directory, names[role])
                with open(path, 'rb') as f:
                    raw = f.read()
                out[role] = {
                    'name': names[role],
                    'sha256': hashlib.sha256(normalise(raw)).hexdigest(),
                    'size': len(raw),
                    'mode': stat.S_IMODE(os.stat(path).st_mode),
                }
    return out


def render_all():
    return {
        (preset, case): render(preset, case) for preset in PRESETS for case in CASES
    }
