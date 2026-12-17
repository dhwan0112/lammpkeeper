import contextlib
import io

from lammps_pre.state import PreState
from lammps_pre.templates import check_boundary, render_input_script

REJECTED = {
    'p p p': 'nonperiodic z',
    'p p pp': 'not a LAMMPS boundary style',
    'f p f': 'periodic x and y',
    'p s f': 'periodic x and y',
    'p p': 'three fields',
    'p p f f': 'three fields',
    'p p x': 'not a LAMMPS boundary style',
    'p p pf': 'not a LAMMPS boundary style',
    'p p fsm': 'not a LAMMPS boundary style',
}


def _rejects(call, needle):
    try:
        call()
    except ValueError as exc:
        assert needle in str(exc), str(exc)
    else:
        raise AssertionError('accepted an incompatible boundary')


def test_default_protocol_is_unchanged():
    for forcefield in ('ace', 'reaxff2010', 'reaxff2015'):
        state = PreState()
        state.set_ff(forcefield)
        assert state.boundary == 'p p f'
        text = render_input_script(None, state)
        assert '\nboundary        p p f\n' in text, forcefield


def test_nonperiodic_z_styles_are_accepted():
    for text in ('p p f', 'p p s', 'p p m', 'p p fs', 'p p sm', '  p  p   f '):
        assert check_boundary(text) == ' '.join(text.split())


def test_incompatible_boundaries_are_rejected_before_rendering():
    for text, needle in REJECTED.items():
        _rejects(lambda: check_boundary(text), needle)
        state = PreState()
        state.set_ff('ace')
        state.boundary = text
        _rejects(lambda: render_input_script(None, state), needle)


def test_set_boundary_rejects_and_keeps_the_previous_value():
    from lammps_pre.shell import LammpsPreShell

    shell = LammpsPreShell()
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        shell.onecmd('set boundary p p s')
    assert shell.state.boundary == 'p p s'
    for text in ('p p p', 'f p f', 'p p'):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            shell.onecmd(f'set boundary {text}')
        assert shell.state.boundary == 'p p s', text
        assert shell.last_command_failed, text
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        shell.onecmd('set boundary "p p m"')
    assert shell.state.boundary == 'p p m'
