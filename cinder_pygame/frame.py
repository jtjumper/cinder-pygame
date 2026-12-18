"""Frame loop for pygame.

A Frame is one screen. The App pumps events, steps the current frame on a
fixed timestep, then asks it to draw. Swap frames with App.set_frame.
"""

from __future__ import annotations

import pygame

STEP = 1 / 60


class Frame:
    app: "App | None" = None

    def enter(self, app: "App") -> None:
        self.app = app

    def leave(self) -> None:
        self.app = None

    def on_event(self, event: pygame.event.Event) -> None:
        return None

    def update(self, dt: float) -> None:
        return None

    def draw(self, screen: pygame.Surface) -> None:
        return None


class App:
    def __init__(self, size: tuple[int, int], title: str, fps: int = 60):
        pygame.init()
        pygame.display.set_caption(title)
        self.screen = pygame.display.set_mode(size)
        self.clock = pygame.time.Clock()
        self.fps = fps
        self.running = True
        self.frame: Frame | None = None
        self.size = size

    def set_frame(self, frame: Frame) -> None:
        if self.frame is not None:
            self.frame.leave()
        self.frame = frame
        frame.enter(self)

    def run(self) -> None:
        acc = 0.0
        while self.running and self.frame is not None:
            dt = self.clock.tick(self.fps) / 1000
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    self.running = False
                    break
                self.frame.on_event(event)
            if not self.running or self.frame is None:
                break
            acc = min(0.25, acc + dt)
            steps = 0
            while acc >= STEP and steps < 6:
                self.frame.update(STEP)
                acc -= STEP
                steps += 1
            self.frame.draw(self.screen)
            pygame.display.flip()
        pygame.quit()
