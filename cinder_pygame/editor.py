"""Paint a basement. Each cell is one character in the level file."""

from __future__ import annotations

import pygame

from cinder_pygame.frame import Frame
from cinder_pygame.generate import generate_level
from cinder_pygame.levels import (
    BRUSHES,
    Level,
    blank_level,
    cement_count,
    effective_quota,
    levels_dir,
    list_levels,
    next_level_path,
    save_level,
)
from cinder_pygame.view import (
    CREAM,
    CREAM_DIM,
    FLOOR_ALT,
    FLOOR_C,
    INK,
    ORANGE,
    PANEL,
    REBAR_C,
    SUN_C,
    Art,
)

PALETTE_W = 196
TOP = 56
BOTTOM = 70
MIN_SIZE = 3


class EditorFrame(Frame):
    on_test = None
    on_menu = None

    def __init__(self, best: dict, index: int = 0, resume: Level | None = None):
        self.best = best
        self.index = index
        self.resume = resume
        self.art: Art | None = None
        self.levels: list[Level] | None = None
        self.level: Level | None = None
        self.brush = "*"
        self.cursor = [2, 2]
        self.dirty = False
        self.undo: list[tuple[list[list[str]], int | None]] = []
        self.toast = ""
        self.toast_t = 0.0
        self._stroking = False
        self._stroke_recorded = False
        self._stroke_char = "*"
        self.hits: list[tuple[str, pygame.Rect]] = []
        self.cell = 32
        self.origin = (0, 0)

    def enter(self, app) -> None:
        super().enter(app)
        if self.art is None:
            self.art = Art()
        if self.levels is None:
            self.levels = list_levels()
            if not self.levels:
                level = blank_level()
                level.path = next_level_path()
                save_level(level)
                self.levels = [level]
            if self.resume is not None:
                self._adopt(self.resume)
            self.index = max(0, min(self.index, len(self.levels) - 1))
            self.level = self.levels[self.index]
            self._clamp_cursor()
            self.dirty = self._differs_from_disk()
            self.undo.clear()

    def _adopt(self, resume: Level) -> None:
        assert self.levels is not None
        if resume.path is None:
            return
        for i, level in enumerate(self.levels):
            if level.path == resume.path:
                self.levels[i] = resume
                self.index = i
                return
        self.levels.append(resume)
        self.index = len(self.levels) - 1

    def _differs_from_disk(self) -> bool:
        level = self.level
        if level is None or level.path is None or not level.path.is_file():
            return True
        try:
            return level.path.read_text(encoding="utf-8") != _dump(level)
        except OSError:
            return True

    def update(self, dt: float) -> None:
        if self.toast_t > 0:
            self.toast_t = max(0.0, self.toast_t - dt)

    def on_event(self, event: pygame.event.Event) -> None:
        if self.level is None or self.app is None:
            return
        self._layout(self.app.screen)
        if event.type == pygame.MOUSEBUTTONDOWN:
            self._mouse_down(event)
        elif event.type == pygame.MOUSEBUTTONUP:
            self._stroking = False
        elif event.type == pygame.MOUSEMOTION and self._stroking:
            cell = self._cell_at(event.pos)
            if cell is not None:
                self._stroke(cell)
        elif event.type == pygame.MOUSEWHEEL:
            self._cycle_brush(-event.y)
        elif event.type == pygame.KEYDOWN:
            self._key(event)

    def _mouse_down(self, event: pygame.event.Event) -> None:
        hit = self._hit(event.pos)
        if hit is not None and not hit.startswith("brush:"):
            self._command(hit)
            return
        if hit is not None and hit.startswith("brush:"):
            self.brush = hit.split(":", 1)[1]
            return
        cell = self._cell_at(event.pos)
        if cell is None:
            return
        if event.button == 2:
            self.brush = self.level.grid[cell[1]][cell[0]]
            self.cursor = [cell[0], cell[1]]
            return
        if event.button in (1, 3):
            self._stroking = True
            self._stroke_recorded = False
            self._stroke_char = self.brush if event.button == 1 else "."
            self._stroke(cell)

    def _key(self, event: pygame.event.Event) -> None:
        ctrl = bool(event.mod & (pygame.KMOD_CTRL | pygame.KMOD_META))
        shift = bool(event.mod & pygame.KMOD_SHIFT)
        if event.key == pygame.K_ESCAPE:
            self._leave()
            return
        if ctrl and event.key == pygame.K_s:
            self._save()
            return
        if ctrl and event.key == pygame.K_z:
            self._undo()
            return
        if event.key in (pygame.K_LEFT, pygame.K_RIGHT, pygame.K_UP, pygame.K_DOWN):
            if ctrl:
                self._resize_key(event.key)
            else:
                self._move_cursor(event.key, shift)
            return
        if event.key in (pygame.K_MINUS, pygame.K_KP_MINUS):
            self._bump_quota(-1)
            return
        if event.key in (pygame.K_EQUALS, pygame.K_KP_PLUS):
            self._bump_quota(1)
            return
        if event.key == pygame.K_a:
            self._quota_auto()
            return
        if event.key in (pygame.K_LEFTBRACKET, pygame.K_PAGEUP):
            self._goto(self.index - 1)
            return
        if event.key in (pygame.K_RIGHTBRACKET, pygame.K_PAGEDOWN):
            self._goto(self.index + 1)
            return
        if event.key == pygame.K_n:
            self._new()
            return
        if event.key == pygame.K_r and not ctrl:
            self._randomize()
            return
        if event.key == pygame.K_t:
            self._test()
            return
        if event.key in (pygame.K_BACKSPACE, pygame.K_DELETE):
            self._paint_cursor(".")
            return
        if event.key in (pygame.K_SPACE, pygame.K_RETURN):
            self._paint_cursor(self.brush)
            return
        ch = event.unicode
        if ch in {brush[0] for brush in BRUSHES}:
            self.brush = ch

    def _command(self, name: str) -> None:
        if name == "prev":
            self._goto(self.index - 1)
        elif name == "next":
            self._goto(self.index + 1)
        elif name == "quota-":
            self._bump_quota(-1)
        elif name == "quota+":
            self._bump_quota(1)
        elif name == "auto":
            self._quota_auto()
        elif name == "undo":
            self._undo()
        elif name == "save":
            self._save()
        elif name == "test":
            self._test()
        elif name == "new":
            self._new()
        elif name == "random":
            self._randomize()
        elif name == "menu":
            self._leave()
        elif name == "w-":
            self._resize(0, -1)
        elif name == "w+":
            self._resize(0, 1)
        elif name == "h-":
            self._resize(-1, 0)
        elif name == "h+":
            self._resize(1, 0)

    def _cycle_brush(self, step: int) -> None:
        chars = [brush[0] for brush in BRUSHES]
        i = chars.index(self.brush) if self.brush in chars else 0
        self.brush = chars[(i + step) % len(chars)]

    def _move_cursor(self, key: int, paint: bool) -> None:
        dx = (key == pygame.K_RIGHT) - (key == pygame.K_LEFT)
        dy = (key == pygame.K_DOWN) - (key == pygame.K_UP)
        self.cursor[0] = max(0, min(self.level.cols - 1, self.cursor[0] + dx))
        self.cursor[1] = max(0, min(self.level.rows - 1, self.cursor[1] + dy))
        if paint:
            self._paint_cursor(self.brush)

    def _resize_key(self, key: int) -> None:
        if key == pygame.K_RIGHT:
            self._resize(0, 1)
        elif key == pygame.K_LEFT:
            self._resize(0, -1)
        elif key == pygame.K_DOWN:
            self._resize(1, 0)
        elif key == pygame.K_UP:
            self._resize(-1, 0)

    def _paint_cursor(self, ch: str) -> None:
        self._stroke_recorded = False
        self._stroke_char = ch
        self._stroke((self.cursor[0], self.cursor[1]))

    def _stroke(self, cell: tuple[int, int]) -> None:
        tx, ty = cell
        self.cursor = [tx, ty]
        ch = self._stroke_char
        if self.level.grid[ty][tx] == ch:
            return
        if not self._stroke_recorded:
            self._snapshot()
            self._stroke_recorded = True
        self._set_cell(tx, ty, ch)

    def _set_cell(self, tx: int, ty: int, ch: str) -> None:
        grid = self.level.grid
        if ch == "@":
            for y, row in enumerate(grid):
                for x, cur in enumerate(row):
                    if cur == "@" and (x, y) != (tx, ty):
                        row[x] = "."
        grid[ty][tx] = ch
        self.dirty = True

    def _snapshot(self) -> None:
        self.undo.append(([row[:] for row in self.level.grid], self.level.quota))
        if len(self.undo) > 40:
            self.undo.pop(0)

    def _undo(self) -> None:
        if not self.undo:
            self._toast("Nothing to undo")
            return
        grid, quota = self.undo.pop()
        self.level.grid = grid
        self.level.quota = quota
        self.dirty = True
        self._clamp_cursor()

    def _bump_quota(self, delta: int) -> None:
        cement = cement_count(self.level)
        current = cement if self.level.quota is None else self.level.quota
        nxt = max(0, min(cement, current + delta))
        if self.level.quota == nxt:
            return
        self._snapshot()
        self.level.quota = nxt
        self.dirty = True

    def _quota_auto(self) -> None:
        if self.level.quota is None:
            return
        self._snapshot()
        self.level.quota = None
        self.dirty = True

    def _resize(self, drow: int, dcol: int) -> None:
        grid = self.level.grid
        cols = self.level.cols
        rows = self.level.rows
        if dcol < 0 and cols <= MIN_SIZE:
            return
        if drow < 0 and rows <= MIN_SIZE:
            return
        self._snapshot()
        if dcol > 0:
            ch = "#" if all(row[-1] == "#" for row in grid) else "."
            for row in grid:
                row.append(ch)
        elif dcol < 0:
            for row in grid:
                row.pop()
        if drow > 0:
            ch = "#" if all(cell == "#" for cell in grid[-1]) else "."
            grid.append([ch] * self.level.cols)
        elif drow < 0:
            grid.pop()
        self.dirty = True
        self._clamp_cursor()

    def _clamp_cursor(self) -> None:
        if self.level is None or not self.level.grid:
            return
        self.cursor[0] = max(0, min(self.level.cols - 1, self.cursor[0]))
        self.cursor[1] = max(0, min(self.level.rows - 1, self.cursor[1]))

    def _save(self) -> None:
        path = save_level(self.level)
        self.dirty = False
        self._toast(f"Saved {path.name}")

    def _goto(self, index: int) -> None:
        if index < 0 or index >= len(self.levels):
            return
        if index == self.index:
            return
        if self.dirty:
            self._save()
        self.index = index
        self.level = self.levels[index]
        self.undo.clear()
        self.dirty = False
        self.cursor = [1, 1]
        self._clamp_cursor()

    def _new(self) -> None:
        if self.dirty:
            self._save()
        level = blank_level()
        level.path = next_level_path()
        save_level(level)
        self.levels.append(level)
        self.index = len(self.levels) - 1
        self.level = level
        self.undo.clear()
        self.dirty = False
        self.cursor = [2, 2]
        self._toast(f"New {level.path.name}")

    def _test(self) -> None:
        if not any(ch == "@" for row in self.level.grid for ch in row):
            self._toast("Place a cat (@) first")
            return
        if not any(ch == "H" for row in self.level.grid for ch in row):
            self._toast("No hatch — you can look, but not finish")
        self._save()
        launch = EditorFrame.on_test
        if launch is None or self.app is None:
            self._toast("Test play is not hooked up")
            return
        launch(self.app, self.best, self.level, self.index + 1)

    def _randomize(self) -> None:
        floor = self.index + 1
        rolled = generate_level(floor)
        self._snapshot()
        self.level.grid = rolled.grid
        self.level.quota = rolled.quota
        self.dirty = True
        self.cursor = [1, 1]
        self._clamp_cursor()
        self._toast(f"Randomized floor {floor}")

    def _leave(self) -> None:
        if self.dirty:
            self._save()
        if EditorFrame.on_menu is not None and self.app is not None:
            EditorFrame.on_menu(self.app, self.best)

    def _toast(self, text: str) -> None:
        self.toast = text
        self.toast_t = 2.4

    def _layout(self, screen: pygame.Surface) -> None:
        assert self.art is not None and self.level is not None
        w, h = screen.get_size()
        self.hits = []
        board = pygame.Rect(PALETTE_W, TOP, w - PALETTE_W, h - TOP - BOTTOM)
        cols = max(1, self.level.cols)
        rows = max(1, self.level.rows)
        cell = max(6, min(40, board.w // cols, board.h // rows))
        self.cell = cell
        gw, gh = cols * cell, rows * cell
        self.origin = (board.x + (board.w - gw) // 2, board.y + (board.h - gh) // 2)
        y = TOP + 8
        for ch, _name, _key in BRUSHES:
            rect = pygame.Rect(10, y, PALETTE_W - 20, 32)
            self.hits.append((f"brush:{ch}", rect))
            y += 34
        y += 12
        self._pair(y, "W", "w-", "w+")
        self._pair(y + 34, "H", "h-", "h+")
        y += 34 + 34 + 10
        self.hits.append(("random", pygame.Rect(10, y, PALETTE_W - 20, 32)))
        self.hits.append(("menu", pygame.Rect(10, y + 38, PALETTE_W - 20, 32)))
        self.hits.append(("prev", pygame.Rect(12, 12, 36, 32)))
        name = self.level.path.name if self.level.path else "untitled.txt"
        if self.dirty:
            name += "  ·"
        name_w = self.art.hud.size(name)[0]
        self.hits.append(("next", pygame.Rect(56 + name_w + 8, 12, 36, 32)))
        qx = 56 + name_w + 52
        self.hits.append(("quota-", pygame.Rect(qx, 12, 32, 32)))
        self.hits.append(("quota+", pygame.Rect(qx + 36, 12, 32, 32)))
        self.hits.append(("auto", pygame.Rect(qx + 76, 12, 64, 32)))
        x = w - 12
        for bid, width in (("new", 72), ("test", 72), ("save", 72), ("undo", 72)):
            x -= width
            self.hits.append((bid, pygame.Rect(x, 12, width - 8, 32)))
            x -= 6

    def _pair(self, y: int, caption: str, minus: str, plus: str) -> None:
        self.hits.append((f"cap:{caption}", pygame.Rect(10, y, 24, 28)))
        self.hits.append((minus, pygame.Rect(40, y, 36, 28)))
        self.hits.append((plus, pygame.Rect(82, y, 36, 28)))

    def _hit(self, pos: tuple[int, int]) -> str | None:
        for name, rect in reversed(self.hits):
            if rect.collidepoint(pos):
                return name
        return None

    def _cell_at(self, pos: tuple[int, int]) -> tuple[int, int] | None:
        if self.level is None:
            return None
        ox, oy = self.origin
        tx = (pos[0] - ox) // self.cell
        ty = (pos[1] - oy) // self.cell
        if tx < 0 or ty < 0 or tx >= self.level.cols or ty >= self.level.rows:
            return None
        return int(tx), int(ty)

    def draw(self, screen: pygame.Surface) -> None:
        if self.level is None or self.art is None:
            return
        self._layout(screen)
        art = self.art
        screen.fill(INK)
        pygame.draw.rect(screen, PANEL, pygame.Rect(0, 0, screen.get_width(), TOP))
        pygame.draw.rect(screen, PANEL, pygame.Rect(0, screen.get_height() - BOTTOM, screen.get_width(), BOTTOM))
        self._draw_top(screen)
        self._draw_palette(screen)
        self._draw_grid(screen)
        help_1 = "Click paints    Right erases    Wheel picks    Middle samples    1–0 or the character"
        help_2 = "Arrows move    Shift paints    Ctrl+S save    Ctrl+Z undo    [ ] level    R random    T test    Esc menu"
        toast = self.toast if self.toast_t > 0 else help_1
        color = ORANGE if self.toast_t > 0 else CREAM
        line = art.small.render(toast, True, color)
        screen.blit(line, (16, screen.get_height() - BOTTOM + 10))
        sub = art.small.render(help_2, True, CREAM_DIM)
        screen.blit(sub, (16, screen.get_height() - 30))
        where = art.tiny.render(f"{self.cursor[0]},{self.cursor[1]}", True, CREAM_DIM)
        screen.blit(where, (screen.get_width() - where.get_width() - 16, screen.get_height() - 30))

    def _draw_top(self, screen: pygame.Surface) -> None:
        art = self.art
        self._arrow(screen, "prev", -1)
        name = self.level.path.name if self.level.path else "untitled.txt"
        if self.dirty:
            name += "  ·"
        label = art.hud.render(name, True, ORANGE if self.dirty else CREAM)
        screen.blit(label, (56, 18))
        self._arrow(screen, "next", 1)
        cement = cement_count(self.level)
        need = effective_quota(self.level)
        if self.level.quota is None:
            quota = f"quota all {cement}"
        else:
            quota = f"quota {need}"
            if self.level.quota > cement:
                quota = f"quota {self.level.quota}  only {cement} cement"
        q = art.hud.render(quota, True, CREAM)
        auto = self._rect("auto")
        if auto is not None:
            screen.blit(q, (auto.right + 12, 18))
        self._pill(screen, "quota-", "-", False)
        self._pill(screen, "quota+", "+", False)
        self._pill(screen, "auto", "Auto", self.level.quota is None)
        self._pill(screen, "undo", "Undo", False)
        self._pill(screen, "save", "Save", False)
        self._pill(screen, "test", "Test", False)
        self._pill(screen, "new", "New", False)

    def _draw_palette(self, screen: pygame.Surface) -> None:
        art = self.art
        for ch, name, key in BRUSHES:
            rect = self._rect(f"brush:{ch}")
            if rect is None:
                continue
            selected = ch == self.brush
            pygame.draw.rect(screen, ORANGE if selected else PANEL, rect, border_radius=8)
            if not selected:
                pygame.draw.rect(screen, (70, 58, 48), rect, 1, border_radius=8)
            glyph = art.hud.render(ch if ch != " " else ".", True, INK if selected else CREAM)
            screen.blit(glyph, (rect.x + 10, rect.centery - glyph.get_height() // 2))
            title = art.small.render(name, True, INK if selected else CREAM)
            screen.blit(title, (rect.x + 36, rect.centery - title.get_height() // 2))
            hot = art.tiny.render(key, True, INK if selected else CREAM_DIM)
            screen.blit(hot, (rect.right - hot.get_width() - 10, rect.centery - hot.get_height() // 2))
        for caption in ("W", "H"):
            rect = self._rect(f"cap:{caption}")
            if rect is None:
                continue
            label = art.small.render(caption, True, CREAM_DIM)
            screen.blit(label, label.get_rect(midleft=(rect.x, rect.centery)))
        for bid in ("w-", "w+", "h-", "h+"):
            self._pill(screen, bid, "-" if bid.endswith("-") else "+", False)
        self._pill(screen, "random", "Random", False)
        self._pill(screen, "menu", "Menu", False)

    def _draw_grid(self, screen: pygame.Surface) -> None:
        art = self.art
        ox, oy = self.origin
        cell = self.cell
        grid = self.level.grid
        hover = None
        if self.app is not None:
            hover = self._cell_at(pygame.mouse.get_pos())
        for ty, row in enumerate(grid):
            for tx, ch in enumerate(row):
                rect = pygame.Rect(ox + tx * cell, oy + ty * cell, cell, cell)
                self._blit_cell(screen, art, ch, tx, ty, rect)
        if hover is not None:
            rect = pygame.Rect(ox + hover[0] * cell, oy + hover[1] * cell, cell, cell)
            pygame.draw.rect(screen, CREAM, rect, 1)
        cx, cy = self.cursor
        rect = pygame.Rect(ox + cx * cell, oy + cy * cell, cell, cell)
        pygame.draw.rect(screen, ORANGE, rect, 2)

    def _blit_cell(self, screen, art: Art, ch: str, tx: int, ty: int, rect: pygame.Rect) -> None:
        floor = FLOOR_ALT if (tx + ty) % 2 else FLOOR_C
        if ch == "#":
            img = art.sheets.get("rebar")
            if img:
                screen.blit(pygame.transform.scale(img, rect.size), rect)
            else:
                pygame.draw.rect(screen, REBAR_C, rect)
            return
        if ch == "*":
            img = art.sheets.get("cement")
            if img:
                screen.blit(pygame.transform.scale(img, rect.size), rect)
            else:
                pygame.draw.rect(screen, (201, 191, 176), rect)
            return
        pygame.draw.rect(screen, floor, rect)
        if ch == "H":
            img = art.sheets.get("hatch")
            if img:
                screen.blit(pygame.transform.scale(img, rect.size), rect)
            else:
                pygame.draw.rect(screen, ORANGE, rect.inflate(-8, -8), 2)
            return
        if ch == "S":
            pygame.draw.circle(screen, SUN_C, rect.center, max(3, rect.w // 3))
            return
        sprite = _spawn_sprite(art, ch, rect.w)
        if sprite is not None:
            screen.blit(sprite, sprite.get_rect(center=rect.center))
            return
        if ch not in (".", " "):
            glyph = art.tiny.render(ch, True, CREAM)
            screen.blit(glyph, glyph.get_rect(center=rect.center))

    def _rect(self, name: str) -> pygame.Rect | None:
        for bid, rect in self.hits:
            if bid == name:
                return rect
        return None

    def _pill(self, screen: pygame.Surface, name: str, text: str, on: bool) -> None:
        rect = self._rect(name)
        if rect is None or self.art is None:
            return
        pygame.draw.rect(screen, ORANGE if on else INK, rect, border_radius=8)
        pygame.draw.rect(screen, ORANGE if on else (90, 74, 62), rect, 1, border_radius=8)
        label = self.art.hud.render(text, True, INK if on else CREAM)
        screen.blit(label, label.get_rect(center=rect.center))

    def _arrow(self, screen: pygame.Surface, name: str, sign: int) -> None:
        rect = self._rect(name)
        if rect is None:
            return
        pygame.draw.rect(screen, INK, rect, border_radius=8)
        pygame.draw.rect(screen, (90, 74, 62), rect, 1, border_radius=8)
        cx, cy = rect.center
        if sign < 0:
            points = [(cx + 6, cy - 8), (cx - 7, cy), (cx + 6, cy + 8)]
        else:
            points = [(cx - 6, cy - 8), (cx + 7, cy), (cx - 6, cy + 8)]
        pygame.draw.polygon(screen, CREAM, points)


def _dump(level: Level) -> str:
    from cinder_pygame.levels import dump_level

    return dump_level(level)


def _spawn_sprite(art: Art, ch: str, size: int) -> pygame.Surface | None:
    if ch == "@":
        return art.frame("cat", 4, 4, 0, 0, max(8, size - 4))
    if ch == "P":
        return art.frame("potato", 2, 2, 0, 0, max(8, size - 6))
    if ch == "!":
        return art.frame("heckler", 2, 2, 0, 0, max(8, size - 6))
    if ch == "8":
        return art.frame("spider", 2, 2, 0, 0, max(8, size - 8))
    if ch == "O":
        return art.frame("sun", 2, 2, 0, 0, max(8, size - 4))
    return None
