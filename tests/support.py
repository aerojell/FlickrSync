"""Paths shared by the tests. Importing this also makes the repository importable,
whatever folder the tests are started from."""
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SPEC = REPO / "spec" / "v1"
SCHEMAS = SPEC / "schemas"
SAMPLES = SPEC / "samples"

if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))
