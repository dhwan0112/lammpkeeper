import json
import math
import os

from lammpkeeper.prep.recipe import RecipeError

SCHEMA_VERSION = 1
COMMON_KEYS = (
    'schema_version',
    'recipe',
    'forcefield',
    'ff_files',
    'site',
    'site_files',
)
DEFAULT_RECIPE = 'fe_oxidation'


def _pairs(path):
    def hook(items):
        result = {}
        for key, value in items:
            if key in result:
                raise RecipeError(f'{path}: duplicate key {key!r}')
            result[key] = value
        return result

    return hook


def _constant(path):
    def hook(token):
        raise RecipeError(f'{path}: {token} is not valid JSON')

    return hook


def load_config(path):
    path = os.fspath(path)
    try:
        with open(path, 'r', encoding='utf-8') as handle:
            text = handle.read()
    except (OSError, UnicodeDecodeError) as exc:
        raise RecipeError(f'{path}: cannot read config file: {exc}') from None
    try:
        data = json.loads(
            text, object_pairs_hook=_pairs(path), parse_constant=_constant(path)
        )
    except json.JSONDecodeError as exc:
        raise RecipeError(f'{path}: invalid JSON: {exc}') from None
    if not isinstance(data, dict):
        raise RecipeError(f'{path}: the config must be a JSON object')
    version = data.get('schema_version')
    if isinstance(version, bool) or version != SCHEMA_VERSION:
        raise RecipeError(
            f'{path}: schema_version must be {SCHEMA_VERSION}, got {version!r}'
        )
    recipe = data.get('recipe', DEFAULT_RECIPE)
    if not isinstance(recipe, str) or not recipe.strip():
        raise RecipeError(f'{path}: recipe must be a nonblank string')
    forcefield = data.get('forcefield')
    if forcefield is not None and (
        not isinstance(forcefield, str) or not forcefield.strip()
    ):
        raise RecipeError(f'{path}: forcefield must be a nonblank string')
    files = data.get('ff_files', [])
    if not isinstance(files, list) or not all(
        isinstance(item, str) and item for item in files
    ):
        raise RecipeError(f'{path}: ff_files must be a list of file names')
    site = data.get('site')
    if site is not None and (not isinstance(site, str) or not site.strip()):
        raise RecipeError(f'{path}: site must be a nonblank string')
    site_files = data.get('site_files', [])
    if not isinstance(site_files, list) or not all(
        isinstance(item, str) and item for item in site_files
    ):
        raise RecipeError(f'{path}: site_files must be a list of file names')
    if site_files and site is None:
        raise RecipeError(
            f'{path}: site_files registers site profile files only; name the '
            f'profile with site'
        )
    base = os.path.dirname(os.path.abspath(path))
    return {
        'path': path,
        'recipe': recipe.lower(),
        'forcefield': forcefield,
        'ff_files': [
            item if os.path.isabs(item) else os.path.join(base, item) for item in files
        ],
        'site': site,
        'site_files': [
            item if os.path.isabs(item) else os.path.join(base, item)
            for item in site_files
        ],
        'recipe_config': {k: v for k, v in data.items() if k not in COMMON_KEYS},
    }


def finite_number(value):
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )
