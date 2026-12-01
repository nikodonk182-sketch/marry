"""Gate cooperation, rescue state transitions, persistence and input checks."""

import copy
import os
import tempfile
import unittest
from collections import defaultdict
from pathlib import Path

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

import pygame

from mario.app import GameApp
from mario.config import DOWNED_SECONDS, GROUND, RESCUE_SECONDS, STEP
from mario.storage import SaveError, SaveStore, restore
from mario.world import World


def on_pad(world, index, pad_index=None):
    pad = world.gate.pads[index if pad_index is None else pad_index]
    player = world.players[index]
    player.x, player.y = float(pad.centerx - 12), GROUND - 32.0
    player.vx = player.vy = 0.0
    player.grounded = True


def quiet_world(count=2):
    world = World(count)
    for enemy in world.enemies:
        enemy.alive = False
    return world


class GateTests(unittest.TestCase):
    def test_requires_simultaneous_correct_color_plates(self):
        world = quiet_world()
        on_pad(world, 0)
        world.update(STEP)
        self.assertFalse(world.gate.opened)
        on_pad(world, 1, 0)
        world.update(STEP)
        self.assertFalse(world.gate.opened)  # Both stand on gold.
        on_pad(world, 0, 1)
        on_pad(world, 1, 0)
        world.update(STEP)
        self.assertFalse(world.gate.opened)  # Swapped colors.
        on_pad(world, 0)
        on_pad(world, 1)
        world.update(STEP)
        self.assertTrue(world.gate.opened)
        for p in world.players:
            p.x = 0
        for _ in range(1200):
            world.update(STEP)
        self.assertTrue(world.gate.opened)  # Latched until next level.

    def test_airborne_and_downed_players_do_not_press_plates(self):
        world = quiet_world()
        on_pad(world, 0)
        on_pad(world, 1)
        world.players[1].y -= 20
        world.players[1].grounded = False
        world.update(STEP)
        self.assertFalse(world.gate.opened)
        on_pad(world, 1)
        world.knock_down(1)
        world.update(STEP)
        self.assertFalse(world.gate.opened)

    def test_closed_gate_blocks_both_and_open_gate_allows_passage(self):
        world = quiet_world()
        for p in world.players:
            p.x = float(world.gate.barrier.left - 28)
        for _ in range(60):
            world.update(STEP, 1, True, 1, True)
        self.assertTrue(all(p.rect.right <= world.gate.barrier.left for p in world.players))
        on_pad(world, 0)
        on_pad(world, 1)
        world.update(STEP)
        for p in world.players:
            p.x = float(world.gate.barrier.left - 28)
        for _ in range(40):
            world.update(STEP, 1, True, 1, True)
        self.assertTrue(all(p.x > world.gate.barrier.right for p in world.players))

    def test_solo_gate_expires_and_can_be_retriggered(self):
        world = quiet_world(1)
        on_pad(world, 0)
        world.update(STEP)
        self.assertTrue(world.gate.opened)
        self.assertEqual(world.gate.remaining, 8)
        world.player.x = 0
        for _ in range(961):
            world.update(STEP)
        self.assertFalse(world.gate.opened)
        on_pad(world, 0)
        world.update(STEP)
        self.assertTrue(world.gate.opened)

    def test_solo_door_never_closes_on_a_body(self):
        world = quiet_world(1)
        world.gate.opened, world.gate.remaining = True, STEP
        world.player.x = float(world.gate.barrier.left + 3)
        for _ in range(30):
            world.update(STEP)
        self.assertTrue(world.gate.opened)
        self.assertFalse(any(world.player.rect.colliderect(s) for s in world.collision_solids))
        world.player.x = float(world.gate.barrier.right + 20)
        world.update(STEP)
        self.assertFalse(world.gate.opened)

    def test_new_level_resets_gate(self):
        world = quiet_world()
        on_pad(world, 0)
        on_pad(world, 1)
        world.update(STEP)
        world.enter_level(1)
        self.assertFalse(world.gate.opened)


class RescueTests(unittest.TestCase):
    def setUp(self):
        self.world = quiet_world()
        self.world.players[0].x = 80
        self.world.players[1].x = 115

    def steps(self, count, rescue1=False, rescue2=False):
        for _ in range(count):
            self.world.update(STEP, rescue1=rescue1, rescue2=rescue2)

    def test_enemy_contact_knocks_down_without_immediate_life_loss(self):
        enemy = self.world.enemies[0]
        enemy.alive = True
        self.world.players[0].x = enemy.x
        self.world.update(STEP)
        self.assertEqual(self.world.lives, 3)
        self.assertGreater(self.world.downed[0], 7.9)
        old_x = self.world.players[0].x
        self.world.jump(0)
        for _ in range(10):
            self.world.update(STEP, 1, True)
        self.assertEqual(self.world.players[0].x, old_x)
        self.assertEqual(self.world.players[0].jump_buffer, 0)
        self.assertEqual(self.world.lives, 3)

    def test_both_players_can_rescue_the_other(self):
        for target in (0, 1):
            with self.subTest(target=target):
                self.setUp()
                self.world.knock_down(target)
                self.steps(int(RESCUE_SECONDS / STEP), rescue1=target == 1, rescue2=target == 0)
                self.assertEqual(self.world.downed[target], 0)
                self.assertEqual(self.world.rescue_progress[target], 0)
                self.assertGreater(self.world.players[target].invincible, 1.9)
                self.assertEqual(self.world.lives, 3)

    def test_rescue_requires_holding_the_helpers_key_and_resets_on_release(self):
        self.world.knock_down(1)
        self.steps(60, rescue2=True)  # Downed player's own key cannot help.
        self.assertEqual(self.world.rescue_progress[1], 0)
        self.steps(60, rescue1=True)
        self.assertGreater(self.world.rescue_progress[1], .4)
        self.steps(1)
        self.assertEqual(self.world.rescue_progress[1], 0)
        self.assertGreater(self.world.downed[1], 0)

    def test_far_away_or_blocked_helpers_cannot_rescue(self):
        self.world.knock_down(1)
        self.world.players[0].x = 0
        self.steps(180, rescue1=True)
        self.assertEqual(self.world.rescue_progress[1], 0)
        self.world.players[0].x = 80
        self.world.level.solids.append(pygame.Rect(107, 480, 4, 64))
        self.steps(180, rescue1=True)
        self.assertEqual(self.world.rescue_progress[1], 0)
        self.assertGreater(self.world.downed[1], 0)

    def test_expired_rescue_costs_one_life_and_uses_own_checkpoint(self):
        self.world.checkpoints[1] = True
        self.world.knock_down(1)
        self.steps(int(DOWNED_SECONDS / STEP))
        self.assertEqual(self.world.lives, 2)
        self.assertEqual(self.world.downed[1], 0)
        self.assertEqual(self.world.players[1].x, self.world.level.checkpoint_x)
        self.steps(20)
        self.assertEqual(self.world.lives, 2)

    def test_both_downed_eventually_respawn_or_end_game(self):
        for lives in (1, 3):
            with self.subTest(lives=lives):
                self.setUp()
                self.world.lives = lives
                self.world.knock_down(0)
                self.world.knock_down(1)
                self.steps(int(DOWNED_SECONDS / STEP), rescue1=True, rescue2=True)
                self.assertEqual(self.world.phase, "game_over" if lives == 1 else "playing")
                self.assertEqual(self.world.lives, 0 if lives == 1 else 1)

    def test_falling_and_solo_contact_still_use_direct_respawn(self):
        self.world.players[1].y = 701
        self.world.update(STEP)
        self.assertEqual(self.world.lives, 2)
        self.assertEqual(self.world.downed[1], 0)
        solo = World()
        solo.player.x = solo.enemies[0].x
        solo.update(STEP)
        self.assertEqual(solo.lives, 2)
        self.assertEqual(solo.downed, [0])

    def test_timeout_clears_pending_rescues_with_one_penalty(self):
        self.world.knock_down(1)
        self.steps(20, rescue1=True)
        self.world.remaining = 0
        self.world.update(STEP)
        self.assertEqual(self.world.lives, 2)
        self.assertEqual(self.world.downed, [0, 0])
        self.assertEqual(self.world.rescue_progress, [0, 0])


