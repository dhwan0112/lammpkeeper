import contextlib
import io
import itertools
import re

import _util

LAMMPS_MEASURED = {
    1: (48271, 69621, 40692, 39373),
    12345: (595905495, 859471245, 502342740, 486059685),
    2147483646: (2147435376, 2147414026, 2147442955, 2147444274),
    2147483647: (48271, 69621, 40692, 39373),
}

LEGACY_SEEDS = ('12345', '48271', '482793', '98765')


def _ace_input(velocity_seed=None):
    from lammps_pre.builders import build_all
    from lammps_pre.state import PreState
    from lammps_pre.templates import render_input_script

    s = PreState()
    s.set_ff('ace')
    s.nx, s.ny, s.nz = 4, 4, 8
    s.n_o2 = 4
    if velocity_seed is not None:
        s.velocity_seed = velocity_seed
    with contextlib.redirect_stdout(io.StringIO()):
        build = build_all(s)
    return render_input_script(build, s)


def _evaluate(formula, seed):
    text = formula.replace('${SEED}', str(seed))
    assert re.fullmatch(r'[0-9()+\-*%]+', text), text
    value = eval(text.replace('%', ' % '))
    return int(value)


def _seed_variables(text):
    found = {}
    for line in text.splitlines():
        match = re.match(r'variable\s+(seed_\w+)\s+equal\s+(\S+)$', line)
        if match:
            found[match.group(1)] = match.group(2)
    return found


def test_ace_protocol_seeds_follow_seed_variable():
    _util.require_numpy()
    from lammps_pre.templates import ACE_SEED_STREAMS

    text = _ace_input()
    names = [name for name, _ in ACE_SEED_STREAMS]
    variables = _seed_variables(text)
    assert sorted(variables) == sorted(names), variables
    expectations = {
        'set             type 1 type/fraction 2 1.0 ${seed_spin_init}',
        'set             group g_fe_mobile type/fraction 1 0.5 ${seed_spin_mobile}',
        'velocity        g_mobile create ${T} ${seed_spin_velocity} dist gaussian',
        'velocity        g_mobile create ${T} ${SEED} dist gaussian',
    }
    lines = set(text.splitlines())
    assert expectations <= lines, expectations - lines
    swap = [line for line in text.splitlines() if 'atom/swap' in line]
    assert len(swap) == 1 and '${seed_mc_swap}' in swap[0], swap
    for line in text.splitlines():
        if line.startswith(('set ', 'velocity ', 'fix ')):
            for legacy in LEGACY_SEEDS:
                assert legacy not in line.split(), line


def test_derived_seeds_match_lammps_evaluation():
    _util.require_numpy()
    from lammps_pre.templates import ACE_SEED_STREAMS, derived_seed

    variables = _seed_variables(_ace_input())
    for seed, measured in LAMMPS_MEASURED.items():
        rendered = tuple(
            _evaluate(variables[name], seed) for name, _ in ACE_SEED_STREAMS
        )
        computed = tuple(
            derived_seed(seed, multiplier) for _, multiplier in ACE_SEED_STREAMS
        )
        assert rendered == measured == computed, (seed, rendered, computed, measured)


def test_derived_seeds_are_valid_distinct_and_differ_from_seed():
    from lammps_pre.templates import ACE_SEED_STREAMS, SEED_PRIME, derived_seed

    multipliers = [multiplier for _, multiplier in ACE_SEED_STREAMS]
    samples = itertools.chain(
        range(1, 2000),
        range(SEED_PRIME - 2000, SEED_PRIME + 1),
        (153391689 * k for k in range(1, 14)),
        (2**k for k in range(31)),
    )
    for seed in samples:
        values = [derived_seed(seed, multiplier) for multiplier in multipliers]
        assert all(1 <= value <= SEED_PRIME - 1 for value in values), (seed, values)
        assert len(set(values)) == len(values), (seed, values)
        if seed < SEED_PRIME:
            assert seed not in values, (seed, values)


def test_velocity_seed_changes_every_protocol_seed_value():
    _util.require_numpy()
    from lammps_pre.templates import ACE_SEED_STREAMS, derived_seed

    first = [derived_seed(101, multiplier) for _, multiplier in ACE_SEED_STREAMS]
    second = [derived_seed(102, multiplier) for _, multiplier in ACE_SEED_STREAMS]
    assert all(a != b for a, b in zip(first, second)), (first, second)
    text = _ace_input(velocity_seed=777)
    assert 'variable        SEED     index 777' in text.splitlines()
