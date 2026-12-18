"""Draw a Cinder basement with the shared sprite sheets."""

from __future__ import annotations

import math
import sys
from pathlib import Path

import pygame

from cinder_pygame.sim import (
    CEMENT,
    CHEW_TIME,
    DOWN,
    FLOOR,
    HATCH,
    REBAR,
    SUN,
    TILE,
    GameState,
    get_tile,
    update_camera,
)

INK = (22, 17, 14)
PANEL = (44, 36, 28)
FLOOR_C = (58, 52, 44)
FLOOR_ALT = (69, 61, 52)
CREAM = (243, 234, 223)
CREAM_DIM = (179, 163, 148)
ORANGE = (242, 107, 29)
RUST = (196, 81, 44)
CEMENT_C = (201, 191, 176)
REBAR_C = (36, 31, 28)
SUN_C = (240, 193, 74)
POTATO = (196, 132, 58)

def _sprite_dir() -> Path:
    bundled = getattr(sys, "_MEIPASS", None)
    if bundled:
        packed = Path(bundled) / "public" / "sprites"
        if packed.is_dir():
            return packed
    here = Path(__file__).resolve()
    for base in (here.parents[1], here.parent.parent):
        candidate = base / "public" / "sprites"
        if candidate.is_dir():
            return candidate
    return here.parents[1] / "public" / "sprites"


SPRITE_DIR = _sprite_dir()


def _search_dirs():
    dirs = []
    bundled = getattr(sys, "_MEIPASS", None)
    if bundled:
        dirs.append(Path(bundled))
    here = Path(__file__).resolve()
    dirs.append(here.parent)
    dirs.append(here.parents[1])
    return dirs


def find_asset(*parts: str) -> Path | None:
    for base in _search_dirs():
        path = base.joinpath(*parts)
        if path.is_file():
            return path
    return None


def _load_font(filename: str, size: int) -> pygame.font.Font:
    pygame.font.init()
    path = find_asset("fonts", filename) or find_asset("cinder_pygame", "fonts", filename)
    if path is not None:
        return pygame.font.Font(str(path), size)
    return pygame.font.Font(None, size)


