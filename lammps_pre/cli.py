"""
Entry point for lammps-pre.

Supports four modes:
  1. Interactive (default): cmd.Cmd shell with tab completion
  2. One-shot: --build/--write/--preview flags
  3. Batch: --batch <script> executes commands from file
  4. Pre-configured: --ff/--temp/--o2 etc. set state before shell
"""

import argparse
import shlex

from lammps_pre import VERSION
from lammps_pre.display import C


def main(argv=None):
    """Apply CLI settings, then choose matrix, one-shot, batch, or shell mode.

    Matrix takes precedence over one-shot actions, which precede batch input.
    Commands share shell validation; failures raise SystemExit(1), including
    through legacy launchers that ignore return values. Paths and compound
    boundary values are shell-quoted before passing through shlex again.
    Batch quit/EOF stops command consumption rather than executing later lines.
    """
    parser = argparse.ArgumentParser(
        description='LAMMPS-PRE: Pre-Processing Interactive CLI'
    )

    # ── Quick setup flags ──
    parser.add_argument(
        '--ff',
        help='Force field selection (any registry name, see --ff-file)',
    )
    parser.add_argument('--temp', type=int, help='Temperature (K)')
    parser.add_argument('--o2', type=int, help='Number of O2 molecules')
    parser.add_argument('--slab', help='Supercell size (e.g., 10x10x20)')
    parser.add_argument('--surface', choices=['100', '110', '111'], help='Miller index')
    parser.add_argument('--boundary', help='Boundary conditions (e.g., "p p f")')
    parser.add_argument('--seed', type=int, help='Structure generation seed')

    parser.add_argument(
        '--ff-file',
        action='append',
        default=[],
        metavar='PATH',
        help='Force-field JSON file to register (repeatable; LKPR_FF_PATH adds directories)',
    )
    parser.add_argument(
        '--recipe', help='Recipe name (default: fe_oxidation)', metavar='NAME'
    )
    parser.add_argument(
        '--config',
        metavar='FILE',
        help='JSON run configuration (cannot be combined with --ff, --temp, --o2, '
        '--slab, --surface, --boundary, --seed or --matrix)',
    )

    parser.add_argument(
        '--manifest',
        action='store_true',
        help='Also write lkpr-run.json (species groups, placement, hashes) with --write',
    )

    # ── Action flags ──
    parser.add_argument(
        '--build', action='store_true', help='Build structure from settings'
    )
    parser.add_argument(
        '--write',
        nargs='?',
        const='.',
        default=None,
        help='Write output files to directory',
    )
    parser.add_argument(
        '--preview', action='store_true', help='Show configuration summary'
    )

    # ── Batch & Matrix ──
    parser.add_argument('--batch', help='Execute commands from script file')
    parser.add_argument(
        '--matrix',
        help='Generate temp/O2 matrix (e.g., "temps=300,500,800 o2=40,100,200")',
    )

    # ── Meta ──
    parser.add_argument('--version', action='version', version=f'lammps-pre {VERSION}')

    args = parser.parse_args(argv)

    if args.batch is not None and (
        args.build or args.write is not None or args.preview or args.matrix
    ):
        parser.error(
            '--batch cannot be combined with --build, --write, --preview or --matrix'
        )

    quick = {
        '--ff': args.ff,
        '--temp': args.temp,
        '--o2': args.o2,
        '--slab': args.slab,
        '--surface': args.surface,
        '--boundary': args.boundary,
        '--seed': args.seed,
        '--matrix': args.matrix,
    }
    if args.manifest and args.matrix:
        parser.error('--manifest cannot be combined with --matrix')
    if args.config is not None:
        mixed = [flag for flag, value in quick.items() if value is not None]
        if mixed:
            parser.error(f"--config cannot be combined with {', '.join(mixed)}")

    from lammpkeeper.forcefields import ForceFieldError, build_registry
    from lammpkeeper.prep.recipe import RecipeError, get_recipe

    try:
        registry = build_registry(args.ff_file)
    except ForceFieldError as exc:
        parser.error(f'--ff-file: {exc}')
    recipe = None
    try:
        if args.recipe is not None:
            recipe = get_recipe(args.recipe)
    except RecipeError as exc:
        parser.error(f'--recipe: {exc}')
    if args.config is not None:
        from lammpkeeper.prep.config import load_config

        try:
            config = load_config(args.config)
            config_recipe = get_recipe(config['recipe'])
        except RecipeError as exc:
            parser.error(f'--config: {exc}')
        if recipe is not None and recipe is not config_recipe:
            parser.error(
                f'--recipe {recipe.name} does not match the recipe '
                f'{config_recipe.name} of {args.config}'
            )
        recipe = config_recipe
    if args.ff is not None and args.ff.lower() not in registry.known_names():
        parser.error(
            f"argument --ff: invalid choice: {args.ff!r} "
            f"(choose from {', '.join(registry.known_names())})"
        )
    if recipe is not None and not recipe.supports_matrix:
        rejected = [f for f in ('--o2', '--matrix') if quick[f] is not None]
        if rejected:
            parser.error(
                f"{', '.join(rejected)} apply to the fe_oxidation recipe only "
                f'(recipe {recipe.name})'
            )
    if recipe is not None and not getattr(recipe, 'uses_state', True):
        rejected = [
            flag
            for flag, value in quick.items()
            if value is not None and flag not in ('--ff', '--o2', '--matrix')
        ]
        if rejected:
            parser.error(
                f"{', '.join(rejected)} apply to the fe_oxidation recipe only "
                f'(recipe {recipe.name}); set them in the config file'
            )

    # Lazy import
    from lammps_pre.shell import LammpsPreShell

    shell = LammpsPreShell()
    shell.noninteractive = bool(
        args.batch
        or args.matrix
        or args.build
        or args.write is not None
        or args.preview
    )

    def run(command):
        """Execute one shell command, preserving stop signals and failing fast.

        A truthy result means quit, not failure; the separate failure flag is
        what makes malformed setup and generation fail noninteractive callers.
        """
        stop = shell.onecmd(command)
        if shell.last_command_failed:
            # Legacy entrypoints call main() without sys.exit(main()), so errors
            # must raise rather than merely return an ignored numeric status.
            raise SystemExit(1)
        return stop

    # ── Apply quick setup flags ──
    if args.manifest:
        run('set manifest on')
    for path in args.ff_file:
        run(f'load ff {shlex.quote(path)}')
    if args.recipe is not None:
        run(f'set recipe {shlex.quote(args.recipe)}')
    if args.config is not None:
        run(f'config {shlex.quote(args.config)}')
    if args.ff:
        run(f'set ff {args.ff}')
    if args.temp is not None:
        run(f'set temperature {args.temp}')
    if args.o2 is not None:
        run(f'set o2 {args.o2}')
    if args.slab:
        run(f'set slab {shlex.quote(args.slab)}')
    if args.surface:
        run(f'set surface {args.surface}')
    if args.boundary:
        run(f'set boundary {shlex.quote(args.boundary)}')
    if args.seed is not None:
        run(f'set seed {args.seed}')

    # ── Matrix mode ──
    if args.matrix:
        # Parse: "temps=300,500,800 o2=40,100,200"
        matrix_args = args.matrix
        if args.write is not None:
            matrix_args += f' output={shlex.quote(args.write)}'
        run(f'matrix {matrix_args}')
        return

    # ── One-shot mode ──
    one_shot = args.build or args.write is not None or args.preview

    if args.build or args.write is not None:
        run('build')

    if args.write is not None:
        run(f'set output {shlex.quote(args.write)}')
        run('write all')

    if args.preview:
        run('show')

    if one_shot:
        return

    # ── Batch mode ──
    if args.batch:
        try:
            with open(args.batch) as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith('#'):
                        print(f"{shell.prompt}{line}")
                        if run(line):
                            break
        except OSError as exc:
            print(C.err(f'  Error: {exc}'))
            raise SystemExit(1) from exc
        return

    # ── Interactive mode ──
    try:
        shell.cmdloop()
    except KeyboardInterrupt:
        print(f"\n\n  {C.dim('Interrupted. Goodbye!')}\n")


if __name__ == '__main__':
    main()
