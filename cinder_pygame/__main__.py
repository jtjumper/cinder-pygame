"""Cinder, the basement cat, as a pygame app."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pygame

from cinder_pygame import audio
from cinder_pygame.editor import EditorFrame
from cinder_pygame.frame import App, Frame
from cinder_pygame.levels import Level, list_levels
from cinder_pygame.sim import advance, create_game, death_line, step
from cinder_pygame.view import INK, CREAM, CREAM_DIM, ORANGE, Art, cover_blit, draw_card, draw_hud, draw_world

SAVE = Path.home() / ".cinder-best.json"
WIDTH, HEIGHT = 960, 688
HUD = 48


def read_best() -> dict:
    try:
        data = json.loads(SAVE.read_text())
        return {"score": int(data.get("score") or 0), "floor": int(data.get("floor") or 0)}
    except (OSError, ValueError, TypeError):
        return {"score": 0, "floor": 0}


def write_best(score: int, floor: int) -> dict:
    prev = read_best()
    nxt = {"score": max(prev["score"], score), "floor": max(prev["floor"], floor)}
    try:
        SAVE.write_text(json.dumps(nxt))
    except OSError:
        pass
    return nxt


def card_button_rects(screen: pygame.Surface, count: int) -> list[pygame.Rect]:
    card = pygame.Rect(0, 0, 460, 280)
    card.center = screen.get_rect().center
    y = card.bottom - 36 - 48 * count
    return [pygame.Rect(card.x + 36, y + i * 52, card.w - 72, 44) for i in range(count)]


def held_axis() -> tuple[float, float]:
    keys = pygame.key.get_pressed()
    x = float((keys[pygame.K_d] or keys[pygame.K_RIGHT]) - (keys[pygame.K_a] or keys[pygame.K_LEFT]))
    y = float((keys[pygame.K_s] or keys[pygame.K_DOWN]) - (keys[pygame.K_w] or keys[pygame.K_UP]))
    return x, y


class MenuFrame(Frame):
    def __init__(self, best: dict):
        self.best = best
        self.art: Art | None = None
        self.start_rect = pygame.Rect(0, 0, 0, 0)
        self.edit_rect = pygame.Rect(0, 0, 0, 0)

    def enter(self, app: App) -> None:
        super().enter(app)
        if self.art is None:
            self.art = Art()

    def on_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.start_rect.collidepoint(event.pos):
                self.app.set_frame(PlayFrame(self.best))
            elif self.edit_rect.collidepoint(event.pos):
                self.app.set_frame(EditorFrame(self.best))
        elif event.type == pygame.KEYDOWN and event.key in (pygame.K_RETURN, pygame.K_SPACE):
            self.app.set_frame(PlayFrame(self.best))
        elif event.type == pygame.KEYDOWN and event.key == pygame.K_e:
            self.app.set_frame(EditorFrame(self.best))
        elif event.type == pygame.KEYDOWN and event.key == pygame.K_m:
            audio.muted = not audio.muted

    def draw(self, screen: pygame.Surface) -> None:
        art = self.art
        if art.hero is not None:
            cover_blit(screen, art.hero)
        else:
            screen.fill(INK)
        panel = pygame.Rect(screen.get_width() - 400, 0, 400, screen.get_height())
        shade = pygame.Surface(panel.size, pygame.SRCALPHA)
        shade.fill((22, 17, 14, 214))
        screen.blit(shade, panel.topleft)

        title = art.display.render("CINDER", True, CREAM)
        shadow = art.display.render("CINDER", True, INK)
        title_pos = (48, 72)
        screen.blit(shadow, (title_pos[0] + 3, title_pos[1] + 3))
        screen.blit(title, title_pos)
        tag = art.tag.render("EAT THE WALL", True, CREAM)
        tag_shadow = art.tag.render("EAT THE WALL", True, INK)
        tag_pos = (52, title_pos[1] + title.get_height() + 6)
        screen.blit(tag_shadow, (tag_pos[0] + 2, tag_pos[1] + 2))
        screen.blit(tag, tag_pos)

        x = panel.x + 28
        y = 48
        head = art.font.render("CINDER", True, CREAM)
        screen.blit(head, (x, y))
        y += head.get_height() + 4
        kicker = art.tag.render("EAT THE WALL", True, ORANGE)
        screen.blit(kicker, (x, y))
        y += 44
        lines = [
            "An orange cat gets health by eating cement.",
            "Rebar does not care about your teeth.",
            "Hecklers, sunlight, potatoes, and spiders.",
            "",
            "Levels are text. ******** is cement.",
            "WASD or arrows. Hold into pale",
            "cement to chew. Eat the quota,",
            "then stand on the hatch.",
            "",
            f"Best {self.best['score']}    floor {self.best['floor']}",
            "Enter starts.  E edits.  M mutes.",
        ]
        for line in lines:
            text = art.small.render(line, True, CREAM if line else CREAM_DIM)
            screen.blit(text, (x, y))
            y += 24 if line else 10
        self.start_rect = pygame.Rect(x, y + 16, panel.w - 56, 48)
        pygame.draw.rect(screen, ORANGE, self.start_rect, border_radius=24)
        label = art.hud.render("Start", True, INK)
        screen.blit(label, label.get_rect(center=self.start_rect.center))
        self.edit_rect = pygame.Rect(x, self.start_rect.bottom + 10, panel.w - 56, 48)
        pygame.draw.rect(screen, INK, self.edit_rect, border_radius=24)
        pygame.draw.rect(screen, CREAM_DIM, self.edit_rect, 1, border_radius=24)
        edit = art.hud.render("Edit levels", True, CREAM)
        screen.blit(edit, edit.get_rect(center=self.edit_rect.center))


class PlayFrame(Frame):
    def __init__(self, best: dict, level: Level | None = None, campaign: bool = True, floor: int = 1):
        self.best = best
        self.level = level
        self.campaign = campaign
        self.floor = floor
        self.sim = None
        self.paused = False
        self.art: Art | None = None

    def enter(self, app: App) -> None:
        super().enter(app)
        if self.art is None:
            self.art = Art()
        if self.sim is None:
            self.level_count = len(list_levels())
            if self.campaign:
                self.sim = create_game()
            else:
                self.sim = create_game(level=self.level, floor=self.floor)

    def _buttons(self) -> list[str]:
        sim = self.sim
        if sim is None:
            return []
        if self.paused and sim.status == "play":
            return ["Resume", "Editor"] if not self.campaign else ["Resume"]
        if sim.status == "dead":
            return ["Retry", "Editor"] if not self.campaign else ["Try again", "Menu"]
        if sim.status == "clear":
            if not self.campaign:
                return ["Retry", "Editor"]
            if sim.floor >= self.level_count:
                return ["Finish", "Menu"]
            return ["Deeper", "Menu"]
        if sim.status == "won":
            return ["Menu"]
        return []

    def _primary(self) -> None:
        sim = self.sim
        if self.paused and sim.status == "play":
            self.paused = False
            return
        if not self.campaign and sim.status in ("dead", "clear"):
            self.app.set_frame(PlayFrame(self.best, level=self.level, campaign=False, floor=self.floor))
            return
        if sim.status == "dead":
            self.app.set_frame(PlayFrame(self.best))
            return
        if sim.status == "clear":
            advance(sim)
            self.paused = False
            return
        if sim.status == "won":
            self._menu()

    def _secondary(self) -> None:
        if not self.campaign:
            self._editor()
            return
        self._menu()

    def _menu(self) -> None:
        self.app.set_frame(MenuFrame(self.best))

    def _editor(self) -> None:
        index = max(0, self.floor - 1)
        self.app.set_frame(EditorFrame(self.best, index=index, resume=self.level))

    def on_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and self.app:
            buttons = self._buttons()
            if not buttons:
                return
            rects = card_button_rects(self.app.screen, len(buttons))
            if rects[0].collidepoint(event.pos):
                self._primary()
            elif len(rects) > 1 and rects[1].collidepoint(event.pos):
                self._secondary()
            return
        if event.type != pygame.KEYDOWN:
            return
        if event.key == pygame.K_m:
            audio.muted = not audio.muted
            return
        if not self.campaign and event.key == pygame.K_BACKSPACE:
            self._editor()
            return
        sim = self.sim
        if event.key == pygame.K_ESCAPE and sim.status == "play":
            self.paused = not self.paused
            return
        if event.key in (pygame.K_RETURN, pygame.K_SPACE):
            if self._buttons():
                self._primary()
            return
        if event.key == pygame.K_ESCAPE and self._buttons():
            if len(self._buttons()) > 1:
                self._secondary()
            else:
                self._primary()

    def update(self, dt: float) -> None:
        sim = self.sim
        if self.paused or sim.status != "play":
            if sim.hit_stop > 0:
                sim.hit_stop = 0
            return
        if sim.hit_stop > 0:
            sim.hit_stop = max(0, sim.hit_stop - dt)
            return
        x, y = held_axis()
        step(sim, x, y, dt)
        for name in sim.events:
            audio.play(name)
        if self.campaign and sim.status in ("dead", "clear"):
            self.best = write_best(sim.score, sim.floor)

    def draw(self, screen: pygame.Surface) -> None:
        art = self.art
        sim = self.sim
        view = pygame.Rect(0, HUD, screen.get_width(), screen.get_height() - HUD)
        draw_world(screen, art, sim, view, 1 / 60)
        pygame.draw.rect(screen, INK, pygame.Rect(0, 0, screen.get_width(), HUD))
        draw_hud(screen, art, sim)
        buttons = self._buttons()
        if self.paused and sim.status == "play":
            body = "Backspace returns to the editor." if not self.campaign else "Esc or Enter to keep chewing."
            draw_card(screen, art, "PAUSED", "Hold still.", body, buttons)
        elif sim.status == "dead":
            draw_card(
                screen,
                art,
                "OUT OF HEALTH",
                death_line(sim.death),
                f"Floor {sim.floor} · score {sim.score}. Cement was the only meal that put you back together.",
                buttons,
            )
        elif sim.status == "clear":
            if self.campaign and sim.floor >= self.level_count:
                body = "That was the last floor. The hatch opens onto daylight."
            elif self.campaign:
                body = "The hatch opens onto a worse basement. Health and score come with you."
            else:
                body = "Quota met. The hatch works."
            draw_card(screen, art, f"FLOOR {sim.floor} CLEAR", f"+{sim.floor_bonus}", body, buttons)
        elif sim.status == "won":
            draw_card(
                screen,
                art,
                "BASEMENT CLEARED",
                str(sim.score),
                "Every floor is chewed through. Edit the text maps if you want a longer basement.",
                buttons,
            )


def _play_test(app: App, best: dict, level: Level, floor: int) -> None:
    app.set_frame(PlayFrame(best, level=level, campaign=False, floor=floor))


def _editor_menu(app: App, best: dict) -> None:
    app.set_frame(MenuFrame(best))


EditorFrame.on_test = _play_test
EditorFrame.on_menu = _editor_menu


def main() -> None:
    audio.init()
    app = App((WIDTH, HEIGHT), "CINDER")
    best = read_best()
    if "--edit" in sys.argv[1:]:
        app.set_frame(EditorFrame(best))
    else:
        app.set_frame(MenuFrame(best))
    app.run()


if __name__ == "__main__":
    main()
