from lammpkeeper.domains.fe_oxidation.prep_builders import build_all
from lammpkeeper.domains.fe_oxidation.prep_state import PreState
from lammpkeeper.domains.fe_oxidation.prep_templates import (
    render_input_script,
    render_run_script,
)
from lammpkeeper.domains.fe_oxidation.prep_writers import filenames_for_family
from lammpkeeper.prep.recipe import RecipeError, ensure_family, register

RESERVED_PARAMETERS = ('forcefield', 'build_result')


def parameter_names():
    return tuple(
        key
        for key in vars(PreState())
        if not key.startswith('_') and key not in RESERVED_PARAMETERS
    )


class FeOxidationRecipe:
    name = 'fe_oxidation'
    families = ('ace', 'reaxff')

    def check_forcefield(self, ff):
        ensure_family(self, ff)

    def parameters(self, config=None):
        params = PreState()
        allowed = parameter_names()
        for key, value in (config or {}).items():
            if key not in allowed:
                raise RecipeError(
                    f'recipe {self.name!r}: unknown parameter {key!r}; '
                    f'parameters are {list(allowed)}'
                )
            setattr(params, key, value)
        return params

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


RECIPE = register(FeOxidationRecipe())
