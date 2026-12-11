#!/bin/sh
# Start FlickrSync on Linux (and macOS from a terminal). It finds Python 3.14 or newer, then runs run.py
# with whatever you pass it. It never creates FlickrSync's own Python environment; the Setup page or
# "python3 run.py --install-heic" does that.

HERE=$(cd "$(dirname "$0")" && pwd)

if [ -n "$FLICKRSYNC_DATA" ]; then
    DATA=$FLICKRSYNC_DATA
elif [ "$(uname -s)" = "Darwin" ]; then
    DATA=$HOME/Library/Application\ Support/FlickrSync
else
    DATA=$HOME/.config/flickrsync
fi

PY=
for candidate in "$DATA/venv/bin/python" python3 python; do
    if command -v "$candidate" >/dev/null 2>&1 &&
        "$candidate" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 14) else 1)' >/dev/null 2>&1; then
        PY=$candidate
        break
    fi
done

if [ -z "$PY" ]; then
    echo "FlickrSync needs Python 3.14 or newer, and it isn't installed here."
    echo
    if [ "$(uname -s)" = "Darwin" ]; then
        echo "  - Install it from python.org, or with Homebrew: brew install python"
    else
        echo "  - Ubuntu or Debian: sudo apt install python3"
        echo "  - Fedora: sudo dnf install python3"
    fi
    echo
    echo "Then start FlickrSync again."
    if [ -t 0 ]; then
        printf 'Press Enter to close. '
        read -r _
    fi
    exit 1
fi

"$PY" "$HERE/run.py" "$@"
code=$?
if [ "$code" -ne 0 ]; then
    echo
    echo "FlickrSync stopped with an error (code $code). The message above says why."
    if [ -t 0 ]; then
        printf 'Press Enter to close. '
        read -r _
    fi
fi
exit "$code"
