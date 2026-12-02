"""Starts FlickrSync on throwaway "busy" demo data so you can look at every dashboard state.

    python docs/mockup/drafts/run_busy_demo.py            (from the FlickrSync folder; Ctrl+C stops it)
    python docs/mockup/drafts/run_busy_demo.py --reset    (throw the demo data away and build it again)

It builds the demo data in a temporary folder the first time, starts FlickrSync on it, and opens the dashboard in your
browser. Your real data folder is never touched, and your real FlickrSync can keep running (the demo then uses a
different port, which this script prints and opens for you). Nothing is ever uploaded: the demo is not connected to Flickr.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import webbrowser
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
BASE = Path(tempfile.gettempdir()) / "flickrsync-busy-demo"


def main() -> int:
    if "--reset" in sys.argv and BASE.exists():
        shutil.rmtree(BASE, ignore_errors=True)
    if not (BASE / "data" / "state.db").exists():
        print("Building the demo data in", BASE)
        BASE.mkdir(parents=True, exist_ok=True)
        subprocess.run([sys.executable, str(HERE / "seed_busy.py"), str(BASE)], check=True)
    env = dict(os.environ, FLICKRSYNC_DATA=str(BASE / "data"))
    instance = BASE / "data" / "instance.json"
    instance.unlink(missing_ok=True)
    app = subprocess.Popen([sys.executable, "run.py", "--no-browser"], cwd=str(REPO), env=env)
    try:
        url = None
        for _ in range(60):
            time.sleep(0.5)
            if app.poll() is not None:
                print("FlickrSync stopped at start-up (is another demo still running? close it and try again).")
                return 1
            try:
                url = json.loads(instance.read_text(encoding="utf-8"))["dashboard_url"]
                break
            except (OSError, ValueError, KeyError):
                continue
        if not url:
            print("The dashboard did not start.")
            return 1
        print("\nThe busy demo is running at", url, "\nPress Ctrl+C here to stop it.\n")
        webbrowser.open(url)
        app.wait()
    except KeyboardInterrupt:
        pass
    finally:
        if app.poll() is None:
            app.terminate()
            try:
                app.wait(10)
            except subprocess.TimeoutExpired:
                app.kill()
    print("Stopped. The demo data stays in", BASE, "(use --reset to rebuild it).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
