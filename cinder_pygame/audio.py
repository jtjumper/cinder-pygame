"""Short mixer tones. Silent if the audio device is missing."""

from __future__ import annotations

import io
import math
import struct
import wave

import pygame

_sounds: dict[str, pygame.mixer.Sound] = {}
muted = False
ready = False


def _tone(freq: float, ms: int, volume: float = 0.25, kind: str = "square") -> pygame.mixer.Sound:
    rate = 22050
    n = int(rate * ms / 1000)
    frames = bytearray()
    for i in range(n):
        t = i / rate
        env = 1 - i / max(1, n)
        if kind == "noise":
            sample = ((i * 1103515245 + 12345) & 0x7FFF) / 0x7FFF * 2 - 1
        else:
            sample = 1 if math.sin(2 * math.pi * freq * t) >= 0 else -1
        val = max(-32767, min(32767, int(sample * env * volume * 32767)))
        frames += struct.pack("<h", val)
    bio = io.BytesIO()
    with wave.open(bio, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(frames)
    bio.seek(0)
    return pygame.mixer.Sound(file=bio)


def init() -> None:
    global ready
    try:
        pygame.mixer.init(frequency=22050, size=-16, channels=1)
        _sounds.update(
            {
                "chew": _tone(180, 70, 0.18, "noise"),
                "eat": _tone(420, 120, 0.22),
                "hurt": _tone(140, 140, 0.28),
                "clink": _tone(880, 60, 0.16),
                "taunt": _tone(320, 90, 0.16),
                "hatch": _tone(520, 220, 0.22),
                "die": _tone(90, 320, 0.3),
                "bounce": _tone(240, 80, 0.18),
                "sizzle": _tone(700, 80, 0.1, "noise"),
                "lunge": _tone(160, 90, 0.2),
            }
        )
        ready = True
    except pygame.error:
        ready = False


def play(name: str) -> None:
    if muted or not ready:
        return
    sound = _sounds.get(name)
    if sound:
        sound.play()
