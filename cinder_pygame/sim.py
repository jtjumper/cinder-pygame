"""Cinder simulation. Same rules as the browser game."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

TILE = 40
COLS = 24
ROWS = 16

FLOOR = 0
CEMENT = 1
REBAR = 2
HATCH = 3
SUN = 4

DOWN = 0
LEFT = 1
RIGHT = 2
UP = 3

CHEW_TIME = 0.36
PLAYER_R = 9
PLAYER_SPEED = 136
HEAL = 12

HECKLES = (
    "CEMENT??",
    "GROSS",
    "GET A JOB",
    "THAT'S A WALL",
    "WEIRD CAT",
    "STOP CHEWING",
    "LANDLORD!",
    "NOT FOOD",
    "BAD KITTY",
    "SPIT IT OUT",
)

DEATHS = {
    "heckler": "A heckler got in your head.",
    "sun": "The sunlight cooked you.",
    "potato": "A potato mashed you.",
    "spider": "A spider made a meal of you.",
}


def death_line(code: str) -> str:
    return DEATHS.get(code, "The basement won.")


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


def sign(v: float) -> int:
    if v > 0:
        return 1
    if v < 0:
        return -1
    return 0


def clamp(v: float, a: float, b: float) -> float:
    return max(a, min(b, v))


@dataclass
class Player:
    x: float = 0
    y: float = 0
    vx: float = 0
    vy: float = 0
    r: float = PLAYER_R
    facing: int = DOWN
    anim: float = 0
    hp: float = 70
    max_hp: float = 100
    iframe: float = 0
    flash: float = 0
    spawn_grace: float = 0
    slow: float = 0
    chewing: bool = False
    chew_x: int = 0
    chew_y: int = 0
    chew_t: float = 0
    chew_sfx: float = 0
    knock_t: float = 0
    knock_x: float = 0
    knock_y: float = 0
    sun_tick: float = 0
    hint_cool: float = 0


@dataclass
class Enemy:
    kind: str
    x: float
    y: float
    r: float
    vx: float = 0
    vy: float = 0
    anim: float = 0
    cool: float = 0.4
    stuck: float = 0
    mode: str = "patrol"
    home_x: float = 0
    home_y: float = 0
    lunge_t: float = 0
    shout: str = ""
    shout_t: float = 0
    sfx: float = 0


@dataclass
class Particle:
    x: float
    y: float
    vx: float
    vy: float
    life: float
    max_life: float
    kind: str


@dataclass
class Floater:
    x: float
    y: float
    text: str
    life: float
    max_life: float
    tone: str


@dataclass
class GameState:
    seed: int
    floor: int = 1
    cols: int = COLS
    rows: int = ROWS
    tiles: list[int] = field(default_factory=list)
    quota: int = 8
    eaten: int = 0
    score: int = 0
    player: Player = field(default_factory=Player)
    enemies: list[Enemy] = field(default_factory=list)
    particles: list[Particle] = field(default_factory=list)
    floats: list[Floater] = field(default_factory=list)
    events: list[str] = field(default_factory=list)
    shake: float = 0
    hit_stop: float = 0
    time: float = 0
    intro: float = 0
    status: str = "play"
    death: str = ""
    floor_bonus: int = 0
    cam_x: float = 0
    cam_y: float = 0
    cam_ready: bool = False
    clink_cool: float = 0


def tile_solid(tile: int) -> bool:
    return tile == CEMENT or tile == REBAR


def get_tile(state: GameState, tx: int, ty: int) -> int:
    if tx < 0 or ty < 0 or tx >= state.cols or ty >= state.rows:
        return REBAR
    return state.tiles[ty * state.cols + tx]


def _set_tile(tiles: list[int], tx: int, ty: int, tile: int) -> None:
    if tx <= 0 or ty <= 0 or tx >= COLS - 1 or ty >= ROWS - 1:
        return
    tiles[ty * COLS + tx] = tile


def _circle_rect(cx, cy, r, rx, ry, rw, rh) -> bool:
    nx = max(rx, min(cx, rx + rw))
    ny = max(ry, min(cy, ry + rh))
    dx = cx - nx
    dy = cy - ny
    return dx * dx + dy * dy < r * r - 0.01


def overlaps(state: GameState, x: float, y: float, r: float) -> bool:
    min_x = math.floor((x - r) / TILE)
    max_x = math.floor((x + r) / TILE)
    min_y = math.floor((y - r) / TILE)
    max_y = math.floor((y + r) / TILE)
    for ty in range(min_y, max_y + 1):
        for tx in range(min_x, max_x + 1):
            if not tile_solid(get_tile(state, tx, ty)):
                continue
            if _circle_rect(x, y, r, tx * TILE, ty * TILE, TILE, TILE):
                return True
    return False


def move_circle(state, x, y, r, dx, dy):
    nx = x + dx
    hit_x = False
    if dx != 0 and overlaps(state, nx, y, r):
        hit_x = True
        nx = x
    ny = y + dy
    hit_y = False
    if dy != 0 and overlaps(state, nx, ny, r):
        hit_y = True
        ny = y
    return nx, ny, hit_x, hit_y


def line_of_sight(state, x0, y0, x1, y1) -> bool:
    dist = math.hypot(x1 - x0, y1 - y0)
    steps = max(1, math.ceil(dist / (TILE * 0.45)))
    for i in range(1, steps):
        t = i / steps
        x = x0 + (x1 - x0) * t
        y = y0 + (y1 - y0) * t
        if tile_solid(get_tile(state, math.floor(x / TILE), math.floor(y / TILE))):
            return False
    return True


def near_solid(state, x, y) -> bool:
    tx = math.floor(x / TILE)
    ty = math.floor(y / TILE)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            if dx == 0 and dy == 0:
                continue
            if tile_solid(get_tile(state, tx + dx, ty + dy)):
                return True
    return False


def push_float(state, x, y, text, tone) -> None:
    if len(state.floats) > 10:
        state.floats.pop(0)
    state.floats.append(Floater(x, y, text, 0.9, 0.9, tone))


def burst(state, x, y, n, kind) -> None:
    for _ in range(n):
        if len(state.particles) > 140:
            state.particles.pop(0)
        ang = random.random() * math.pi * 2
        sp = 30 + random.random() * 70 if kind == "crumb" else 50 + random.random() * 90
        life = 0.28 + random.random() * 0.28
        state.particles.append(
            Particle(x, y, math.cos(ang) * sp, math.sin(ang) * sp - 20, life, life, kind)
        )


def hurt(state: GameState, amount: float, reason: str, use_iframe: bool) -> None:
    p = state.player
    if state.status != "play" or p.hp <= 0 or p.spawn_grace > 0:
        return
    if use_iframe and p.iframe > 0:
        return
    p.hp = max(0, p.hp - amount)
    p.chewing = False
    p.chew_t = 0
    if use_iframe:
        p.iframe = 0.85
    p.flash = 0.14
    state.shake = min(1, state.shake + (0.62 if use_iframe else 0.18))
    if use_iframe:
        state.hit_stop = 0.045
    state.events.append("hurt" if use_iframe else "sizzle")
    if use_iframe:
        push_float(state, p.x, p.y - 16, f"-{int(amount)}", "hurt")
    burst(state, p.x, p.y, 8 if use_iframe else 3, "spark")
    if p.hp <= 0:
        p.hp = 0
        state.status = "dead"
        state.death = reason
        state.events.append("die")


def eat(state: GameState, tx: int, ty: int) -> None:
    idx = ty * state.cols + tx
    if state.tiles[idx] != CEMENT:
        return
    state.tiles[idx] = FLOOR
    state.eaten += 1
    p = state.player
    healed = min(HEAL, p.max_hp - p.hp)
    p.hp += healed
    state.score += 10 + state.floor + (8 if healed == 0 else 0)
    p.chewing = False
    p.chew_t = 0
    cx = (tx + 0.5) * TILE
    cy = (ty + 0.5) * TILE
    burst(state, cx, cy, 12, "crumb")
    state.events.append("eat")
    push_float(state, cx, cy - 8, f"+{int(healed)}" if healed > 0 else "FULL", "heal")


def axis(raw_x: int, raw_y: int):
    if raw_x != 0 and abs(raw_x) >= abs(raw_y):
        return sign(raw_x), 0
    if raw_y != 0:
        return 0, sign(raw_y)
    return 0, 0


def update_chew(state: GameState, raw_x: int, raw_y: int, dt: float) -> bool:
    p = state.player
    if p.knock_t > 0:
        p.chewing = False
        p.chew_t = 0
        return False
    dx, dy = axis(raw_x, raw_y)
    if dx == 0 and dy == 0:
        p.chewing = False
        p.chew_t = 0
        return False
    tx = math.floor((p.x + dx * (p.r + 4)) / TILE)
    ty = math.floor((p.y + dy * (p.r + 4)) / TILE)
    if get_tile(state, tx, ty) != CEMENT:
        p.chewing = False
        p.chew_t = 0
        return False
    tcx = (tx + 0.5) * TILE
    tcy = (ty + 0.5) * TILE
    if math.hypot(p.x - tcx, p.y - tcy) > TILE * 1.2:
        p.chewing = False
        p.chew_t = 0
        return False
    if not (p.chewing and p.chew_x == tx and p.chew_y == ty):
        p.chewing = True
        p.chew_x = tx
        p.chew_y = ty
        p.chew_t = 0
        p.chew_sfx = 0
    p.chew_t += dt
    p.chew_sfx -= dt
    if p.chew_sfx <= 0:
        state.events.append("chew")
        p.chew_sfx = 0.12
        burst(state, tcx, tcy, 2, "crumb")
    if p.chew_t >= CHEW_TIME:
        eat(state, tx, ty)
    return state.player.chewing


def tick_bits(state: GameState, dt: float) -> None:
    kept = []
    for p in state.particles:
        p.life -= dt
        if p.life <= 0:
            continue
        p.x += p.vx * dt
        p.y += p.vy * dt
        if p.kind == "crumb":
            p.vy += 90 * dt
        kept.append(p)
    state.particles = kept
    kept_f = []
    for f in state.floats:
        f.life -= dt
        if f.life <= 0:
            continue
        f.y -= 22 * dt
        kept_f.append(f)
    state.floats = kept_f


def update_heckler(state: GameState, e: Enemy, dt: float) -> None:
    e.anim += dt * 6
    e.cool = max(0, e.cool - dt)
    e.shout_t = max(0, e.shout_t - dt)
    e.sfx = max(0, e.sfx - dt)
    p = state.player
    sx = p.x - e.x
    sy = p.y - e.y
    dist = math.hypot(sx, sy) or 1
    sx /= dist
    sy /= dist
    for other in state.enemies:
        if other is e or other.kind != "heckler":
            continue
        ox = e.x - other.x
        oy = e.y - other.y
        od = math.hypot(ox, oy)
        if 0 < od < 34:
            sx += (ox / od) * 0.9
            sy += (oy / od) * 0.9
    sl = math.hypot(sx, sy) or 1
    speed = min(72, 40 + state.floor * 4)
    nx, ny, _, _ = move_circle(state, e.x, e.y, e.r, (sx / sl) * speed * dt, (sy / sl) * speed * dt)
    e.x, e.y = nx, ny
    if dist < p.r + e.r + 6 and e.cool <= 0:
        e.cool = 1.7
        e.shout = random.choice(HECKLES)
        e.shout_t = 2.4
        p.slow = max(p.slow, 0.65)
        state.events.append("taunt")
        hurt(state, 6, "heckler", True)
    elif e.shout_t <= 0 and e.sfx <= 0 and dist < 220 and line_of_sight(state, e.x, e.y, p.x, p.y):
        e.shout = random.choice(HECKLES)
        e.shout_t = 2.4
        e.sfx = 3.2
        state.events.append("taunt")


def update_bouncer(state: GameState, e: Enemy, dt: float, kind: str) -> None:
    e.anim += dt * (8 if kind == "potato" else 3)
    e.cool = max(0, e.cool - dt)
    e.sfx = max(0, e.sfx - dt)
    before_x, before_y = e.x, e.y
    nx = e.x + e.vx * dt
    if overlaps(state, nx, e.y, e.r):
        e.vx *= -1
        nx = e.x
        if e.sfx <= 0 and kind == "potato":
            state.events.append("bounce")
            e.sfx = 0.18
    e.x = nx
    ny = e.y + e.vy * dt
    if overlaps(state, e.x, ny, e.r):
        e.vy *= -1
        ny = e.y
        if e.sfx <= 0 and kind == "potato":
            state.events.append("bounce")
            e.sfx = 0.18
    e.y = ny
    if math.hypot(e.x - before_x, e.y - before_y) < 8 * dt:
        e.stuck += dt
        if e.stuck > 0.4:
            sp = max(40, math.hypot(e.vx, e.vy))
            pick = random.choice(((sp, 0), (-sp, 0), (0, sp), (0, -sp)))
            e.vx, e.vy = pick
            e.stuck = 0
    else:
        e.stuck = 0
    if kind != "potato":
        return
    p = state.player
    dist = math.hypot(p.x - e.x, p.y - e.y)
    if dist < p.r + e.r and e.cool <= 0:
        e.cool = 0.85
        nd = dist or 1
        sp = max(90, math.hypot(e.vx, e.vy))
        e.vx = ((e.x - p.x) / nd) * sp
        e.vy = ((e.y - p.y) / nd) * sp
        p.knock_t = 0.14
        p.knock_x = ((p.x - e.x) / nd) * 250
        p.knock_y = ((p.y - e.y) / nd) * 250
        p.chewing = False
        hurt(state, 10, "potato", True)


def patrol_spider(state, e: Enemy, dt: float) -> None:
    next_x = e.x + e.vx * dt
    next_y = e.y + e.vy * dt
    if overlaps(state, next_x, next_y, e.r) or not near_solid(state, next_x, next_y):
        e.vx *= -1
        e.vy *= -1
        return
    e.x, e.y = next_x, next_y


def update_spider(state: GameState, e: Enemy, dt: float) -> None:
    e.anim += dt * 8
    e.cool = max(0, e.cool - dt)
    p = state.player
    dist = math.hypot(p.x - e.x, p.y - e.y)
    if e.mode == "patrol":
        if e.cool <= 0 and dist < 120 and line_of_sight(state, e.x, e.y, p.x, p.y):
            e.mode = "lunge"
            e.lunge_t = 0.46
            nd = dist or 1
            e.vx = ((p.x - e.x) / nd) * 190
            e.vy = ((p.y - e.y) / nd) * 190
            state.events.append("lunge")
        else:
            patrol_spider(state, e, dt)
    elif e.mode == "lunge":
        e.lunge_t -= dt
        nx, ny, hit_x, hit_y = move_circle(state, e.x, e.y, e.r, e.vx * dt, e.vy * dt)
        e.x, e.y = nx, ny
        if hit_x:
            e.vx *= -0.3
        if hit_y:
            e.vy *= -0.3
        if e.lunge_t <= 0:
            e.mode = "return"
    else:
        dx = e.home_x - e.x
        dy = e.home_y - e.y
        d = math.hypot(dx, dy)
        if d < 8:
            e.x, e.y = e.home_x, e.home_y
            e.mode = "patrol"
            e.cool = 0.85
            sp = 54
            if abs(e.vx) < abs(e.vy):
                e.vx = 0
                e.vy = sp if (sign(e.vy) or 1) > 0 else -sp
            else:
                e.vy = 0
                e.vx = sp if e.vx >= 0 else -sp
        else:
            nx, ny, _, _ = move_circle(state, e.x, e.y, e.r, (dx / d) * 110 * dt, (dy / d) * 110 * dt)
            e.x, e.y = nx, ny
    if e.mode != "return" and dist < p.r + e.r + 2 and e.cool <= 0:
        e.cool = 0.72
        hurt(state, 12, "spider", True)


def _blank_enemy(kind: str, x: float, y: float, r: float) -> Enemy:
    return Enemy(kind, x, y, r, anim=random.random() * 4, home_x=x, home_y=y)


def _rooms_overlap(a, b, pad: int) -> bool:
    return a["x"] < b["x"] + b["w"] + pad and a["x"] + a["w"] + pad > b["x"] and a["y"] < b["y"] + b["h"] + pad and a["y"] + a["h"] + pad > b["y"]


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


def build_level(state: GameState) -> None:
    rng = mulberry32(_u32(state.seed + state.floor * 9973))
    tiles = [CEMENT] * (COLS * ROWS)
    for x in range(COLS):
        tiles[x] = REBAR
        tiles[(ROWS - 1) * COLS + x] = REBAR
    for y in range(ROWS):
        tiles[y * COLS] = REBAR
        tiles[y * COLS + COLS - 1] = REBAR

    rooms = [{"x": 2, "y": 2, "w": 8, "h": 7, "cx": 6, "cy": 5}]
    want = 4 + min(2, state.floor // 2)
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

    ribs = 6 + min(6, state.floor)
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
    sun_count = 1 + min(4, state.floor // 2)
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

    state.tiles = tiles
    state.cols = COLS
    state.rows = ROWS
    state.quota = 6 + state.floor * 2
    state.eaten = 0
    p = state.player
    p.x = (start["cx"] + 0.5) * TILE
    p.y = (start["cy"] + 0.5) * TILE
    p.vx = 0
    p.vy = 0
    p.facing = DOWN
    p.anim = 0
    p.chewing = False
    p.chew_t = 0
    p.knock_t = 0
    p.slow = 0
    p.iframe = 0
    p.flash = 0
    p.spawn_grace = 1.6
    p.sun_tick = 0.2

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
                if tile_solid(tiles[(ty + dy) * COLS + (tx + dx)]):
                    ortho += 1
            if ortho == 0:
                roomy.append((tx, ty))
            if ortho > 0:
                spider_spots.append((tx, ty))
    _shuffle(roomy, rng)
    _shuffle(spider_spots, rng)

    enemies = []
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

    n_potato = min(1 + state.floor, 5)
    n_heckler = min(state.floor, 4)
    n_spider = min(state.floor, 4)
    n_sun = min(1 + (state.floor - 1) // 2, 3)
    speed = 96 + min(50, state.floor * 6)

    for _ in range(n_potato):
        spot = take_roomy()
        if not spot:
            break
        e = _blank_enemy("potato", (spot[0] + 0.5) * TILE, (spot[1] + 0.5) * TILE, 22)
        d = ((speed, 0), (-speed, 0), (0, speed), (0, -speed))[math.floor(rng() * 4)]
        e.vx, e.vy = d
        enemies.append(e)
    for i in range(n_heckler):
        spot = spider_spots[i] if i < len(spider_spots) else (roomy[i] if i < len(roomy) else None)
        if not spot:
            break
        enemies.append(_blank_enemy("heckler", (spot[0] + 0.5) * TILE, (spot[1] + 0.5) * TILE, 10))
    for i in range(n_spider):
        idx = len(spider_spots) - 1 - i
        if idx < 0:
            break
        spot = spider_spots[idx]
        e = _blank_enemy("spider", (spot[0] + 0.5) * TILE, (spot[1] + 0.5) * TILE, 9)
        north = tile_solid(tiles[(spot[1] - 1) * COLS + spot[0]])
        south = tile_solid(tiles[(spot[1] + 1) * COLS + spot[0]])
        sp = 54
        if north or south:
            e.vx = -sp if rng() < 0.5 else sp
        else:
            e.vy = -sp if rng() < 0.5 else sp
        enemies.append(e)
    for i in range(n_sun):
        idx = len(roomy) - 1 - i
        if idx < 0:
            break
        spot = roomy[idx]
        e = _blank_enemy("sun", (spot[0] + 0.5) * TILE, (spot[1] + 0.5) * TILE, 22)
        ang = rng() * math.pi * 2
        sp = 32 + state.floor * 2
        e.vx = math.cos(ang) * sp
        e.vy = math.sin(ang) * sp
        enemies.append(e)

    state.enemies = enemies
    state.particles = []
    state.floats = []
    state.cam_ready = False
    state.intro = 1.5
    state.status = "play"
    state.death = ""
    state.floor_bonus = 0


def create_game(seed: int) -> GameState:
    state = GameState(seed=seed, tiles=[FLOOR] * (COLS * ROWS))
    build_level(state)
    return state


def advance(state: GameState) -> None:
    state.floor += 1
    build_level(state)


def update_camera(state: GameState, view_w: float, view_h: float, dt: float) -> None:
    map_w = state.cols * TILE
    map_h = state.rows * TILE
    target_x = map_w / 2 if map_w <= view_w else clamp(state.player.x, view_w / 2, map_w - view_w / 2)
    target_y = map_h / 2 if map_h <= view_h else clamp(state.player.y, view_h / 2, map_h - view_h / 2)
    if not state.cam_ready:
        state.cam_x = target_x
        state.cam_y = target_y
        state.cam_ready = True
        return
    k = 1 - math.exp(-10 * dt)
    state.cam_x += (target_x - state.cam_x) * k
    state.cam_y += (target_y - state.cam_y) * k


def step(state: GameState, ix: float, iy: float, dt: float) -> None:
    state.events.clear()
    state.time += dt
    if state.intro > 0:
        state.intro -= dt
    p = state.player
    if p.iframe > 0:
        p.iframe -= dt
    if p.flash > 0:
        p.flash -= dt
    if p.spawn_grace > 0:
        p.spawn_grace -= dt
    if p.slow > 0:
        p.slow -= dt
    if p.knock_t > 0:
        p.knock_t -= dt
    if p.hint_cool > 0:
        p.hint_cool -= dt
    if state.clink_cool > 0:
        state.clink_cool -= dt
    tick_bits(state, dt)
    if state.status != "play":
        p.vx = 0
        p.vy = 0
        return

    raw_x = sign(ix)
    raw_y = sign(iy)
    face_x, face_y = axis(raw_x, raw_y)
    if face_x < 0:
        p.facing = LEFT
    elif face_x > 0:
        p.facing = RIGHT
    elif face_y < 0:
        p.facing = UP
    elif face_y > 0:
        p.facing = DOWN

    chewing = update_chew(state, raw_x, raw_y, dt)
    vx, vy = ix, iy
    length = math.hypot(vx, vy)
    if length > 0:
        vx /= length
        vy /= length
    speed = PLAYER_SPEED * (0.55 if p.slow > 0 else 1)
    if chewing:
        speed = 0
    dx = vx * speed * dt
    dy = vy * speed * dt
    if p.knock_t > 0:
        dx = p.knock_x * dt
        dy = p.knock_y * dt
    ox, oy = p.x, p.y
    nx, ny, hit_x, hit_y = move_circle(state, p.x, p.y, p.r, dx, dy)
    p.x, p.y = nx, ny
    p.vx = (p.x - ox) / dt
    p.vy = (p.y - oy) / dt
    if not chewing and math.hypot(p.vx, p.vy) > 10:
        p.anim += dt * 9

    if not chewing and p.knock_t <= 0 and (hit_x or hit_y) and state.clink_cool <= 0 and (face_x or face_y):
        tx = math.floor((p.x + face_x * (p.r + 4)) / TILE)
        ty = math.floor((p.y + face_y * (p.r + 4)) / TILE)
        if get_tile(state, tx, ty) == REBAR:
            state.events.append("clink")
            state.clink_cool = 0.28
            state.shake = min(1, state.shake + 0.12)

    for enemy in state.enemies:
        if state.status != "play":
            break
        if enemy.kind == "heckler":
            update_heckler(state, enemy, dt)
        elif enemy.kind == "potato":
            update_bouncer(state, enemy, dt, "potato")
        elif enemy.kind == "sun":
            update_bouncer(state, enemy, dt, "sun")
        else:
            update_spider(state, enemy, dt)

    if state.status != "play":
        return

    tx = math.floor(p.x / TILE)
    ty = math.floor(p.y / TILE)
    burn = get_tile(state, tx, ty) == SUN
    if not burn:
        for enemy in state.enemies:
            if enemy.kind != "sun":
                continue
            if math.hypot(enemy.x - p.x, enemy.y - p.y) < p.r + enemy.r:
                burn = True
                break
    if burn:
        p.sun_tick -= dt
        if p.sun_tick <= 0:
            hurt(state, 4, "sun", False)
            p.sun_tick = 0.42
    else:
        p.sun_tick = min(p.sun_tick, 0.15)

    if state.status != "play":
        return
    if get_tile(state, tx, ty) == HATCH:
        if state.eaten >= state.quota:
            state.floor_bonus = 40 * state.floor
            state.score += state.floor_bonus
            state.status = "clear"
            state.events.append("hatch")
        elif p.hint_cool <= 0:
            push_float(state, p.x, p.y - 20, f"{state.quota - state.eaten} MORE", "info")
            p.hint_cool = 1.15
