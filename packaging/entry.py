"""PyInstaller entry point for ClaudeUsageBar.

PyInstaller runs its entry script as a loose top-level module, so pointing it straight at
the package's main.py would run it outside its package and its relative imports would
fail. Importing main() from the package, as `python -m claudeusagebar` does, keeps it
where the code expects to be.
"""

import sys

from claudeusagebar.main import main

sys.exit(main())
