"""Deterministic simulation, persistence and input integration checks."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

import pygame

from mario.app import GameApp
from mario.config import GROUND, STEP
from mario.storage import SaveError, SaveStore, restore
from mario.world import World


class PhysicsTests(unittest.TestCase):
    def setUp(self):
        self.world = World()

    def steps(self, count, direction=0, running=False):
        for _ in range(count):
            self.world.update(STEP, direction, running)

    def test_double_jump_and_landing(self):
        p = self.world.player
        self.world.jump()
        self.steps(25)
        self.assertLess(p.y, GROUND - 80)
        self.world.jump()
        self.steps(1)
        self.assertEqual(p.jumps, 2)
        before = p.vy
        self.world.jump()
        self.steps(1)
        self.assertGreater(p.vy, before)  # A third press cannot restart ascent.
        self.steps(150)
        self.assertTrue(p.grounded)
        self.assertEqual(p.rect.bottom, GROUND)
        self.assertEqual(p.jumps, 0)

    def test_horizontal_wall(self):
        wall = pygame.Rect(150, 400, 32, 144)
        self.world.level.solids.append(wall)
        self.steps(120, 1, True)
        self.assertLessEqual(self.world.player.rect.right, wall.left)

    def test_grounded_state_remains_stable(self):
        for _ in range(240):
            self.world.update(STEP)
            self.assertTrue(self.world.player.grounded)
            self.assertEqual(self.world.player.rect.bottom, GROUND)

    def test_coin_and_block_only_count_once(self):
        x, y = self.world.level.coins[0]
        self.world.player.x, self.world.player.y = x - 12, y - 16
        self.steps(3)
        self.assertEqual(self.world.coins, 1)
        block = self.world.level.blocks[0]
        self.world.player.x = float(block.x + 4)
        self.world.player.y = float(block.bottom + 2)
        self.world.player.vy = -200
        self.steps(6)
        self.assertIn(0, self.world.used_blocks)
        coins = self.world.coins
        self.world.player.y = float(block.bottom + 2)
        self.world.player.vy = -200
        self.steps(6)
        self.assertEqual(self.world.coins, coins)

    def test_stomp_and_shield(self):
        enemy = self.world.enemies[0]
        self.world.player.x = enemy.x
        self.world.player.y = enemy.y - 32
        self.world.player.vy = 180
        self.steps(1)
        self.assertFalse(enemy.alive)
        self.assertLess(self.world.player.vy, 0)
        enemy = self.world.enemies[1]
        self.world.player.x, self.world.player.y = enemy.x, GROUND - 32.0
        self.world.player.vy = 0
        self.world.player.shield = 5
        self.steps(1)
        self.assertFalse(enemy.alive)
        self.assertEqual(self.world.lives, 3)

    def test_enemy_contact_death_and_checkpoint(self):
        self.world.checkpoint = True
        self.world.player.x = self.world.enemies[0].x
        self.steps(1)
        self.assertEqual(self.world.lives, 2)
        self.assertEqual(self.world.player.x, self.world.level.checkpoint_x)
        self.assertGreater(self.world.player.invincible, 0)

    def test_fall_timeout_and_game_over(self):
        self.world.player.y = 701
        self.steps(1)
        self.assertEqual(self.world.lives, 2)
        self.world.remaining = 0
        self.steps(1)
        self.assertEqual(self.world.lives, 1)
        self.world.player.y = 701
        self.steps(1)
        self.assertEqual(self.world.phase, "game_over")

    def test_shield_pickup_and_extra_life(self):
        x, y = self.world.level.shields[0]
        self.world.player.x, self.world.player.y = x - 12, y - 16
        self.steps(1)
        self.assertEqual(self.world.player.shield, 12)
        self.assertEqual(len(self.world.used_shields), 1)
        self.world.coins = 29
        self.world.add_coin()
        self.assertEqual(self.world.lives, 4)

    def test_all_levels_reachable_with_real_jump_controls(self):
        # Ignore enemies here to isolate map geometry and actual movement physics.
        # A runner jumps approaching gaps and repeats the air jump near the apex.
        for level in range(3):
            with self.subTest(level=level):
                world = World()
                world.enter_level(level)
                for e in world.enemies:
                    e.alive = False
                for _ in range(120 * 60):
                    p = world.player
                    gap_ahead = any(a * 32 - 75 < p.x < b * 32 for a, b in world.level.spec.gaps)
                    if p.grounded and gap_ahead:
                        world.jump()
                    elif not p.grounded and p.jumps == 1 and p.vy > -70:
                        world.jump()
                    world.update(STEP, 1, True)
                    if world.phase != "playing":
                        break
                self.assertEqual(world.phase, "clear")
                self.assertEqual(world.lives, 3)
                self.assertTrue(world.checkpoint)

    def test_progression_and_bonus_only_once(self):
        for index in range(3):
            self.assertEqual(self.world.level.index, index)
            self.world.player.x = float(self.world.level.goal)
            self.steps(1)
            score = self.world.score
            self.steps(120)
            self.assertEqual(score, self.world.score)
            self.world.advance()
        self.assertEqual(self.world.phase, "victory")


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = SaveStore(Path(self.temp.name) / "save.json")
        self.world = World()

    def test_complete_round_trip_and_resumed_simulation(self):
        self.world.enter_level(1)
        self.world.checkpoint = True
        self.world.used_blocks.add(0)
        self.world.collected.update((0, 3, 7))
        self.world.used_shields.add(0)
        self.world.enemies[0].alive = False
        self.world.score, self.world.coins, self.world.lives = 950, 3, 2
        self.world.player_coins[0] = 3
        self.world.player.shield = 9.0
        self.world.jump()
        for _ in range(20):
            self.world.update(STEP, 1, True)
        self.store.save(self.world)
        restored = self.store.load()
        self.assertEqual(self.world.snapshot(), restored.snapshot())
        for _ in range(60):
            self.world.update(STEP, 1)
            restored.update(STEP, 1)
        self.assertEqual(self.world.snapshot(), restored.snapshot())

    def test_invalid_saves(self):
        changes = (("version", True), ("version", 99), ("level", -1), ("level", 3),
                   ("score", float("nan")), ("score", True), ("lives", 0),
                   ("remaining", float("inf")), ("checkpoints", [1]),
                   ("phase", "victory"), ("enemies", []), ("collected", [999]),
                   ("collected", [1, 1]), ("players", [{}]))
        for key, value in changes:
            with self.subTest(key=key, value=value):
                data = self.world.snapshot()
                data[key] = value
                with self.assertRaises(SaveError):
                    restore(data)

    def test_missing_truncated_and_oversized_file(self):
        with self.assertRaises(SaveError):
            self.store.load()
        for text in ('{"version":1,', '[]', '{"version":1}', 'x' * (1024 * 1024 + 1)):
            self.store.path.write_text(text, encoding="utf-8")
            with self.assertRaises(SaveError):
                self.store.load()

    def test_failed_atomic_replace_preserves_old_save(self):
        self.store.save(self.world)
        old = self.store.path.read_bytes()
        self.world.score = 1000
        with patch("mario.storage.os.replace", side_effect=OSError("disk error")):
            with self.assertRaises(SaveError):
                self.store.save(self.world)
        self.assertEqual(self.store.path.read_bytes(), old)
        self.assertEqual(len(list(self.store.path.parent.iterdir())), 1)

    def test_clear_state_round_trip(self):
        self.world.player.x = float(self.world.level.goal)
        self.world.update(STEP)
        self.store.save(self.world)
        restored = self.store.load()
        self.assertEqual(restored.phase, "clear")
        restored.advance()
        self.assertEqual(restored.level.index, 1)


class AppTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.app = GameApp(Path(self.temp.name) / "save.json")
        self.addCleanup(pygame.quit)

    def key(self, key):
        self.app.handle(pygame.event.Event(pygame.KEYDOWN, key=key))

    def test_keyboard_save_load_pause_and_failed_load(self):
        self.key(pygame.K_RETURN)
        self.app.tick(.1, 1)
        self.key(pygame.K_F5)
        saved = self.app.world.snapshot()
        self.app.tick(.1, 1)
        self.key(pygame.K_F9)
        self.assertEqual(self.app.mode, "paused")
        self.assertEqual(saved, self.app.world.snapshot())
        self.app.tick(.1, 1)
        self.assertEqual(saved, self.app.world.snapshot())
        self.key(pygame.K_p)
        self.assertEqual(self.app.mode, "playing")
        self.app.store.path.write_text("broken", encoding="utf-8")
        previous = self.app.world
        self.key(pygame.K_F9)
        self.assertIs(self.app.world, previous)

    def test_screenshot_and_all_screens_render(self):
        path = Path(self.temp.name) / "capture.png"
        self.app.draw()
        self.assertTrue(self.app.screenshot(path))
        self.assertEqual(pygame.image.load(path).get_size(), (1024, 640))
        for mode in ("playing", "paused", "help", "menu"):
            self.app.mode = mode
            self.app.draw()
        self.app.mode = "playing"
        for phase in ("clear", "game_over", "victory"):
            self.app.world.phase = phase
            self.app.draw()

    def test_focus_loss_and_mouse_start(self):
        self.app.draw()
        pos = next(box.center for box, act in self.app.painter.buttons if act == "start_coop")
        self.app.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=pos))
        self.assertEqual(self.app.mode, "playing")
        self.app.handle(pygame.event.Event(pygame.WINDOWFOCUSLOST))
        self.assertEqual(self.app.mode, "paused")


if __name__ == "__main__":
    unittest.main()
