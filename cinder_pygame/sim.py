"""Cinder simulation. Same rules as the browser game."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

from cinder_pygame.levels import SPAWN_OF, TILE_OF, Level, blank_level, list_levels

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


_SPAWN_R = {"potato": 22, "heckler": 10, "spider": 9, "sun": 22}
_NAME_TILE = {"floor": FLOOR, "cement": CEMENT, "rebar": REBAR, "hatch": HATCH, "sun": SUN}


def _tile_at(tiles: list[int], cols: int, rows: int, tx: int, ty: int) -> int:
    if tx < 0 or ty < 0 or tx >= cols or ty >= rows:
        return REBAR
    return tiles[ty * cols + tx]


def _spawn_enemy(tiles: list[int], cols: int, rows: int, floor: int, kind: str, tx: int, ty: int, index: int) -> Enemy:
    enemy = _blank_enemy(kind, (tx + 0.5) * TILE, (ty + 0.5) * TILE, _SPAWN_R[kind])
    if kind == "potato":
        speed = 96 + min(50, floor * 6)
        enemy.vx, enemy.vy = ((speed, 0), (0, speed), (-speed, 0), (0, -speed))[index % 4]
    elif kind == "spider":
        speed = 54
        north = tile_solid(_tile_at(tiles, cols, rows, tx, ty - 1))
        south = tile_solid(_tile_at(tiles, cols, rows, tx, ty + 1))
        if north or south:
            enemy.vx = speed if index % 2 == 0 else -speed
        else:
            enemy.vy = speed if index % 2 == 0 else -speed
    elif kind == "sun":
        ang = (index + 1) * (math.pi / 3)
        speed = 32 + floor * 2
        enemy.vx = math.cos(ang) * speed
        enemy.vy = math.sin(ang) * speed
    return enemy


def apply_level(state: GameState, level: Level) -> None:
    """Load a character map. Health and score are kept."""
    rows = level.rows
    cols = level.cols
    if rows == 0 or cols == 0:
        raise ValueError("level is empty")
    tiles: list[int] = []
    spawns: list[tuple[str, int, int]] = []
    player: tuple[int, int] | None = None
    for ty, row in enumerate(level.grid):
        for tx, ch in enumerate(row):
            spawn = SPAWN_OF.get(ch)
            if spawn == "player":
                if player is None:
                    player = (tx, ty)
                tiles.append(FLOOR)
            elif spawn:
                spawns.append((spawn, tx, ty))
                tiles.append(FLOOR)
            else:
                tiles.append(_NAME_TILE[TILE_OF.get(ch, "floor")])
    if player is None:
        for ty in range(rows):
            for tx in range(cols):
                if not tile_solid(tiles[ty * cols + tx]):
                    player = (tx, ty)
                    break
            if player is not None:
                break
    if player is None:
        player = (0, 0)
    cement = sum(1 for tile in tiles if tile == CEMENT)
    if level.quota is None:
        quota = cement
    else:
        quota = max(0, min(level.quota, cement))
    state.tiles = tiles
    state.cols = cols
    state.rows = rows
    state.quota = quota
    state.eaten = 0
    px, py = player
    p = state.player
    p.x = (px + 0.5) * TILE
    p.y = (py + 0.5) * TILE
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
    p.hint_cool = 0
    counts = {"potato": 0, "spider": 0, "sun": 0, "heckler": 0}
    enemies = []
    for kind, tx, ty in spawns:
        enemies.append(_spawn_enemy(tiles, cols, rows, state.floor, kind, tx, ty, counts[kind]))
        counts[kind] += 1
    state.enemies = enemies
    state.particles = []
    state.floats = []
    state.cam_ready = False
    state.intro = 1.5
    state.status = "play"
    state.death = ""
    state.floor_bonus = 0
    state.shake = 0
    state.hit_stop = 0
    state.clink_cool = 0


def create_game(seed: int = 0, level: Level | None = None, floor: int = 1) -> GameState:
    state = GameState(seed=seed)
    if level is None:
        levels = list_levels()
        level = levels[0] if levels else blank_level()
        floor = 1
    state.floor = max(1, floor)
    apply_level(state, level)
    return state


def advance(state: GameState) -> None:
    levels = list_levels()
    if state.floor >= len(levels):
        state.status = "won"
        return
    state.floor += 1
    apply_level(state, levels[state.floor - 1])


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
