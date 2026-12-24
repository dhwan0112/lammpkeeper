"""Run the same router as the installed ``lkpr`` console script.

Passing the return value to sys.exit preserves dispatcher status codes, while
argparse and sub-CLI SystemExit failures propagate without being swallowed.
"""

import os
import sys

if os.environ.get('PYTHONSAFEPATH') and sys.version_info < (3, 11):
    sys.path[:] = [entry for entry in sys.path if entry not in ('', os.getcwd())]

from lammpkeeper.cli import main

if __name__ == '__main__':
    sys.exit(main())
