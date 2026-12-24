import importlib
from typing import Protocol


class RecipeError(ValueError):
    pass


class UnsupportedForceField(RecipeError):
    pass


class Recipe(Protocol):
    name: str
    domain: str
    families: tuple
    supports_matrix: bool
    uses_state: bool

    def config_parameters(self, recipe_config): ...

    def check_forcefield(self, ff): ...

    def parameters(self, config=None): ...

    def build(self, params, ff): ...

    def filenames(self, ff): ...

    def render_input(self, build, params, ff): ...

    def render_run_script(self, build, params, ff): ...

    def manifest_system(self, build, params, ff): ...


BUILTIN_MODULES = {
    'fe_oxidation': 'lammpkeeper.domains.fe_oxidation.prep_recipe',
    'generic_md': 'lammpkeeper.prep.recipes.generic_md',
}
_REGISTERED = {}


def ensure_family(recipe, ff):
    if ff.family not in recipe.families:
        raise UnsupportedForceField(
            f'recipe {recipe.name!r} does not support force field {ff.name!r} '
            f'(family {ff.family!r}); supported families: {list(recipe.families)}'
        )


def register(recipe):
    name = recipe.name
    known = _REGISTERED.get(name)
    if known is not None and known is not recipe:
        raise RecipeError(f'recipe {name!r} is already registered')
    _REGISTERED[name] = recipe
    return recipe


def recipe_names():
    return sorted(set(_REGISTERED) | set(BUILTIN_MODULES))


def get_recipe(name):
    key = name.lower() if isinstance(name, str) else name
    if key not in _REGISTERED and key in BUILTIN_MODULES:
        importlib.import_module(BUILTIN_MODULES[key])
    recipe = _REGISTERED.get(key)
    if recipe is None:
        raise RecipeError(
            f'unknown recipe {name!r}; known recipes: {", ".join(recipe_names())}'
        )
    return recipe
