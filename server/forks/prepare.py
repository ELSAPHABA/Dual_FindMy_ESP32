"""Create local Git forks at reviewed commits. Never copy a working directory."""

from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parent
BASES = {
    "apple": ("dchristl/macless-haystack", "780d4534bf3b0b669323a61ff5daf366d3a10239"),
    "google": (
        "leonboe1/GoogleFindMyTools",
        "660be5395702ff7f1a6174f4ec4c865a57c7b527",
    ),
}


def prepare(name, repo, sha):
    path = ROOT / name

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=path, text=True).strip()

    if not path.exists():
        path.mkdir()
        git("init", "-q")
        git("config", "core.autocrlf", "false")
        git("remote", "add", "upstream", f"https://github.com/{repo}.git")
        git("fetch", "--depth=1", "upstream", sha)
        git("checkout", "-b", "dual-findmy", sha)
    if git("rev-parse", "HEAD") != sha:
        raise SystemExit(
            f"{name}: unexpected HEAD, preserve edits and check the baseline"
        )
    patch = ROOT / f"{name}.patch"
    if patch.exists():
        if not git("status", "--porcelain"):
            git("apply", "--index", str(patch))
        git("apply", "--cached", "--reverse", "--check", str(patch))
    runtime = ROOT / f"{name}-server.patch"
    if runtime.exists():
        if not git("diff", "--name-only"):
            git("apply", str(runtime))
        git("apply", "--reverse", "--check", str(runtime))
    if name == "google":
        issue = ROOT / "google-issue.patch"
        if not git(
            "diff", "--name-only", "--", "SpotApi/CreateBleDevice/create_ble_device.py"
        ):
            git("apply", str(issue))
        git("apply", "--reverse", "--check", str(issue))
    print(name, sha)


if __name__ == "__main__":
    for provider, base in BASES.items():
        prepare(provider, *base)
