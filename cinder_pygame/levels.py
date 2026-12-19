"""Text levels. One character is one cell. ``********`` is eight cement blocks.

; quota: 8
; . floor   * cement   # rebar   H hatch   S sunbeam
; @ cat     P potato   ! heckler  8 spider   O sun
################
#..********....#
#......@....H..#
################
"""

from __future__ import annotations

import os
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path

# Tile characters. Space is also floor, so a row can be written with gaps.
TILE_OF = {
    ".": "floor",
    " ": "floor",
    "*": "cement",
    "#": "rebar",
    "H": "hatch",
    "S": "sun",
}

# Markers. They are removed when the level loads and leave floor behind.
SPAWN_OF = {
    "@": "player",
    "P": "potato",
    "!": "heckler",
    "8": "spider",
    "O": "sun",
}

BRUSHES = (
    (".", "Floor", "1"),
    ("*", "Cement", "2"),
    ("#", "Rebar", "3"),
    ("H", "Hatch", "4"),
    ("S", "Sunbeam", "5"),
    ("@", "Cat", "6"),
    ("P", "Potato", "7"),
    ("8", "Spider", "8"),
    ("!", "Heckler", "9"),
    ("O", "Sun", "0"),
)

LEGEND = (
    "; . floor   * cement   # rebar   H hatch   S sunbeam",
    "; @ cat     P potato   ! heckler  8 spider   O sun",
)

KNOWN = set(TILE_OF) | set(SPAWN_OF)


@dataclass
class Level:
    quota: int | None = None
    grid: list[list[str]] = field(default_factory=list)
    path: Path | None = None
    notes: list[str] = field(default_factory=list)

    @property
    def cols(self) -> int:
        return len(self.grid[0]) if self.grid else 0

    @property
    def rows(self) -> int:
        return len(self.grid)


def bundled_dir() -> Path:
    candidates: list[Path] = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        root = Path(meipass)
        candidates.append(root / "cinder_pygame" / "levels")
        candidates.append(root / "levels")
    here = Path(__file__).resolve().parent / "levels"
    candidates.append(here)
    for path in candidates:
        if path.is_dir():
            return path
    return here


def user_dir() -> Path:
    return Path.home() / ".cinder" / "levels"


def levels_dir() -> Path:
    """Folder the game reads and the editor writes.

    Source checkouts use ``cinder_pygame/levels``. A frozen build copies
    those files into ``~/.cinder/levels`` the first time and keeps edits there.
    ``CINDER_LEVELS`` overrides both.
    """
    override = os.environ.get("CINDER_LEVELS")
    if override:
        path = Path(override).expanduser()
        path.mkdir(parents=True, exist_ok=True)
        return path
    bundled = bundled_dir()
    if bundled.is_dir() and os.access(bundled, os.W_OK):
        return bundled
    user = user_dir()
    user.mkdir(parents=True, exist_ok=True)
    if bundled.is_dir():
        for src in sorted(bundled.glob("*.txt")):
            dest = user / src.name
            if not dest.exists():
                shutil.copyfile(src, dest)
    return user


def cement_count(level: Level) -> int:
    return sum(ch == "*" for row in level.grid for ch in row)


def effective_quota(level: Level) -> int:
    cement = cement_count(level)
    if level.quota is None:
        return cement
    return max(0, min(level.quota, cement))


def blank_level() -> Level:
    width, height = 16, 10
    grid = []
    for y in range(height):
        row = []
        for x in range(width):
            row.append("#" if x == 0 or y == 0 or x == width - 1 or y == height - 1 else ".")
        grid.append(row)
    for x in range(3, 11):
        grid[3][x] = "*"
    grid[height // 2][3] = "@"
    grid[height // 2][width - 4] = "H"
    return Level(quota=None, grid=grid, notes=["; New basement"])


def parse_level(text: str, path: Path | None = None) -> Level:
    quota: int | None = None
    notes: list[str] = []
    rows: list[str] = []
    for raw in text.splitlines():
        if raw.strip() == "":
            continue
        if raw.lstrip().startswith(";"):
            body = raw.strip()[1:].strip()
            if body.lower().startswith("quota:"):
                value = body.split(":", 1)[1].strip().lower()
                if value in ("", "auto", "all"):
                    quota = None
                else:
                    try:
                        quota = max(0, int(value))
                    except ValueError:
                        quota = None
            else:
                notes.append(raw.strip())
            continue
        rows.append(raw.rstrip("\r"))
    if not rows:
        fresh = blank_level()
        fresh.path = path
        fresh.quota = quota
        fresh.notes = notes or fresh.notes
        return fresh
    width = max(len(row) for row in rows)
    grid: list[list[str]] = []
    for row in rows:
        cells = []
        for ch in row.ljust(width, "."):
            cells.append(ch if ch in KNOWN else ".")
        grid.append(cells)
    return Level(quota=quota, grid=grid, path=path, notes=notes)


def dump_level(level: Level) -> str:
    lines: list[str] = []
    if level.quota is None:
        lines.append("; quota: auto")
    else:
        lines.append(f"; quota: {level.quota}")
    lines.extend(LEGEND)
    for note in level.notes:
        text = note.strip()
        if not text.startswith(";"):
            text = "; " + text
        body = text[1:].strip().lower()
        if body.startswith("quota:") or text in LEGEND:
            continue
        lines.append(text)
    for row in level.grid:
        lines.append("".join(row))
    lines.append("")
    return "\n".join(lines)


def list_levels(directory: Path | None = None) -> list[Level]:
    directory = directory or levels_dir()
    if not directory.is_dir():
        return []
    levels: list[Level] = []
    for path in sorted(directory.glob("*.txt")):
        if path.name.startswith("_"):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        levels.append(parse_level(text, path))
    return levels


def next_level_path(directory: Path | None = None) -> Path:
    directory = directory or levels_dir()
    directory.mkdir(parents=True, exist_ok=True)
    for n in range(1, 1000):
        path = directory / f"level-{n:02d}.txt"
        if not path.exists():
            return path
    raise RuntimeError("too many levels")


def save_level(level: Level, directory: Path | None = None) -> Path:
    if level.path is None:
        level.path = next_level_path(directory)
    level.path.parent.mkdir(parents=True, exist_ok=True)
    level.path.write_text(dump_level(level), encoding="utf-8")
    return level.path
