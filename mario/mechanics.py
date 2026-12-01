"""Cooperative pressure plates, a timed solo gate and rescue proximity."""

from dataclasses import dataclass

import pygame

from .config import GATE_OPEN_SECONDS, RESCUE_DISTANCE


@dataclass
class CooperativeGate:
    barrier: pygame.Rect
    pads: tuple
    opened: bool = False
    remaining: float = 0.0

    def pressed(self, players, downed, finished):
        result = []
        for index, player in enumerate(players):
            pad = self.pads[index]
            box = player.rect
            result.append(not downed[index] and not finished[index] and player.grounded
                          and box.bottom == pad.bottom and box.right > pad.left and box.left < pad.right)
        return result

    def update(self, dt, players, downed, finished):
        before = self.opened
        pressed = self.pressed(players, downed, finished)
        if len(players) == 2:
            self.opened = self.opened or all(pressed)
        else:
            self.remaining = GATE_OPEN_SECONDS if pressed[0] else max(0.0, self.remaining - dt)
            # Delay closing while a body occupies the doorway to avoid trapping
            # or crushing a player, including a player being rescued there.
            if self.opened and any(p.rect.colliderect(self.barrier) for p in players):
                self.remaining = max(self.remaining, dt)
            self.opened = self.remaining > 0
        return self.opened and not before


def can_rescue(helper, target, solids):
    start, end = helper.rect.center, target.rect.center
    distance_squared = (start[0] - end[0]) ** 2 + (start[1] - end[1]) ** 2
    return distance_squared <= RESCUE_DISTANCE ** 2 and not any(s.clipline(start, end) for s in solids)
