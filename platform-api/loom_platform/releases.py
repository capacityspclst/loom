"""Loom's release history, read from CHANGELOG.md at the repository root.

CHANGELOG.md is the one source of truth: the docs link to it, and the admin
console's Releases page shows it through GET /api/releases. The image copies
it next to the app (platform-api/Dockerfile).

The file follows Keep a Changelog with one extra: a release heading may carry a
short title after a middle dot, as in ``## 0.3.0 - 2026-11-30 · Observability``.
"""

from __future__ import annotations

import os
import re
from dataclasses import asdict, dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

UNRELEASED = "Unreleased"
# Where "(#n)" in the notes points: pull request n.
REPOSITORY = "https://github.com/capacityspclst/lowCodenoCodeADLC"

_RELEASE = re.compile(
    r"^##\s+\[?(?P<version>Unreleased|\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?)\]?"
    r"(?:\s+-\s+(?P<date>\d{4}-\d{2}-\d{2}))?"
    r"(?:\s+·\s+(?P<title>.+?))?\s*$",
    re.IGNORECASE,
)
_SECTION = re.compile(r"^###\s+(?P<name>.+?)\s*$")
_BULLET = re.compile(r"^\s*[-*]\s+(?P<text>.+)$")


@dataclass
class Section:
    name: str
    items: list[str] = field(default_factory=list)


@dataclass
class Release:
    version: str
    date: str = ""
    title: str = ""
    summary: str = ""
    sections: list[Section] = field(default_factory=list)


def parse(text: str) -> list[Release]:
    """Releases in file order (newest first). Text before the first release is skipped."""
    releases: list[Release] = []
    rel: Release | None = None
    sec: Section | None = None
    summary: list[str] = []

    def close_summary() -> None:
        if rel is not None and summary and not rel.summary:
            rel.summary = " ".join(summary)
        summary.clear()

    for raw in text.splitlines():
        line = raw.rstrip()
        if m := _RELEASE.match(line):
            close_summary()
            version = m["version"]
            rel = Release(
                version=UNRELEASED if version.lower() == "unreleased" else version,
                date=m["date"] or "",
                title=(m["title"] or "").strip(),
            )
            releases.append(rel)
            sec = None
            continue
        if rel is None:
            continue
        if line.startswith("## "):  # an unrecognised level-2 heading ends the release list
            close_summary()
            rel = None
            continue
        if m := _SECTION.match(line):
            close_summary()
            sec = Section(m["name"])
            rel.sections.append(sec)
            continue
        if sec is None:
            if line.strip():
                summary.append(line.strip())
            elif summary:
                close_summary()
            continue
        if m := _BULLET.match(line):
            sec.items.append(m["text"].strip())
        elif line.strip() and sec.items and raw.startswith((" ", "\t")):
            sec.items[-1] += " " + line.strip()  # wrapped bullet
    close_summary()
    return releases


def changelog_path() -> Path | None:
    candidates = [
        os.environ.get("LOOM_CHANGELOG_PATH", ""),
        str(Path.cwd() / "CHANGELOG.md"),  # the image (WORKDIR /app)
        str(Path(__file__).resolve().parents[2] / "CHANGELOG.md"),  # a checkout
    ]
    for c in candidates:
        if c and Path(c).is_file():
            return Path(c)
    return None


@lru_cache
def load() -> list[Release]:
    path = changelog_path()
    return parse(path.read_text(encoding="utf-8")) if path else []


def as_json(releases: list[Release]) -> list[dict[str, Any]]:
    # An empty Unreleased section is noise on the console.
    return [asdict(r) for r in releases if r.version != UNRELEASED or r.sections or r.summary]
