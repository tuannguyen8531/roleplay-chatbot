"""Build the web frontend for production."""

import shutil
import subprocess
import sys

from src.paths import WEB_DIR


def main() -> int:
    """Run the frontend build and forward its exit code."""
    npm = shutil.which("npm")
    if npm is None:
        print("npm not found on PATH. Install Node.js to use 'uv run build'.", file=sys.stderr)
        return 1

    return subprocess.run([npm, "run", "build"], cwd=WEB_DIR).returncode
