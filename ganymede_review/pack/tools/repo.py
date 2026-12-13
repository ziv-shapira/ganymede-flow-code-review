"""Tools for ganymede-review. Licensed under the Elastic License 2.0. ganymede-flow runs each in a worker
process limited to the authority its caller holds: reading files and starting `git`."""
import subprocess
from pathlib import Path


def read(root: str, path: str) -> str:
    base = Path(root).resolve()
    target = (base / path).resolve()
    if base != target and base not in target.parents:
        raise ValueError(f"{path} is outside the repository")
    return target.read_text(encoding="utf-8")


def changed_files(root: str, base: str) -> list[str]:
    out = _git(root, "diff", "--name-only", "--diff-filter=AM", f"{base}...HEAD")
    return [line for line in out.splitlines() if line.strip()]


def diff(root: str, base: str, file: str) -> str:
    return _git(root, "diff", f"{base}...HEAD", "--", file)


def _git(root: str, *args: str) -> str:
    done = subprocess.run(["git", "-C", root, *args], capture_output=True, text=True, encoding="utf-8", check=True)
    return done.stdout
