#!/bin/sh
# Start FlickrSync on macOS (double-click in Finder). Same checks as start-flickrsync.sh.
cd "$(dirname "$0")" || exit 1
exec sh ./start-flickrsync.sh "$@"
