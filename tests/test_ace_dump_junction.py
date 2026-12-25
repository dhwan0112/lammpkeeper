import contextlib
import io
import itertools
import re

import _util

DELAY_PATTERN = re.compile(r'\bdelay (\$\(step\+\(step%(\d+)==0\)\))')

MEASURED = (
    (2, 5, 40, 10, 20, [40, 42, 44, 46, 48, 50, 55, 60, 65, 70]),
    (3, 5, 40, 10, 20, [42, 45, 48, 50, 55, 60, 65, 70]),
)


def _ace_input(dense=None, interval=None):
    from lammps_pre.builders import build_all
    from lammps_pre.state import PreState
    from lammps_pre.templates import render_input_script

    s = PreState()
    s.set_ff('ace')
    s.nx, s.ny, s.nz = 4, 4, 8
    s.n_o2 = 4
    if dense is not None:
        s.dump_dense_interval = dense
    if interval is not None:
        s.dump_interval = interval
    with contextlib.redirect_stdout(io.StringIO()):
        build = build_all(s)
    return render_input_script(build, s)


def _dump_modify(text, name):
    lines = [
        line
        for line in text.splitlines()
        if line.startswith('dump_modify') and line.split()[1] == name
    ]
    assert len(lines) == 1, lines
    return lines[0]


def _delay_value(line, step):
    match = DELAY_PATTERN.search(line)
    assert match, line
    expression = match.group(1)[2:-1]
    assert re.fullmatch(r'step\+\(step%\d+==0\)', expression), expression
    return step + (step % int(match.group(2)) == 0)


def simulate(segments, start):
    step = start
    written = []
    for interval, delay, length in segments:
        if step % interval == 0 and step >= delay:
            written.append(step)
        for _ in range(length):
            step += 1
            if step % interval == 0 and step >= delay:
                written.append(step)
    return written


def _run(dense, interval, start, dense_len, remain, delay_of):
    junction = start + dense_len
    return simulate(
        [(dense, 0, dense_len), (interval, delay_of(junction), remain)], start
    )


def _expected(dense, interval, start, dense_len, remain):
    junction = start + dense_len
    first = range(start + (-start) % dense, junction + 1, dense)
    second = range(junction + (-junction) % interval, junction + remain + 1, interval)
    return sorted(set(first) | set(second))


def test_ace_input_delays_stage_3b_dump_by_the_dense_interval():
    _util.require_numpy()
    for dense, interval in ((None, None), (250, 700), (3, 5)):
        text = _ace_input(dense, interval)
        line = _dump_modify(text, 'traj_ox2')
        match = DELAY_PATTERN.search(line)
        assert match, line
        assert int(match.group(2)) == (500 if dense is None else dense), line
        assert line.rstrip().endswith('append yes'), line
        assert 'delay' not in _dump_modify(text, 'traj_ox')
        assert 'delay' not in _dump_modify(text, 'traj')


def test_reaxff_input_has_no_second_oxidation_dump():
    _util.require_numpy()
    from lammps_pre.builders import build_all
    from lammps_pre.state import PreState
    from lammps_pre.templates import render_input_script

    for preset in ('reaxff2010', 'reaxff2015'):
        s = PreState()
        s.set_ff(preset)
        s.nx, s.ny, s.nz = 4, 4, 8
        s.n_o2 = 4
        with contextlib.redirect_stdout(io.StringIO()):
            build = build_all(s)
        text = render_input_script(build, s)
        assert 'traj_ox' not in text
        assert not [
            line
            for line in text.splitlines()
            if line.startswith(('dump', 'undump')) and 'delay' in line
        ]


def test_simulated_dump_without_delay_repeats_the_junction_frame():
    frames = _run(2, 5, 40, 10, 20, lambda junction: 0)
    assert frames.count(50) == 2, frames


def test_measured_lammps_sequences():
    _util.require_numpy()
    for dense, interval, start, dense_len, remain, measured in MEASURED:
        line = _dump_modify(_ace_input(dense, interval), 'traj_ox2')
        frames = _run(
            dense,
            interval,
            start,
            dense_len,
            remain,
            lambda junction: _delay_value(line, junction),
        )
        assert frames == measured, (dense, interval, frames, measured)


def test_stage_3b_delay_gives_no_repeat_and_no_lost_frame():
    _util.require_numpy()
    lines = {}
    cases = itertools.product(
        (1, 2, 3, 4, 500, 750),
        (1, 2, 5, 7, 2000, 1500),
        (0, 1, 40, 680000 - 1000),
        (0, 1, 9, 10, 1000, 4999),
        (1, 20, 6000),
    )
    count = 0
    for dense, interval, start, dense_len, remain in cases:
        key = (dense, interval)
        if key not in lines:
            lines[key] = _dump_modify(_ace_input(dense, interval), 'traj_ox2')
        line = lines[key]
        frames = _run(
            dense,
            interval,
            start,
            dense_len,
            remain,
            lambda junction: _delay_value(line, junction),
        )
        assert frames == sorted(set(frames)), (
            dense,
            interval,
            start,
            dense_len,
            frames,
        )
        assert frames == _expected(dense, interval, start, dense_len, remain), (
            dense,
            interval,
            start,
            dense_len,
            remain,
            frames,
        )
        count += 1
    assert count == 6 * 6 * 4 * 6 * 3


def test_default_ace_junction_is_a_multiple_of_both_intervals():
    _util.require_numpy()
    line = _dump_modify(_ace_input(), 'traj_ox2')
    assert _delay_value(line, 680000) == 680001
    assert _delay_value(line, 680250) == 680250
    frames = _run(
        500, 2000, 679000, 1000, 4000, lambda junction: _delay_value(line, junction)
    )
    assert frames.count(680000) == 1, frames
    assert frames == _expected(500, 2000, 679000, 1000, 4000)
