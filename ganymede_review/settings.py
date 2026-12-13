"""The customer's own model settings. Licensed under the Elastic License 2.0.

A repository may have `.ganymede/review.toml` choosing where models are sent: `[providers.NAME]`, `[models]` and
`[prices."NAME:model"]`, written as in ganymede-flow's `ganymede.toml`. The pack itself lives inside the installed
package, so to use these settings it is copied to a temporary folder with them added to its `ganymede.toml`, and
run from there. Nothing else of the pack can be changed this way.
"""
from __future__ import annotations

import re
import shutil
import tempfile
import tomllib
from contextlib import contextmanager
from pathlib import Path

FILE = Path(".ganymede") / "review.toml"
SECTIONS = {"providers", "models", "prices"}
PROVIDER_KEYS = {"kind", "key_env", "base_url"}


class SettingsError(Exception):
    """The settings file cannot be used; the message says why and where."""


def find(root: Path, given: str | None) -> Path | None:
    """The settings file: the one given (which must exist), else .ganymede/review.toml if there is one."""
    if given:
        path = Path(given)
        path = path if path.is_absolute() else root / path
        if not path.is_file():
            raise SettingsError(f"{path} not found")
        return path
    path = root / FILE
    return path if path.is_file() else None


def read(path: Path) -> str:
    """The file's text, after checking that it only chooses models and providers, and holds no key."""
    text = path.read_text(encoding="utf-8-sig")       # utf-8-sig: Windows PowerShell 5.1 writes a BOM
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        raise SettingsError(f"{path}: {e}") from None
    other = sorted(set(data) - SECTIONS)
    if other:
        raise SettingsError(f"{path} may set only [providers], [models] and [prices], not "
                            + ", ".join(f"[{s}]" for s in other))
    for section in SECTIONS & set(data):
        if not isinstance(data[section], dict):
            raise SettingsError(f"{path}: {section} must be a table ([{section}])")
    for name, entry in data.get("providers", {}).items():
        if not isinstance(entry, dict):
            raise SettingsError(f"{path}: providers.{name} must be a table ([providers.{name}])")
        unknown = sorted(set(entry) - PROVIDER_KEYS)
        if unknown:
            hint = (" Put the key in an environment variable and name it with key_env = \"VAR\"."
                    if any(re.search("key|token|secret", k, re.I) for k in unknown) else "")
            raise SettingsError(f"{path}: providers.{name}: unknown key `{unknown[0]}` "
                                f"(keys: kind, key_env, base_url).{hint}")
    return text


@contextmanager
def project(pack: Path, settings: Path | None):
    """The folder to run: the pack itself, or a temporary copy of it with the customer's settings added."""
    if settings is None:
        yield pack
        return
    extra = read(settings)
    tmp = Path(tempfile.mkdtemp(prefix="gmd-review-"))
    try:
        copy = tmp / "pack"
        shutil.copytree(pack, copy, ignore=shutil.ignore_patterns("__pycache__", ".ganymede"))
        toml = copy / "ganymede.toml"
        base = toml.read_text(encoding="utf-8")
        toml.write_text(f"{base.rstrip()}\n\n# Added from {settings.as_posix()}\n{extra}", encoding="utf-8")
        yield copy
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
