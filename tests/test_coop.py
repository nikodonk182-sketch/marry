"""Two independent players, exclusive coin ownership and save compatibility."""

import copy
import os
import tempfile
import unittest
from collections import defaultdict
from pathlib import Path
from unittest.mock import patch

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

import pygame

from mario.app import GameApp
from mario.config import GROUND, STEP, WIDTH
from mario.storage import SaveError, SaveStore, restore
from mario.world import World


class CoopTests(unittest.TestCase):
    def setUp(self):
        self.world = World(2)

    def place_at_coin(self, player, coin):
        x, y = self.world.level.coins[coin]
        p = self.world.players[player]
        p.x, p.y, p.vy = x - 12, y - 16, 0

    def test_independent_movement_and_jump(self):
        self.world.jump(1)
        for _ in range(30):
            self.world.update(STEP, -1, False, 1, True)
        self.assertLess(self.world.players[0].x, 80)
        self.assertGreater(self.world.players[1].x, 120)
        self.assertEqual(self.world.players[0].y, GROUND - 32)
        self.assertLess(self.world.players[1].y, GROUND - 32)

    def test_each_player_cannot_collect_the_other_color(self):
        for player, wrong_coin in ((0, 1), (1, 0)):
            with self.subTest(player=player):
                self.world = World(2)
                self.world.players[1 - player].x = 0
                self.place_at_coin(player, wrong_coin)
                self.world.update(STEP)
                self.assertNotIn(wrong_coin, self.world.collected)
                self.assertEqual(self.world.player_coins, [0, 0])

    def test_both_collect_only_their_own_coins_once(self):
        self.place_at_coin(0, 0)
        self.place_at_coin(1, 1)
        for _ in range(5):
            self.world.update(STEP)
        self.assertEqual(self.world.player_coins, [1, 1])
        self.assertEqual(self.world.coins, 2)
        self.assertEqual(self.world.score, 200)
        self.assertEqual(self.world.collected, {0, 1})

    def test_overlapping_players_do_not_steal_coins(self):
        for player in (0, 1):
            self.place_at_coin(player, 1)
        self.world.update(STEP)
        self.assertEqual(self.world.player_coins, [0, 1])
        self.assertEqual(self.world.coins, 1)

    def test_question_blocks_follow_same_ownership(self):
        self.world.level.coins = []  # Isolate block rewards from nearby loose coins.
        block = self.world.level.blocks[1]  # Blue / 2P.
        for index in (0, 1):
            p = self.world.players[index]
            p.x, p.y, p.vy = float(block.x + 4), float(block.bottom + 2), -200
            for _ in range(5):
                self.world.update(STEP)
            self.assertEqual(1 in self.world.used_blocks, index == 1)
        self.assertEqual(self.world.player_coins, [0, 1])

    def test_checkpoints_and_death_are_independent(self):
        self.world.players[1].x = float(self.world.level.checkpoint_x)
        self.world.update(STEP)
        self.assertEqual(self.world.checkpoints, [False, True])
        other = self.world.players[0]
        self.world.players[1].y = 701
        self.world.update(STEP)
        self.assertIs(self.world.players[0], other)
        self.assertEqual(self.world.players[1].x, self.world.level.checkpoint_x)
        self.assertEqual(self.world.lives, 2)
        self.assertGreater(self.world.players[1].invincible, 0)

    def test_shield_belongs_only_to_the_picker(self):
        x, y = self.world.level.shields[0]
        self.world.players[1].x, self.world.players[1].y = x - 12, y - 16
        self.world.update(STEP)
        self.assertEqual(self.world.players[0].shield, 0)
        self.assertEqual(self.world.players[1].shield, 12)

    def test_wait_for_both_at_finish_and_retain_mode(self):
        self.world.players[0].x = float(self.world.level.goal)
        self.world.update(STEP)
        self.assertEqual(self.world.phase, "playing")
        self.assertEqual(self.world.finished, [True, False])
        waiting = copy.copy(self.world.players[0])
        self.world.jump(0)
        self.world.update(STEP, -1, True)
        self.assertEqual(self.world.players[0], waiting)
        self.world.players[1].x = float(self.world.level.goal)
        self.world.update(STEP)
        self.assertEqual(self.world.phase, "clear")
        self.assertEqual(self.world.finished, [True, True])
        self.world.advance()
        self.assertEqual(self.world.player_count, 2)
        self.assertEqual(self.world.finished, [False, False])
        self.assertEqual(self.world.level.index, 1)

    def test_timeout_costs_one_shared_life(self):
        self.world.remaining = 0
        self.world.update(STEP)
        self.assertEqual(self.world.lives, 2)
        self.assertEqual([p.x for p in self.world.players], [80, 120])
        self.assertTrue(all(p.invincible > 0 for p in self.world.players))

    def test_three_coop_levels_reachable_using_both_controls(self):
        for level in range(3):
            with self.subTest(level=level):
                self.world.enter_level(level)
                for enemy in self.world.enemies:
                    enemy.alive = False
                # Approach each color's pressure plate using real movement,
                # stopping 1P there while 2P travels to the farther plate.
                for _ in range(240):
                    directions = [int(p.x < pad.centerx - 12)
                                  for p, pad in zip(self.world.players, self.world.gate.pads)]
                    self.world.update(STEP, directions[0], False, directions[1], False)
                    if self.world.gate.opened:
                        break
                self.assertTrue(self.world.gate.opened)
                for _ in range(120 * 60):
                    for index, p in enumerate(self.world.players):
                        near_gap = any(a * 32 - 75 < p.x < b * 32 for a, b in self.world.level.spec.gaps)
                        if (p.grounded and near_gap) or (not p.grounded and p.jumps == 1 and p.vy > -70):
                            self.world.jump(index)
                    self.world.update(STEP, 1, True, 1, True)
                    if self.world.phase != "playing":
                        break
                self.assertEqual(self.world.phase, "clear")
                self.assertGreaterEqual(self.world.lives, 3)
                self.assertNotIn("hurt", self.world.events)
                self.assertEqual(self.world.finished, [True, True])


