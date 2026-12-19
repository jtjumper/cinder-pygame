"""The old basement generator.

Campaign play reads text files. This is only for the editor's Random button
and for baking extra levels.
"""

from __future__ import annotations

import math
import random

from cinder_pygame.levels import Level

COLS = 24
ROWS = 16

FLOOR = 0
CEMENT = 1
REBAR = 2
HATCH = 3
SUN = 4

_CHAR = {FLOOR: ".", CEMENT: "*", REBAR: "#", HATCH: "H", SUN: "S"}
_SPAWN = {"potato": "P", "heckler": "!", "spider": "8", "sun": "O"}


def _u32(n: int) -> int:
    return n & 0xFFFFFFFF


def _i32(n: int) -> int:
    n &= 0xFFFFFFFF
    return n - 0x100000000 if n & 0x80000000 else n


def _imul(a: int, b: int) -> int:
    return _i32(_i32(a) * _i32(b))


def mulberry32(seed: int):
    a = _i32(seed)

    def rng() -> float:
        nonlocal a
        a = _i32(a + 0x6D2B79F5)
        t = _imul(a ^ (_u32(a) >> 15), 1 | a)
        t = _i32((t + _imul(_i32(_u32(t) ^ (_u32(t) >> 7)), 61 | t)) ^ t)
        return (_u32(t) ^ (_u32(t) >> 14)) / 4294967296

    return rng


def _solid(tile: int) -> bool:
    return tile == CEMENT or tile == REBAR


def _set_tile(tiles: list[int], tx: int, ty: int, tile: int) -> None:
    if tx <= 0 or ty <= 0 or tx >= COLS - 1 or ty >= ROWS - 1:
        return
    tiles[ty * COLS + tx] = tile


def _rooms_overlap(a, b, pad: int) -> bool:
    return (
        a["x"] < b["x"] + b["w"] + pad
        and a["x"] + a["w"] + pad > b["x"]
        and a["y"] < b["y"] + b["h"] + pad
        and a["y"] + a["h"] + pad > b["y"]
    )


def _carve_room(tiles, room) -> None:
    for y in range(room["y"], room["y"] + room["h"]):
        for x in range(room["x"], room["x"] + room["w"]):
            _set_tile(tiles, x, y, FLOOR)


def _carve_corridor(tiles, x0, y0, x1, y1) -> None:
    def step(a, b):
        return 1 if a < b else -1 if a > b else 0

    def stamp(x, y):
        for dy in (0, 1):
            for dx in (0, 1):
                _set_tile(tiles, x + dx, y + dy, FLOOR)

    x, y = x0, y0
    stamp(x, y)
    sx = step(x0, x1)
    while x != x1:
        x += sx
        stamp(x, y)
    sy = step(y0, y1)
    while y != y1:
        y += sy
        stamp(x, y)


def _shuffle(items, rng) -> None:
    for i in range(len(items) - 1, 0, -1):
        j = math.floor(rng() * (i + 1))
        items[i], items[j] = items[j], items[i]


