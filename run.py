"""Start FlickrSync: ``python run.py`` (see README.md). All the work is in the ``flickrsync`` package."""
import sys
from pathlib import Path

HERE = str(Path(__file__).resolve().parent)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

if sys.version_info < (3, 10):
    sys.exit("FlickrSync needs Python 3.10 or newer. This is Python %d.%d." % sys.version_info[:2])

from flickrsync.__main__ import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