class CoopStorageTests(unittest.TestCase):
    def test_two_player_round_trip_and_continued_simulation(self):
        world = World(2)
        world.add_coin(0)
        world.add_coin(1)
        world.checkpoints[1] = True
        world.players[1].shield = 8
        world.jump(1)
        for _ in range(30):
            world.update(STEP, -1, False, 1, True)
        with tempfile.TemporaryDirectory() as temp:
            store = SaveStore(Path(temp) / "save.json")
            store.save(world)
            loaded = store.load()
        self.assertEqual(world.snapshot(), loaded.snapshot())
        for _ in range(30):
            world.update(STEP, 1, True, -1, False)
            loaded.update(STEP, 1, True, -1, False)
        self.assertEqual(world.snapshot(), loaded.snapshot())

    def test_waiting_at_finish_save_restores_exactly(self):
        world = World(2)
        world.players[0].x = float(world.level.goal)
        world.update(STEP)
        loaded = restore(world.snapshot())
        self.assertEqual(world.snapshot(), loaded.snapshot())
        loaded.players[1].x = float(loaded.level.goal)
        loaded.update(STEP)
        self.assertEqual(loaded.phase, "clear")

    def test_version_one_single_player_save_migrates(self):
        for clear in (False, True):
            with self.subTest(clear=clear):
                world = World()
                world.add_coin()
                if clear:
                    world.player.x = float(world.level.goal)
                    world.update(STEP)
                old = world.snapshot()
                old["version"] = 1
                old["player"] = old.pop("players")[0]
                old["checkpoint"] = old.pop("checkpoints")[0]
                for key in ("player_count", "player_coins", "finished", "gate", "downed", "rescue_progress"):
                    old.pop(key)
                loaded = restore(old)
                expected = world.snapshot()
                if clear:
                    expected["gate"] = {"opened": True, "remaining": 8.0}
                self.assertEqual(loaded.snapshot(), expected)

    def test_invalid_coop_fields_are_rejected(self):
        changes = (("player_count", True), ("player_count", 3), ("players", []),
                   ("player_coins", [0]), ("player_coins", [1, 0]),
                   ("player_coins", [False, 0]), ("checkpoints", [False]),
                   ("finished", [True, False]), ("finished", [False, 1]),
                   ("finished", [True, True]))
        for key, value in changes:
            with self.subTest(key=key, value=value):
                data = World(2).snapshot()
                data[key] = value
                with self.assertRaises(SaveError):
                    restore(data)


class CoopAppTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.app = GameApp(Path(self.temp.name) / "save.json")
        self.addCleanup(pygame.quit)
        self.app.action("start_coop")

    def test_keyboard_groups_do_not_interfere(self):
        keys = defaultdict(bool, {pygame.K_a: True, pygame.K_RIGHT: True, pygame.K_RSHIFT: True})
        self.assertEqual(self.app.controls(keys), (-1, False, 1, True))
        self.app.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_UP))
        self.assertEqual(self.app.world.players[0].jump_buffer, 0)
        self.assertGreater(self.app.world.players[1].jump_buffer, 0)
        self.app.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_w))
        self.assertGreater(self.app.world.players[0].jump_buffer, 0)
        self.app.tick(.1, *self.app.controls(keys))
        self.assertLess(self.app.world.players[0].x, 80)
        self.assertGreater(self.app.world.players[1].x, 120)

    def test_split_cameras_follow_each_player_and_all_modes_render(self):
        self.app.world.players[1].x = 2000
        with patch.object(self.app.views[0], "scene", wraps=self.app.views[0].scene) as first, \
                patch.object(self.app.views[1], "scene", wraps=self.app.views[1].scene) as second:
            self.app.draw()
            self.assertEqual(first.call_args.args[1], 0)
            self.assertGreater(second.call_args.args[1], 1500)
            self.assertEqual(second.call_args.kwargs["focus"], 1)
        path = Path(self.temp.name) / "coop.png"
        self.assertTrue(self.app.screenshot(path))
        self.assertEqual(pygame.image.load(path).get_size(), (WIDTH, 640))
        for mode in ("paused", "help", "menu"):
            self.app.mode = mode
            self.app.draw()
        self.app.mode = "playing"
        for phase in ("clear", "game_over", "victory"):
            self.app.world.phase = phase
            self.app.draw()

    def test_save_load_restores_mode_and_both_players_paused(self):
        self.app.tick(.1, -1, False, 1, True)
        saved = self.app.world.snapshot()
        self.app.action("save")
        self.app.action("start")
        self.assertEqual(self.app.world.player_count, 1)
        self.app.action("load")
        self.assertEqual(self.app.mode, "paused")
        self.assertEqual(self.app.world.snapshot(), saved)
        self.app.tick(.1, 1, True, 1, True)
        self.assertEqual(self.app.world.snapshot(), saved)

    def test_restart_preserves_coop_and_solo_is_still_available(self):
        self.app.world.phase = "game_over"
        self.app.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
        self.assertEqual(self.app.world.player_count, 2)
        self.app.action("start")
        self.assertEqual(self.app.world.player_count, 1)
        keys = defaultdict(bool, {pygame.K_RIGHT: True})
        self.assertEqual(self.app.controls(keys), (1, False, 0, False))
