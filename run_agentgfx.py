"""Top-level entry point for the frozen (PyInstaller / AppImage) Linux build.

PyInstaller runs its entry script as a standalone program with NO parent
package, so a file living inside ``agentgfx/`` cannot use relative imports
(``from .cli import main`` -> "attempted relative import with no known parent
package"). This wrapper imports the package module by its absolute name
instead, which keeps ``agentgfx/__main__.py`` valid for every path:

* ``python -m agentgfx``         (module execution)
* the installed ``agentgfx`` console script (``agentgfx.__main__:main``)
* the PyInstaller one-file binary fed this file
"""
from __future__ import annotations

import sys

from agentgfx.__main__ import main

if __name__ == "__main__":
    raise SystemExit(main())
