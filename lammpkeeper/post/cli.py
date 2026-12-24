import argparse
import shlex

from lammpkeeper.post import VERSION
from lammpkeeper.post.display import C


def main(argv=None):
    parser = argparse.ArgumentParser(
        description='LAMMPS-POST: Post-Processing Interactive CLI'
    )

    parser.add_argument(
        '--dump', help='Pre-load a dump/trajectory file (.dump or .lammpstrj)'
    )
    parser.add_argument('--log', help='Pre-load a LAMMPS log file')
    parser.add_argument('--data', help='Pre-load a LAMMPS data file (final structure)')
    parser.add_argument(
        '--input',
        help='Pre-load a LAMMPS input script for explicit run metadata '
        '(pair_style, units, timestep, boundary); loaded before the other files',
    )
    parser.add_argument(
        '--output',
        default='./lammps-post_output',
        help='Output directory for plots and exports (default: ./lammps-post_output)',
    )
    parser.add_argument(
        '--max-frames',
        type=int,
        default=None,
        help='Maximum number of frames to load from dump file',
    )

    parser.add_argument(
        '--analyze',
        nargs='?',
        const='all',
        default=None,
        help='Run analysis without entering shell (default: all)',
    )
    parser.add_argument(
        '--plot',
        nargs='?',
        const='all',
        default=None,
        help='Generate plots without entering shell (default: all)',
    )
    parser.add_argument(
        '--find',
        nargs='?',
        const='.',
        default=None,
        help='Search for LAMMPS files (default: current directory)',
    )

    parser.add_argument(
        '--theme',
        choices=['default', 'publication', 'presentation'],
        default=None,
        help='Plot theme preset',
    )
    parser.add_argument(
        '--format',
        choices=['png', 'pdf', 'svg', 'both'],
        default=None,
        dest='save_format',
        help='Output file format',
    )
    parser.add_argument('--dpi', type=int, default=None, help='Plot resolution (DPI)')

    parser.add_argument(
        '--batch', help='Execute commands from a script file (non-interactive)'
    )
    parser.add_argument('--version', action='version', version=f'lammps-post {VERSION}')

    args = parser.parse_args(argv)

    if args.batch is not None and (args.analyze is not None or args.plot is not None):
        parser.error('--batch cannot be combined with --analyze or --plot')

    if args.batch is not None and not args.batch.strip():
        parser.error('--batch requires a script path')

    from lammpkeeper.post.shell import LammpsPostShell

    shell = LammpsPostShell()
    shell.state.output_dir = args.output
    one_shot = args.analyze is not None or args.plot is not None
    shell.noninteractive = one_shot or args.batch is not None or args.find is not None

    if args.theme:
        shell.onecmd(f'set theme {args.theme}')
    if args.save_format:
        shell.onecmd(f'set save_format {args.save_format}')
    if args.dpi is not None:
        shell.onecmd(f'set dpi {args.dpi}')
    if shell.command_failures:
        raise SystemExit(1)

    if args.find is not None:
        shell.require_find_match = True
        shell.onecmd(f'find {shlex.quote(args.find)}')
        if shell.command_failures:
            raise SystemExit(1)
        return

    max_arg = f' --max {args.max_frames}' if args.max_frames is not None else ''
    if args.input:
        shell.onecmd(f'load input {shlex.quote(args.input)}')
    if args.dump:
        shell.onecmd(f'load dump {shlex.quote(args.dump)}{max_arg}')
    if args.log:
        shell.onecmd(f'load log {shlex.quote(args.log)}')
    if args.data:
        shell.onecmd(f'load data {shlex.quote(args.data)}')

    if shell.command_failures:
        raise SystemExit(1)

    if args.analyze is not None:
        shell.onecmd(f'analyze {args.analyze}')
    if args.plot is not None:
        shell.onecmd(f'plot {args.plot}')

    if one_shot:
        if shell.command_failures:
            raise SystemExit(1)
        return

    if args.batch:
        try:
            with open(args.batch) as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith('#'):
                        print(f"{shell.prompt}{line}")
                        if shell.onecmd(line):
                            break
        except OSError as exc:
            print(C.err(f'  {exc}'))
            raise SystemExit(1) from exc
        if shell.command_failures:
            raise SystemExit(1)
        return

    try:
        shell.cmdloop()
    except KeyboardInterrupt:
        print(f"\n\n  {C.dim('Interrupted. Goodbye!')}\n")


if __name__ == '__main__':
    main()
