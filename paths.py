"""The one place that resolves file locations (Portable Paths Standard, section 2).

The site container reads its data package from the folder named by ``MYRDAL_WEB_PKG`` (set by
``docker-compose.yml``, read once in ``app/package.py``). On the host, ``MYRDAL_DATA_DIR`` names the
folder that is mounted there. The data-construction scripts under ``anu/scripts`` read their own
optional ``MYRDAL_*`` input variables (see ``.env.example``).

Precedence, highest first: command-line value, environment variable, ``.env`` in the repository
root (the real environment wins), then a neutral default inside the repository.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

REPO_ROOT = Path(__file__).resolve().parent


class MissingPathError(RuntimeError):
    """A required root is not set or does not exist."""


def _dotenv() -> dict[str, str]:
    p = REPO_ROOT / ".env"
    out: dict[str, str] = {}
    if p.is_file():
        for line in p.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if s and not s.startswith("#") and "=" in s:
                k, _, v = s.partition("=")
                out[k.strip()] = v.strip().strip("'\"")
    return out


def resolve(name: str, default: Optional[str] = None, cli: Optional[str] = None) -> Optional[Path]:
    """Return the location for ``name`` (command line, environment, .env, default), or None."""
    value = cli or os.environ.get(name) or _dotenv().get(name) or default
    if not value:
        return None
    path = Path(value).expanduser()
    return path if path.is_absolute() else REPO_ROOT / path


def require(name: str, default: Optional[str] = None, cli: Optional[str] = None) -> Path:
    """Like ``resolve`` but fail loudly, naming the variable to set."""
    path = resolve(name, default, cli)
    if path is None or not path.exists():
        raise MissingPathError(
            f"{name} is not set or does not exist. Set the environment variable {name} "
            f"(see .env.example in the repository root), or pass it on the command line.")
    return path


DATA_DIR = resolve("MYRDAL_DATA_DIR")

if __name__ == "__main__":
    print(f"REPO_ROOT  {REPO_ROOT}")
    print(f"DATA_DIR   {DATA_DIR}")