class MechanicsStorageTests(unittest.TestCase):
    def test_gate_and_rescue_progress_round_trip_and_continue(self):
        world = quiet_world()
        world.gate.opened = True
        world.players[1].x = 115
        world.knock_down(1)
        for _ in range(75):
            world.update(STEP, rescue1=True)
        with tempfile.TemporaryDirectory() as temp:
            store = SaveStore(Path(temp) / "save.json")
            store.save(world)
            loaded = store.load()
        self.assertEqual(world.snapshot(), loaded.snapshot())
        for _ in range(120):
            world.update(STEP, rescue1=True)
            loaded.update(STEP, rescue1=True)
        self.assertEqual(world.snapshot(), loaded.snapshot())
        self.assertEqual(loaded.downed[1], 0)

    def test_solo_timer_round_trip(self):
        world = quiet_world(1)
        on_pad(world, 0)
        world.update(STEP)
        world.player.x = 0
        for _ in range(300):
            world.update(STEP)
        self.assertEqual(restore(world.snapshot()).snapshot(), world.snapshot())

    def test_v2_migration_opens_gate_if_any_player_is_inside_or_beyond(self):
        for x in (80, 580, 1600):
            with self.subTest(x=x):
                world = World(2)
                world.players[0].x = x
                old = world.snapshot()
                old["version"] = 2
                for key in ("downed", "rescue_progress", "gate"):
                    old.pop(key)
                original = copy.deepcopy(old)
                loaded = restore(old)
                self.assertEqual(loaded.gate.opened, x >= 580)
                self.assertEqual(loaded.downed, [0, 0])
                self.assertEqual(original, old)

    def test_invalid_gate_and_rescue_states_are_rejected(self):
        changes = (("downed", [0]), ("downed", [False, 0]), ("downed", [9, 0]),
                   ("rescue_progress", [0, float("nan")]), ("rescue_progress", [0, 1]),
                   ("gate", {}), ("gate", {"opened": 1, "remaining": 0}),
                   ("gate", {"opened": True, "remaining": 1}))
        for key, value in changes:
            with self.subTest(key=key, value=value):
                data = World(2).snapshot()
                data[key] = value
                with self.assertRaises(SaveError):
                    restore(data)
        solo = World().snapshot()
        solo["downed"] = [1]
        with self.assertRaises(SaveError):
            restore(solo)
        solo = World().snapshot()
        solo["gate"] = {"opened": False, "remaining": 1}
        with self.assertRaises(SaveError):
            restore(solo)


class MechanicsAppTests(unittest.TestCase):
    def test_rescue_keys_pause_and_new_states_render(self):
        with tempfile.TemporaryDirectory() as temp:
            app = GameApp(Path(temp) / "save.json")
            try:
                app.action("start_coop")
                app.world = quiet_world()
                app.world.players[1].x = 115
                app.world.knock_down(1)
                keys = defaultdict(bool, {pygame.K_s: True})
                self.assertEqual(app.rescue_controls(keys), (True, False))
                app.tick(.1, *app.controls(keys), *app.rescue_controls(keys))
                self.assertGreater(app.world.rescue_progress[1], 0)
                app.draw()
                snapshot = app.world.snapshot()
                app.mode = "paused"
                app.tick(.1, rescue1=True)
                self.assertEqual(app.world.snapshot(), snapshot)
                app.action("save")
                app.action("load")
                self.assertEqual(app.mode, "paused")
                self.assertEqual(app.world.snapshot(), snapshot)
                app.draw()
                app.action("help")
                app.draw()
                path = Path(temp) / "rescue.png"
                self.assertTrue(app.screenshot(path))
            finally:
                pygame.quit()
