"""Replace the Google volume file without printing or passing secrets as arguments."""

import subprocess
import sys
from pathlib import Path


def compose(*args, stdin=None):
    subprocess.run(
        ["docker", "compose", *args],
        check=True,
        stdin=stdin,
        cwd=Path(__file__).resolve().parents[1],
    )


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python server/import_google.py PATH_TO_SECRETS_JSON")
    with Path(sys.argv[1]).open("rb") as source:
        compose("stop", "findmy-google")
        try:
            compose(
                "run",
                "--rm",
                "--no-deps",
                "-T",
                "findmy-google",
                "python",
                "/adapter/worker.py",
                "install",
                stdin=source,
            )
        finally:
            compose("up", "-d", "--no-deps", "findmy-google")
