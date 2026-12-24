import importlib
import sys
import types
import warnings

REMOVAL_VERSION = '2.0.0'


def announce_removal(legacy_name, target_name):
    print(
        f'{legacy_name} is deprecated and will be removed in {REMOVAL_VERSION}; '
        f'use python -m {target_name}',
        file=sys.stderr,
    )


def deprecate_package(legacy_name, target_name, forwarded):
    module = sys.modules[legacy_name]
    warnings.warn(
        f'{legacy_name} is deprecated and will be removed in {REMOVAL_VERSION}; '
        f'use {target_name} instead',
        DeprecationWarning,
        stacklevel=3,
    )
    owners = dict(forwarded)

    class LegacyPackage(types.ModuleType):
        def __getattr__(self, name):
            owner = owners.get(name)
            if owner is None:
                raise AttributeError(
                    f'module {legacy_name!r} has no attribute {name!r}'
                )
            return getattr(importlib.import_module(owner), name)

        def __setattr__(self, name, value):
            owner = owners.get(name)
            if owner is None:
                super().__setattr__(name, value)
            else:
                setattr(importlib.import_module(owner), name, value)

    module.__class__ = LegacyPackage
