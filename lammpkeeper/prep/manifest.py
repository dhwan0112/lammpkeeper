import hashlib
import json
import os
import re
import subprocess

from lammpkeeper import VERSION
from lammpkeeper.prep.recipe import RecipeError

MANIFEST_NAME = 'lkpr-run.json'
SCHEMA_VERSION = 1
ENV_COMMIT = 'LKPR_COMMIT'
PACKAGE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GIT_TIMEOUT_S = 10
COMMIT_PATTERN = re.compile(r'[0-9a-f]{40}')


def file_sha256(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def _git(*args):
    try:
        done = subprocess.run(
            ['git', '-C', PACKAGE_DIR, *args],
            capture_output=True,
            text=True,
            timeout=GIT_TIMEOUT_S,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return done


def source_commit():
    override = os.environ.get(ENV_COMMIT, '').strip()
    if override:
        return override, None
    tracked = _git('ls-files', '--error-unmatch', '--', '__init__.py')
    if tracked is None or tracked.returncode != 0:
        return None, None
    head = _git('rev-parse', 'HEAD')
    if head is None or head.returncode != 0:
        return None, None
    commit = head.stdout.strip()
    if not COMMIT_PATTERN.fullmatch(commit):
        return None, None
    status = _git('status', '--porcelain', '--untracked-files=no', '--', '.')
    dirty = None if status is None or status.returncode != 0 else bool(status.stdout)
    return commit, dirty


def plain(value):
    if isinstance(value, dict):
        return {str(key): plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain(item) for item in value]
    if hasattr(value, 'item') and not isinstance(value, (str, bytes)):
        return value.item()
    return value


def build_manifest(recipe, build, params, ff, files, directory):
    if not files:
        raise RecipeError('manifest needs at least one generated file')
    hashes = {}
    for role in sorted(files):
        name = files[role]
        if os.path.isabs(name) or os.path.basename(name) != name:
            raise RecipeError(f'manifest file {name!r} must be a plain file name')
        hashes[name] = file_sha256(os.path.join(directory, name))
    commit, dirty = source_commit()
    system = plain(recipe.manifest_system(build, params, ff))
    seeds = system.pop('seeds')
    return {
        'schema_version': SCHEMA_VERSION,
        'species_groups': ff.groups,
        'domain': recipe.domain,
        'system': system,
        'provenance': {
            'lkpr_version': VERSION,
            'lkpr_commit': commit,
            'lkpr_tree_dirty': dirty,
            'forcefield': {
                'name': ff.name,
                'family': ff.family,
                'sha256': ff.sha256(),
            },
            'seeds': seeds,
            'file_hashes': hashes,
        },
    }


def write_manifest(recipe, build, params, ff, files, directory):
    manifest = build_manifest(recipe, build, params, ff, files, directory)
    text = json.dumps(manifest, indent=2, sort_keys=True, allow_nan=False) + '\n'
    path = os.path.join(directory, MANIFEST_NAME)
    with open(path, 'w', encoding='utf-8') as handle:
        handle.write(text)
    return path
