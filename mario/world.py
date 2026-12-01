"""Simulation and progression, independent of the window and menu."""

from dataclasses import asdict

import pygame

from .config import DOWNED_SECONDS, GROUND, RESCUE_SECONDS, TILE
from .entities import Enemy, Player
from .levels import LEVELS, Level
from .mechanics import CooperativeGate, can_rescue


ENEMY_SCORES = {"walker": 200, "hopper": 250, "flyer": 300}


class World:
    def __init__(self, player_count=1):
        if type(player_count) is not int or player_count not in (1, 2):
            raise ValueError("只支持单人或双人模式")
        self.player_count = player_count
        self.player_coins = [0] * player_count
        self.player_kills = [0] * player_count
        self.player_rescues = [0] * player_count
        self.player_deaths = [0] * player_count
        self.total_elapsed = 0.0
        self.score = 0
        self.coins = 0
        self.lives = 3
        self.stage_score = 0
        self.stage_coins = 0
        self.events = []
        self.fx_events = []
        self.enter_level(0)

    def enter_level(self, index):
        self.level = Level(index)
        self.players = [Player(x=80.0 + i * 40) for i in range(self.player_count)]
        self.enemies = [Enemy(float(x * TILE)) for x in self.level.spec.enemies]
        for tile_x, kind, tile_y, span in self.level.spec.special_enemies:
            x = float(tile_x * TILE)
            y = GROUND - 28.0 if tile_y is None else float(tile_y * TILE)
            self.enemies.append(Enemy(x, y=y, kind=kind, base_y=y,
                                      patrol_min=(tile_x - span) * TILE if span else 0.0,
                                      patrol_max=(tile_x + span) * TILE if span else 0.0))
        self.fx_events.clear()
        self.collected = set()
        self.used_blocks = set()
        self.used_shields = set()
        self.checkpoints = [False] * self.player_count
        self.finished = [False] * self.player_count
        self.downed = [0.0] * self.player_count
        self.rescue_progress = [0.0] * self.player_count
        self.gate = CooperativeGate(self.level.gate_rect, self.level.switches)
        self.remaining = 180.0
        self.elapsed = 0.0
        self.phase = "playing"
        self.stage_score = self.score
        self.stage_coins = self.coins

    @property
    def player(self):
        return self.players[0]

    @property
    def checkpoint(self):
        return self.checkpoints[0]

    @checkpoint.setter
    def checkpoint(self, value):
        self.checkpoints[0] = value

    def jump(self, index=0):
        if not self.finished[index] and not self.downed[index]:
            self.players[index].jump_buffer = 0.12

    @property
    def collision_solids(self):
        if self.gate.opened:
            return self.level.solids
        return self.level.solids + [self.gate.barrier]

    def knock_down(self, index):
        if self.player_count == 1:
            self.die(index)
            return
        player = self.players[index]
        player.vx = 0.0
        player.jump_buffer = 0.0
        self.downed[index] = DOWNED_SECONDS
        self.rescue_progress[index] = 0.0
        self.events.append("downed")
        self.fx_events.append(("downed", *player.rect.center, index))

    def _update_rescues(self, dt, interactions):
        for index, timer in enumerate(self.downed):
            if not timer:
                continue
            helper_index = 1 - index
            helper = self.players[helper_index]
            target = self.players[index]
            if (interactions[helper_index] and not self.downed[helper_index]
                    and can_rescue(helper, target, self.collision_solids)):
                self.rescue_progress[index] += dt
                if self.rescue_progress[index] + 1e-9 >= RESCUE_SECONDS:
                    self.downed[index] = 0.0
                    self.rescue_progress[index] = 0.0
                    target.invincible = 2.0
                    self.player_rescues[helper_index] += 1
                    self.events.append("revive")
                    self.fx_events.append(("revive", *target.rect.center, helper_index))
                    continue
            else:
                self.rescue_progress[index] = 0.0
            self.downed[index] = max(0.0, timer - dt)
            if self.downed[index] <= 1e-9:
                self.die(index)
                if self.phase == "game_over":
                    return

    def add_coin(self, index=0):
        self.player_coins[index] += 1
        self.coins += 1
        self.score += 100
        if self.coins % 30 == 0:
            self.lives = min(9, self.lives + 1)
            self.events.append("life")
        self.events.append("coin")

    def _respawn(self, index):
        spawn_x = self.level.checkpoint_x if self.checkpoints[index] else 80 + index * 40
        self.players[index] = Player(x=float(spawn_x), invincible=2.0)
        self.downed[index] = 0.0
        self.rescue_progress[index] = 0.0

    def die(self, index=0):
        self.lives -= 1
        self.player_deaths[index] += 1
        self.events.append("hurt")
        if self.lives <= 0:
            self.phase = "game_over"
            return
        self._respawn(index)
        self.remaining = max(60.0, self.remaining)

    def advance(self):
        if self.phase != "clear":
            return
        if self.level.index + 1 == len(LEVELS):
            self.phase = "victory"
        else:
            self.enter_level(self.level.index + 1)

    def update(self, dt, direction=0, running=False, direction2=0, running2=False,
               rescue1=False, rescue2=False):
        if self.phase != "playing":
            return
        self.elapsed += dt
        self.total_elapsed += dt
        self.remaining = max(0.0, self.remaining - dt)
        if self.remaining <= 0:
            active = [i for i in range(self.player_count) if not self.finished[i]]
            self.die(active[0])
            if self.phase == "playing":
                for index in active[1:]:
                    self._respawn(index)
            return
        if self.gate.update(dt, self.players, self.downed, self.finished):
            self.events.append("gate")
            self.fx_events.append(("gate", *self.gate.barrier.center, 0))
        solids = self.collision_solids
        for enemy in self.enemies:
            enemy.update(dt, solids)

        controls = ((direction, running), (direction2, running2))
        for index, player in enumerate(self.players):
            if self.finished[index]:
                continue
            if self.downed[index]:
                player.update(dt, 0, False, solids, self.level.width)
                if player.y > 700:
                    self.die(index)
                    if self.phase == "game_over":
                        return
                continue
            previous_bottom = player.rect.bottom
            direction_i, running_i = controls[index]
            hit = player.update(dt, direction_i, running_i, solids, self.level.width)
            if hit is not None:
                for i, block in enumerate(self.level.blocks):
                    if (hit is block and i not in self.used_blocks
                            and self.level.coin_owner(i, self.player_count) == index):
                        self.used_blocks.add(i)
                        self.add_coin(index)
                        self.fx_events.append(("coin", block.centerx, block.top, index))
            box = player.rect
            for i, (x, y) in enumerate(self.level.coins):
                if (i not in self.collected
                        and self.level.coin_owner(i, self.player_count) == index
                        and box.colliderect(pygame.Rect(x - 9, y - 12, 18, 24))):
                    self.collected.add(i)
                    self.add_coin(index)
                    self.fx_events.append(("coin", x, y, index))
            for i, (x, y) in enumerate(self.level.shields):
                if i not in self.used_shields and box.colliderect(pygame.Rect(x - 14, y - 14, 28, 28)):
                    self.used_shields.add(i)
                    player.shield = 12.0
                    self.score += 200
                    self.events.append("shield")
                    self.fx_events.append(("shield", x, y, index))
            died = False
            for enemy in self.enemies:
                if not enemy.alive or not box.colliderect(enemy.rect):
                    continue
                stomp = player.vy > 0 and previous_bottom <= enemy.rect.top + 10
                if stomp or player.shield > 0:
                    enemy.alive = False
                    self.score += ENEMY_SCORES[enemy.kind]
                    self.player_kills[index] += 1
                    self.events.append("stomp")
                    self.fx_events.append(("stomp", *enemy.rect.center, index))
                    if stomp:
                        player.vy = -340.0
                        player.y = float(enemy.rect.top - 32)
                        player.jumps = 1
                elif player.invincible <= 0:
                    self.knock_down(index)
                    died = True
                    break
            if self.phase == "game_over":
                return
            if died:
                continue
            if player.y > 700:
                self.die(index)
                if self.phase == "game_over":
                    return
                continue
            if not self.checkpoints[index] and player.x >= self.level.checkpoint_x:
                self.checkpoints[index] = True
                self.events.append("checkpoint")
                self.fx_events.append(("checkpoint", self.level.checkpoint_x, GROUND - 48, index))
            if player.x >= self.level.goal:
                self.finished[index] = True
                player.x = float(self.level.goal + index * 28)
                player.y = GROUND - 32.0
                player.vx = player.vy = 0.0
                player.grounded = True
                player.jumps = 0
                player.jump_buffer = 0.0
                self.events.append("finish")
        if self.player_count == 2:
            self._update_rescues(dt, (rescue1, rescue2))
            if self.phase == "game_over":
                return
        if all(self.finished):
            self.score += int(self.remaining) * 10 + 1000
            self.phase = "clear"
            self.events.append("clear")
            self.fx_events.append(("clear", self.level.goal, GROUND - 80, 0))

    def snapshot(self):
        return {"version": 4, "player_count": self.player_count,
                "player_kills": list(self.player_kills), "player_rescues": list(self.player_rescues),
                "player_deaths": list(self.player_deaths), "total_elapsed": self.total_elapsed,
                "gate": {"opened": self.gate.opened, "remaining": self.gate.remaining},
                "downed": list(self.downed), "rescue_progress": list(self.rescue_progress),
                "player_coins": list(self.player_coins), "level": self.level.index, "score": self.score,
                "coins": self.coins, "lives": self.lives, "stage_score": self.stage_score,
                "stage_coins": self.stage_coins, "remaining": self.remaining,
                "elapsed": self.elapsed, "checkpoints": list(self.checkpoints),
                "finished": list(self.finished), "phase": self.phase,
                "players": [asdict(p) for p in self.players],
                "enemies": [asdict(e) for e in self.enemies],
                "collected": sorted(self.collected), "used_blocks": sorted(self.used_blocks),
                "used_shields": sorted(self.used_shields)}
