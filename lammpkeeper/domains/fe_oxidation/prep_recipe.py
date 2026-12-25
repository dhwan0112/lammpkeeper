from lammpkeeper.domains.fe_oxidation.prep_builders import build_all, o2_band
from lammpkeeper.domains.fe_oxidation.prep_state import PreState
from lammpkeeper.domains.fe_oxidation.prep_templates import (
    render_input_script,
    render_run_script,
)
from lammpkeeper.domains.fe_oxidation.prep_writers import filenames_for_family
from lammpkeeper.prep.config import COMMON_KEYS, finite_number
from lammpkeeper.prep.recipe import RecipeError, ensure_family, register

RESERVED_PARAMETERS = ('forcefield', 'build_result')
POSITIVE_INTEGERS = (
    'nx',
    'ny',
    'nz',
    'n_fixed_layers',
    'n_thermostat_layers',
    'temperature',
    'ncpus',
    'memory_gb',
    'walltime_hr',
)
NONNEGATIVE_INTEGERS = ('n_o2',)
POSITIVE_NUMBERS = ('vacuum', 'a_fe', 'o2_bond', 'o2_separation')
NONNEGATIVE_NUMBERS = ('eq_ps', 'ox_ps', 'spin_ps')
SURFACES = ('100', '110', '111')
MANIFEST_PARAMETERS = (
    'surface',
    'nx',
    'ny',
    'nz',
    'a_fe',
    'n_o2',
    'o2_bond',
    'o2_separation',
    'vacuum',
    'n_fixed_layers',
    'n_thermostat_layers',
    'temperature',
    'mc_every',
    'mc_n',
)


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def check_parameter(key, value, default):
    if isinstance(default, bool):
        ok = isinstance(value, bool)
    elif isinstance(default, str):
        ok = isinstance(value, str)
    elif isinstance(default, list):
        ok = isinstance(value, list) and all(isinstance(x, str) for x in value)
    elif isinstance(default, int):
        ok = _is_int(value)
    elif isinstance(default, float):
        ok = finite_number(value)
    else:
        ok = finite_number(value) or isinstance(value, str)
    if not ok:
        raise RecipeError(
            f'parameter {key!r}: {value!r} has the wrong type (default {default!r})'
        )
    if key in POSITIVE_INTEGERS and (not _is_int(value) or value < 1):
        raise RecipeError(f'parameter {key!r} must be a positive integer')
    if key in NONNEGATIVE_INTEGERS and (not _is_int(value) or value < 0):
        raise RecipeError(f'parameter {key!r} must be a nonnegative integer')
    if key in POSITIVE_NUMBERS and not (finite_number(value) and value > 0):
        raise RecipeError(f'parameter {key!r} must be finite and positive')
    if key in NONNEGATIVE_NUMBERS and not (finite_number(value) and value >= 0):
        raise RecipeError(f'parameter {key!r} must be finite and nonnegative')
    if key == 'surface' and value not in SURFACES:
        raise RecipeError(f'parameter {key!r} must be one of {list(SURFACES)}')
    if key == 'seed' and not (_is_int(value) and value >= 0):
        raise RecipeError(f'parameter {key!r} must be a nonnegative integer')
    if key == 'velocity_seed' and not (_is_int(value) and 1 <= value <= 2147483647):
        raise RecipeError(f'parameter {key!r} must be an integer from 1 to 2147483647')


def parameter_names():
    return tuple(
        key
        for key in vars(PreState())
        if not key.startswith('_') and key not in RESERVED_PARAMETERS
    )


class FeOxidationRecipe:
    name = 'fe_oxidation'
    domain = 'fe_oxidation'
    families = ('ace', 'reaxff')
    uses_state = True

    def check_forcefield(self, ff):
        ensure_family(self, ff)

    supports_matrix = True

    def config_parameters(self, recipe_config):
        unknown = sorted(set(recipe_config) - {'parameters'})
        if unknown:
            common = ', '.join(COMMON_KEYS[:-1]) + f' and {COMMON_KEYS[-1]}'
            raise RecipeError(
                f'recipe {self.name!r}: unknown config keys {unknown}; the recipe '
                f"reads only 'parameters' besides {common}"
            )
        parameters = recipe_config.get('parameters', {})
        if not isinstance(parameters, dict):
            raise RecipeError(f'recipe {self.name!r}: parameters must be an object')
        return parameters

    def apply(self, params, config):
        allowed = parameter_names()
        reference = PreState()
        for key, value in config.items():
            if key not in allowed:
                raise RecipeError(
                    f'recipe {self.name!r}: unknown parameter {key!r}; '
                    f'parameters are {list(allowed)}'
                )
            check_parameter(key, value, getattr(reference, key))
        for key, value in config.items():
            setattr(params, key, value)
        return params

    def parameters(self, config=None):
        return self.apply(PreState(), config or {})

    def bind(self, params, ff):
        self.check_forcefield(ff)
        if params.ff_entry is not ff:
            params.set_ff_entry(ff)
        return params

    def build(self, params, ff):
        return build_all(self.bind(params, ff))

    def filenames(self, ff):
        self.check_forcefield(ff)
        return filenames_for_family(ff.family)

    def render_input(self, build, params, ff):
        return render_input_script(build, self.bind(params, ff))

    def render_run_script(self, build, params, ff):
        return render_run_script(build, self.bind(params, ff))

    def manifest_system(self, build, params, ff):
        z_lo, z_hi = o2_band(build.regions, params.vacuum)
        xlo, xhi, ylo, yhi = build.box[:4]
        parameters = {key: getattr(params, key) for key in MANIFEST_PARAMETERS}
        parameters['eq_ps'] = params.get_eq_ps()
        parameters['ox_ps'] = params.get_ox_ps()
        parameters['spin_ps'] = params.get_spin_ps()
        return {
            'recipe': self.name,
            'builder': build.builder,
            'seed': params.seed,
            'placement': [
                {
                    'species': 'O2',
                    'template': {
                        'kind': 'diatomic',
                        'labels': ['O', 'O'],
                        'bond': params.o2_bond,
                    },
                    'count': params.n_o2,
                    'region': [[xlo, xhi], [ylo, yhi], [z_lo, z_hi]],
                    'min_distance': params.o2_separation,
                    'seed': params.seed,
                    'orientation': 'random',
                }
            ],
            'parameters': parameters,
            'seeds': {'structure': params.seed, 'velocity': params.velocity_seed},
        }


RECIPE = register(FeOxidationRecipe())
