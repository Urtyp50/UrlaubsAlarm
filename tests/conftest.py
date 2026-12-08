"""Load the reader modules without importing Home Assistant.

The package __init__ needs Home Assistant, but const/models/sources do not, so
register the package as an empty module and import the submodules directly.
"""

from importlib.machinery import ModuleSpec
from pathlib import Path
import sys
import types

PKG_DIR = Path(__file__).resolve().parents[1] / "custom_components" / "urlaubsalarm"

if "urlaubsalarm" not in sys.modules:
    pkg = types.ModuleType("urlaubsalarm")
    pkg.__path__ = [str(PKG_DIR)]
    pkg.__spec__ = ModuleSpec("urlaubsalarm", None, is_package=True)
    sys.modules["urlaubsalarm"] = pkg

FIXTURES = Path(__file__).parent / "fixtures"
