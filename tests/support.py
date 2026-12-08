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

# Tests never bind the dashboard's real ports (a running FlickrSync may own them); the server tests build their own.
import flickrsync.services as _services  # noqa: E402

_services.SERVE_DASHBOARD = False

# Uploads wait for Setup (decision #142); tests of other things don't build a finished Setup.
from flickrsync import services as _services  # noqa: E402

_services.REQUIRE_SETUP = False

# Stopping a dashboard waits for its next look: half a second each time in the app, which adds up over the tests.
from flickrsync import server as _server  # noqa: E402

_server.POLL_S = 0.02