def generate_level(floor: int, seed: int | None = None) -> Level:
    """One old-style floor. Quota stays ``6 + floor * 2``, same as before."""
    floor = max(1, floor)
    if seed is None:
        seed = random.randrange(0x7FFFFFFF)
    rng = mulberry32(_u32(seed + floor * 9973))
    tiles = [CEMENT] * (COLS * ROWS)
    for x in range(COLS):
        tiles[x] = REBAR
        tiles[(ROWS - 1) * COLS + x] = REBAR
    for y in range(ROWS):
        tiles[y * COLS] = REBAR
        tiles[y * COLS + COLS - 1] = REBAR

    rooms = [{"x": 2, "y": 2, "w": 8, "h": 7, "cx": 6, "cy": 5}]
    want = 4 + min(2, floor // 2)
    guard = 0
    while len(rooms) < want and guard < 80:
        guard += 1
        w = 5 + math.floor(rng() * 3)
        h = 5 + math.floor(rng() * 2)
        x = 1 + math.floor(rng() * (COLS - w - 2))
        y = 1 + math.floor(rng() * (ROWS - h - 2))
        room = {"x": x, "y": y, "w": w, "h": h, "cx": x + (w >> 1), "cy": y + (h >> 1)}
        if any(_rooms_overlap(room, other, 2) for other in rooms):
            continue
        rooms.append(room)
    if len(rooms) < 2:
        rooms.append({"x": 15, "y": 8, "w": 7, "h": 6, "cx": 18, "cy": 11})

    start = rooms[0]
    rest = sorted(rooms[1:], key=lambda r: (r["cx"], r["cy"]))
    ordered = [start, *rest]
    for room in ordered:
        _carve_room(tiles, room)
    for i in range(len(ordered) - 1):
        _carve_corridor(tiles, ordered[i]["cx"], ordered[i]["cy"], ordered[i + 1]["cx"], ordered[i + 1]["cy"])

    for room in ordered[1:]:
        if rng() < 0.75:
            tx = room["x"] + 1 + math.floor(rng() * max(1, room["w"] - 2))
            ty = room["y"] + 1 + math.floor(rng() * max(1, room["h"] - 2))
            if tiles[ty * COLS + tx] == FLOOR and (tx != room["cx"] or ty != room["cy"]):
                tiles[ty * COLS + tx] = CEMENT

    ribs = 6 + min(6, floor)
    for _ in range(ribs):
        x = 2 + math.floor(rng() * (COLS - 4))
        y = 2 + math.floor(rng() * (ROWS - 4))
        horiz = rng() < 0.5
        length = 4 + math.floor(rng() * 4)
        for k in range(length):
            tx = x + (k if horiz else 0)
            ty = y + (0 if horiz else k)
            if tx <= 0 or ty <= 0 or tx >= COLS - 1 or ty >= ROWS - 1:
                break
            if tiles[ty * COLS + tx] == CEMENT:
                tiles[ty * COLS + tx] = REBAR

    end = ordered[-1]
    sun_count = 1 + min(4, floor // 2)
    placed = 0
    tries = 0
    while placed < sun_count and tries < 80:
        tries += 1
        tx = 2 + math.floor(rng() * (COLS - 4))
        ty = 2 + math.floor(rng() * (ROWS - 4))
        if tiles[ty * COLS + tx] != FLOOR:
            continue
        if math.hypot(tx - start["cx"], ty - start["cy"]) < 7:
            continue
        tiles[ty * COLS + tx] = SUN
        placed += 1
    tiles[end["cy"] * COLS + end["cx"]] = HATCH
    tiles[(start["cy"] + 2) * COLS + (start["x"] + 2)] = CEMENT
    tiles[(start["cy"] - 1) * COLS + (start["x"] + start["w"] - 3)] = CEMENT

    roomy = []
    spider_spots = []
    hatch_x, hatch_y = end["cx"], end["cy"]
    for ty in range(1, ROWS - 1):
        for tx in range(1, COLS - 1):
            tile = tiles[ty * COLS + tx]
            if tile not in (FLOOR, SUN):
                continue
            if tx == hatch_x and ty == hatch_y:
                continue
            if math.hypot(tx - start["cx"], ty - start["cy"]) < 7:
                continue
            ortho = 0
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                if _solid(tiles[(ty + dy) * COLS + (tx + dx)]):
                    ortho += 1
            if ortho == 0:
                roomy.append((tx, ty))
            if ortho > 0:
                spider_spots.append((tx, ty))
    _shuffle(roomy, rng)
    _shuffle(spider_spots, rng)

    cursor = 0

    def take_roomy():
        nonlocal cursor
        if cursor < len(roomy):
            spot = roomy[cursor]
            cursor += 1
            return spot
        cursor += 1
        if not spider_spots:
            return None
        return spider_spots[cursor % len(spider_spots)]

    spawns: list[tuple[str, int, int]] = []
    n_potato = min(1 + floor, 5)
    n_heckler = min(floor, 4)
    n_spider = min(floor, 4)
    n_sun = min(1 + (floor - 1) // 2, 3)
    for _ in range(n_potato):
        spot = take_roomy()
        if spot:
            spawns.append(("potato", spot[0], spot[1]))
    for i in range(n_heckler):
        if i < len(spider_spots):
            spot = spider_spots[i]
        elif i < len(roomy):
            spot = roomy[i]
        else:
            break
        spawns.append(("heckler", spot[0], spot[1]))
    for i in range(n_spider):
        idx = len(spider_spots) - 1 - i
        if idx < 0:
            break
        spot = spider_spots[idx]
        spawns.append(("spider", spot[0], spot[1]))
    for i in range(n_sun):
        idx = len(roomy) - 1 - i
        if idx < 0:
            break
        spot = roomy[idx]
        spawns.append(("sun", spot[0], spot[1]))

    grid = [[_CHAR[tiles[ty * COLS + tx]] for tx in range(COLS)] for ty in range(ROWS)]
    used = {(start["cx"], start["cy"]), (hatch_x, hatch_y)}
    for kind, tx, ty in spawns:
        if (tx, ty) in used:
            continue
        if not (0 <= tx < COLS and 0 <= ty < ROWS):
            continue
        grid[ty][tx] = _SPAWN[kind]
        used.add((tx, ty))
    grid[start["cy"]][start["cx"]] = "@"

    quota = 6 + floor * 2
    return Level(quota=quota, grid=grid, notes=[f"; Generated floor {floor}"])