def cover_blit(screen: pygame.Surface, image: pygame.Surface) -> None:
    sw, sh = screen.get_size()
    iw, ih = image.get_size()
    scale = max(sw / iw, sh / ih)
    size = (max(1, int(iw * scale)), max(1, int(ih * scale)))
    scaled = pygame.transform.smoothscale(image, size)
    screen.blit(scaled, ((sw - size[0]) // 2, (sh - size[1]) // 2))


def _load(name: str) -> pygame.Surface | None:
    path = SPRITE_DIR / f"{name}.png"
    if not path.exists():
        return None
    return pygame.image.load(str(path)).convert_alpha()


class Art:
    def __init__(self):
        self.sheets = {name: _load(name) for name in ("cat", "heckler", "potato", "spider", "sun", "cement", "rebar", "hatch")}
        hero = find_asset("public", "art", "hero.jpg")
        self.hero = pygame.image.load(str(hero)).convert() if hero else None
        self.font = _load_font("LiberationSerif-Bold.ttf", 32)
        self.display = _load_font("LiberationSerif-Bold.ttf", 68)
        self.tag = _load_font("LiberationSerif-Regular.ttf", 22)
        self.small = _load_font("LiberationSans-Regular.ttf", 18)
        self.hud = _load_font("LiberationSans-Bold.ttf", 18)
        self.tiny = _load_font("LiberationSans-Bold.ttf", 18)
        self._cache: dict[tuple, pygame.Surface] = {}

    def frame(self, name: str, cols: int, rows: int, col: int, row: int, size: int) -> pygame.Surface | None:
        sheet = self.sheets.get(name)
        if sheet is None:
            return None
        key = (name, col, row, size)
        hit = self._cache.get(key)
        if hit is not None:
            return hit
        sw = sheet.get_width() // cols
        sh = sheet.get_height() // rows
        cut = sheet.subsurface(pygame.Rect(col * sw, row * sh, sw, sh))
        scaled = pygame.transform.scale(cut, (size, size))
        self._cache[key] = scaled
        return scaled


def world_to_screen(state: GameState, x: float, y: float, view: pygame.Rect, shake: tuple[float, float]):
    return (
        view.x + (x - state.cam_x) + view.w / 2 + shake[0],
        view.y + (y - state.cam_y) + view.h / 2 + shake[1],
    )


def draw_world(screen: pygame.Surface, art: Art, state: GameState, view: pygame.Rect, dt: float) -> None:
    update_camera(state, view.w, view.h, dt)
    state.shake = max(0, state.shake - dt * 2.4)
    mag = state.shake * 5
    shake = (math.sin(state.time * 47) * mag, math.cos(state.time * 53) * mag)

    screen.fill(INK)
    clip = screen.get_clip()
    screen.set_clip(view)

    x0 = max(0, math.floor((state.cam_x - view.w / 2) / TILE) - 1)
    y0 = max(0, math.floor((state.cam_y - view.h / 2) / TILE) - 1)
    x1 = min(state.cols - 1, math.ceil((state.cam_x + view.w / 2) / TILE) + 1)
    y1 = min(state.rows - 1, math.ceil((state.cam_y + view.h / 2) / TILE) + 1)
    hatch_open = state.eaten >= state.quota

    for ty in range(y0, y1 + 1):
        for tx in range(x0, x1 + 1):
            tile = get_tile(state, tx, ty)
            sx, sy = world_to_screen(state, tx * TILE, ty * TILE, view, shake)
            rect = pygame.Rect(round(sx), round(sy), TILE, TILE)
            if tile == REBAR:
                img = art.sheets.get("rebar")
                if img:
                    screen.blit(pygame.transform.scale(img, (TILE, TILE)), rect)
                else:
                    pygame.draw.rect(screen, REBAR_C, rect)
            elif tile == CEMENT:
                img = art.sheets.get("cement")
                if img:
                    screen.blit(pygame.transform.scale(img, (TILE, TILE)), rect)
                else:
                    pygame.draw.rect(screen, CEMENT_C, rect)
                    pygame.draw.rect(screen, (110, 103, 92), rect, 1)
            elif tile == HATCH:
                pygame.draw.rect(screen, FLOOR_C, rect)
                img = art.sheets.get("hatch")
                if img:
                    screen.blit(pygame.transform.scale(img, (TILE, TILE)), rect)
                if hatch_open:
                    pygame.draw.rect(screen, ORANGE, rect.inflate(-6, -6), 2)
            elif tile == SUN:
                pygame.draw.rect(screen, FLOOR_ALT if (tx + ty) % 2 else FLOOR_C, rect)
                pygame.draw.circle(screen, SUN_C, rect.center, 14)
            else:
                pygame.draw.rect(screen, FLOOR_ALT if (tx + ty) % 2 else FLOOR_C, rect)

    for enemy in state.enemies:
        _draw_enemy(screen, art, state, enemy, view, shake)
    _draw_cat(screen, art, state, view, shake)

    for bit in state.particles:
        sx, sy = world_to_screen(state, bit.x, bit.y, view, shake)
        color = CEMENT_C if bit.kind == "crumb" else ORANGE
        pygame.draw.circle(screen, color, (round(sx), round(sy)), 2)

    for flo in state.floats:
        sx, sy = world_to_screen(state, flo.x, flo.y, view, shake)
        color = ORANGE if flo.tone == "heal" else RUST if flo.tone == "hurt" else CREAM
        label = art.tiny.render(flo.text, True, color)
        screen.blit(label, (sx - label.get_width() / 2, sy))

    screen.set_clip(clip)
    for enemy in state.enemies:
        if enemy.kind != "heckler" or enemy.shout_t <= 0 or not enemy.shout:
            continue
        sx, sy = world_to_screen(state, enemy.x, enemy.y - 36, view, shake)
        bubble = art.tiny.render(enemy.shout, True, INK)
        pad = pygame.Rect(0, 0, bubble.get_width() + 16, bubble.get_height() + 10)
        pad.center = (round(sx), round(sy))
        pad.clamp_ip(screen.get_rect().inflate(-8, -8))
        pygame.draw.rect(screen, CREAM, pad, border_radius=6)
        pygame.draw.rect(screen, INK, pad, 1, border_radius=6)
        screen.blit(bubble, bubble.get_rect(center=pad.center))


def _draw_cat(screen, art: Art, state: GameState, view, shake) -> None:
    p = state.player
    if p.flash > 0 and int(state.time * 24) % 2 == 0:
        return
    sx, sy = world_to_screen(state, p.x, p.y, view, shake)
    col = (1 if int(state.time * 14) % 2 == 0 else 0) if p.chewing else int(p.anim) % 4
    row = 0 if p.facing == DOWN else p.facing
    sprite = art.frame("cat", 4, 4, col, row, 38)
    if sprite:
        screen.blit(sprite, sprite.get_rect(center=(round(sx), round(sy))))
    else:
        pygame.draw.ellipse(screen, ORANGE, pygame.Rect(sx - 12, sy - 10, 24, 20))
    if p.chewing:
        frac = min(1, p.chew_t / CHEW_TIME)
        rect = pygame.Rect(0, 0, 46, 46)
        rect.center = (round(sx), round(sy))
        pygame.draw.arc(screen, ORANGE, rect, math.pi / 2, math.pi / 2 + frac * math.tau, 3)


def _draw_enemy(screen, art: Art, state, enemy, view, shake) -> None:
    sx, sy = world_to_screen(state, enemy.x, enemy.y, view, shake)
    frame = int(enemy.anim) % 4
    col = frame % 2
    row = frame // 2
    if enemy.kind == "sun":
        pygame.draw.circle(screen, (*SUN_C, ), (round(sx), round(sy)), 22)
        sprite = art.frame("sun", 2, 2, col, row, 52)
        if sprite:
            screen.blit(sprite, sprite.get_rect(center=(round(sx), round(sy))))
        return
    size = 40 if enemy.kind == "potato" else 36 if enemy.kind == "spider" else 38
    sprite = art.frame(enemy.kind, 2, 2, col, row, size)
    if sprite:
        screen.blit(sprite, sprite.get_rect(center=(round(sx), round(sy))))
        return
    color = POTATO if enemy.kind == "potato" else INK if enemy.kind == "spider" else RUST
    pygame.draw.circle(screen, color, (round(sx), round(sy)), size // 3)


def draw_hud(screen: pygame.Surface, art: Art, state: GameState) -> None:
    bar = pygame.Rect(16, 12, 220, 10)
    pygame.draw.rect(screen, PANEL, bar, border_radius=4)
    fill = bar.copy()
    fill.w = int(bar.w * max(0, state.player.hp) / state.player.max_hp)
    pygame.draw.rect(screen, ORANGE, fill, border_radius=4)
    left = art.hud.render(f"FLOOR {state.floor}   {math.ceil(state.player.hp)} hp", True, CREAM)
    mid = art.hud.render(f"CEMENT {state.eaten}/{state.quota}", True, CREAM)
    score = art.hud.render(str(state.score), True, CREAM)
    screen.blit(left, (16, 26))
    screen.blit(mid, (screen.get_width() // 2 - mid.get_width() // 2, 16))
    screen.blit(score, (screen.get_width() - score.get_width() - 16, 16))


def draw_card(screen: pygame.Surface, art: Art, kicker: str, title: str, body: str, buttons: list[str]) -> None:
    card = pygame.Rect(0, 0, 460, 280)
    card.center = screen.get_rect().center
    shade = pygame.Surface(screen.get_size(), pygame.SRCALPHA)
    shade.fill((22, 17, 14, 150))
    screen.blit(shade, (0, 0))
    pygame.draw.rect(screen, PANEL, card, border_radius=16)
    y = card.y + 28
    kick = art.tiny.render(kicker, True, CREAM_DIM)
    screen.blit(kick, (card.centerx - kick.get_width() // 2, y))
    y += 28
    head = art.font.render(title, True, CREAM)
    screen.blit(head, (card.centerx - head.get_width() // 2, y))
    y += 52
    for line in _wrap(body, 42):
        text = art.small.render(line, True, CREAM_DIM)
        screen.blit(text, (card.centerx - text.get_width() // 2, y))
        y += 22
    y = card.bottom - 36 - 48 * len(buttons)
    for i, label in enumerate(buttons):
        rect = pygame.Rect(card.x + 36, y + i * 52, card.w - 72, 44)
        pygame.draw.rect(screen, ORANGE if i == 0 else INK, rect, border_radius=22)
        if i:
            pygame.draw.rect(screen, CREAM_DIM, rect, 1, border_radius=22)
        text = art.hud.render(label, True, INK if i == 0 else CREAM)
        screen.blit(text, text.get_rect(center=rect.center))


def _wrap(text: str, width: int) -> list[str]:
    words = text.split()
    lines: list[str] = []
    cur = ""
    for word in words:
        nxt = word if not cur else f"{cur} {word}"
        if len(nxt) > width:
            if cur:
                lines.append(cur)
            cur = word
        else:
            cur = nxt
    if cur:
        lines.append(cur)
    return lines
