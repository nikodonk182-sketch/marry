from dataclasses import dataclass

import pygame

from .config import GROUND


@dataclass
class Player:
    x: float = 80.0
    y: float = GROUND - 32.0
    vx: float = 0.0
    vy: float = 0.0
    grounded: bool = True
    jumps: int = 0
    facing: int = 1
    shield: float = 0.0
    invincible: float = 0.0
    coyote: float = 0.0
    jump_buffer: float = 0.0

    @property
    def rect(self):
        return pygame.Rect(round(self.x), round(self.y), 24, 32)

    def update(self, dt, direction, running, solids, world_width):
        self.shield = max(0.0, self.shield - dt)
        self.invincible = max(0.0, self.invincible - dt)
        self.coyote = 0.09 if self.grounded else max(0.0, self.coyote - dt)
        self.jump_buffer = max(0.0, self.jump_buffer - dt)
        if self.jump_buffer and (self.coyote > 0 or self.jumps < 2):
            if not self.grounded and self.coyote <= 0 and self.jumps == 0:
                self.jumps = 1
            self.vy = -540.0 if self.jumps == 0 else -485.0
            self.jumps += 1
            self.grounded = False
            self.coyote = 0.0
            self.jump_buffer = 0.0
        target = direction * (290 if running else 205)
        accel = 1600 * dt
        self.vx += max(-accel, min(accel, target - self.vx))
        if direction:
            self.facing = direction
        self.x += self.vx * dt
        box = self.rect
        for solid in solids:
            if box.colliderect(solid):
                if self.vx > 0:
                    box.right = solid.left
                elif self.vx < 0:
                    box.left = solid.right
                self.x = float(box.x)
                self.vx = 0.0
        self.x = max(0.0, min(world_width - 24.0, self.x))
        self.vy = min(780, self.vy + 1450 * dt)
        self.y += self.vy * dt
        box = self.rect
        hit = None
        self.grounded = False
        for solid in solids:
            if box.colliderect(solid):
                if self.vy > 0:
                    box.bottom = solid.top
                    self.grounded = True
                    self.jumps = 0
                elif self.vy < 0:
                    box.top = solid.bottom
                    hit = solid
                self.y = float(box.y)
                self.vy = 0.0
        # Integer rendering must not make a stationary player alternate between
        # grounded/airborne while subpixel gravity accumulates above the floor.
        if self.vy >= 0 and any(box.bottom == s.top and box.move(0, 1).colliderect(s)
                                for s in solids):
            self.y = float(box.y)
            self.vy = 0.0
            self.grounded = True
            self.jumps = 0
        return hit


@dataclass
class Enemy:
    x: float
    y: float = GROUND - 28.0
    vx: float = -53.0
    alive: bool = True

    @property
    def rect(self):
        return pygame.Rect(round(self.x), round(self.y), 28, 28)

    def update(self, dt, solids):
        if not self.alive:
            return
        probe = pygame.Rect(round(self.x + (30 if self.vx > 0 else -3)),
                            round(self.y + 29), 2, 4)
        wall = self.rect.move(3 if self.vx > 0 else -3, 0)
        if not any(probe.colliderect(s) for s in solids) or any(
                wall.colliderect(s) for s in solids):
            self.vx *= -1
        self.x += self.vx * dt
