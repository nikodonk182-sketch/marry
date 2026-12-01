"""Simulation and progression, independent of the window and menu."""

from dataclasses import asdict

import pygame

from .config import GROUND
from .entities import Enemy, Player
from .levels import LEVELS, Level


class World:
    def __init__(self):
        self.score = 0
        self.coins = 0
        self.lives = 3
        self.stage_score = 0
        self.stage_coins = 0
        self.events = []
        self.enter_level(0)

    def enter_level(self, index):
        self.level = Level(index)
        self.player = Player()
        self.enemies = [Enemy(float(x * 32)) for x in self.level.spec.enemies]
        self.collected = set()
        self.used_blocks = set()
        self.used_shields = set()
        self.checkpoint = False
        self.remaining = 180.0
        self.elapsed = 0.0
        self.phase = "playing"
        self.stage_score = self.score
        self.stage_coins = self.coins

    def jump(self):
        self.player.jump_buffer = 0.12

    def add_coin(self):
        self.coins += 1
        self.score += 100
        if self.coins % 30 == 0:
            self.lives = min(9, self.lives + 1)
            self.events.append("life")
        self.events.append("coin")

    def die(self):
        self.lives -= 1
        self.events.append("hurt")
        if self.lives <= 0:
            self.phase = "game_over"
            return
        self.player = Player(x=float(self.level.checkpoint_x if self.checkpoint else 80),
                             invincible=2.0)
        self.remaining = max(60.0, self.remaining)

    def advance(self):
        if self.phase != "clear":
            return
        if self.level.index + 1 == len(LEVELS):
            self.phase = "victory"
        else:
            self.enter_level(self.level.index + 1)

    def update(self, dt, direction=0, running=False):
        if self.phase != "playing":
            return
        self.elapsed += dt
        self.remaining = max(0.0, self.remaining - dt)
        previous_bottom = self.player.rect.bottom
        hit = self.player.update(dt, direction, running, self.level.solids, self.level.width)
        if hit is not None:
            for i, block in enumerate(self.level.blocks):
                if hit is block and i not in self.used_blocks:
                    self.used_blocks.add(i)
                    self.add_coin()
        box = self.player.rect
        for i, (x, y) in enumerate(self.level.coins):
            if i not in self.collected and box.colliderect(pygame.Rect(x - 9, y - 12, 18, 24)):
                self.collected.add(i)
                self.add_coin()
        for i, (x, y) in enumerate(self.level.shields):
            if i not in self.used_shields and box.colliderect(pygame.Rect(x - 14, y - 14, 28, 28)):
                self.used_shields.add(i)
                self.player.shield = 12.0
                self.score += 200
                self.events.append("shield")
        for enemy in self.enemies:
            enemy.update(dt, self.level.solids)
            if not enemy.alive or not box.colliderect(enemy.rect):
                continue
            stomp = self.player.vy > 0 and previous_bottom <= enemy.rect.top + 10
            if stomp or self.player.shield > 0:
                enemy.alive = False
                self.score += 200
                self.events.append("stomp")
                if stomp:
                    self.player.vy = -340.0
                    self.player.y = float(enemy.rect.top - 32)
                    self.player.jumps = 1
            elif self.player.invincible <= 0:
                self.die()
                return
        if self.player.y > 700 or self.remaining <= 0:
            self.die()
            return
        if not self.checkpoint and self.player.x >= self.level.checkpoint_x:
            self.checkpoint = True
            self.events.append("checkpoint")
        if self.player.x >= self.level.goal:
            self.score += int(self.remaining) * 10 + 1000
            self.phase = "clear"
            self.events.append("clear")

    def snapshot(self):
        return {"version": 1, "level": self.level.index, "score": self.score,
                "coins": self.coins, "lives": self.lives, "stage_score": self.stage_score,
                "stage_coins": self.stage_coins, "remaining": self.remaining,
                "elapsed": self.elapsed, "checkpoint": self.checkpoint, "phase": self.phase,
                "player": asdict(self.player), "enemies": [asdict(e) for e in self.enemies],
                "collected": sorted(self.collected), "used_blocks": sorted(self.used_blocks),
                "used_shields": sorted(self.used_shields)}
