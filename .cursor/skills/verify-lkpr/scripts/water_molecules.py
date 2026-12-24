import contextlib
import io
import shlex
import sys
import warnings
from pathlib import Path

from lammpkeeper.analysis.molecules import analyze_molecules
from lammps_post.shell import LammpsPostShell
from lammps_post.state import SessionState

N_MOLECULES = 216
BOND_CUTOFF_A = 1.2


def load(directory):
    shell = LammpsPostShell.__new__(LammpsPostShell)
    shell.state = SessionState()
    shell.noninteractive = True
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        with contextlib.redirect_stdout(io.StringIO()):
            shell.do_load(f'input {shlex.quote(str(directory / "in.spce"))}')
            shell.do_load(f'data {shlex.quote(str(directory / "data.spce"))}')
            shell.do_load(
                f'dump {shlex.quote(str(directory / "traj.dump"))} --all-columns'
            )
    return shell.state


def main(directory):
    state = load(Path(directory))
    species = {name: {kind} for kind, name in state.atom_types.items()}
    if set(species) != {'O', 'H'}:
        print(f'FAIL species from metadata are {sorted(species)}, expected H and O')
        return 1
    result = analyze_molecules(
        state.dump_frames,
        state.dump_col_idx,
        species,
        {('O', 'H'): BOND_CUTOFF_A},
        dt_fs=state.dt_fs,
        pbc=state.pbc,
    )
    water = (('H', 2), ('O', 1))
    ci = state.dump_col_idx
    bad = 0
    for index, frame in enumerate(state.dump_frames):
        reference = {
            int(i): int(m)
            for i, m in zip(frame['atoms'][:, ci['id']], frame['atoms'][:, ci['mol']])
        }
        found = result['molecule_by_id'][index]
        relabel = {}
        consistent = set(found) == set(reference) and all(
            relabel.setdefault(label, reference[atom]) == reference[atom]
            for atom, label in found.items()
        )
        count = int(result['n_molecules'][index])
        composition = int(result['composition_counts'][water][index])
        if not (
            consistent
            and count == N_MOLECULES
            and composition == N_MOLECULES
            and len(set(relabel.values())) == N_MOLECULES
        ):
            bad += 1
            print(
                f'frame {index}: molecules={count} water={composition} mol_column_match={consistent}'
            )
    print(
        f'frames={len(state.dump_frames)} bad_frames={bad} molecules_per_frame={N_MOLECULES}'
    )
    return 1 if bad or not len(state.dump_frames) else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1]))
