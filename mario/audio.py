"""Small synthesized sound cues; unavailable audio never prevents play."""

import math
from array import array

import pygame


class Audio:
    def __init__(self):
        self.muted = False
        self.sounds = {}
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(22050, -16, 1, 512)
            rate, format_, channels = pygame.mixer.get_init()
            if format_ != -16:
                return
            for name, notes in {"coin": (880, 1320), "stomp": (180, 120),
                                "shield": (440, 660, 880), "hurt": (220, 165, 110),
                                "checkpoint": (523, 659, 784), "life": (660, 880, 1100),
                                "clear": (523, 659, 784, 1046), "jump": (370, 500),
                                "gate": (392, 523, 784), "downed": (294, 220, 147),
                                "revive": (440, 587, 880)}.items():
                samples = array("h")
                for note in notes:
                    count = int(rate * .065)
                    for i in range(count):
                        value = int(3500 * (1 - i / count) * math.sin(2 * math.pi * note * i / rate))
                        samples.extend([value] * channels)
                self.sounds[name] = pygame.mixer.Sound(buffer=samples)
        except pygame.error:
            self.sounds = {}

    def play(self, name):
        if not self.muted and name in self.sounds:
            self.sounds[name].play()
