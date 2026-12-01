"""Enemy variants, persistent progression, save slots and visual feedback."""

import json
import math
import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

import pygame

from mario.app import GameApp
from mario.config import GROUND, HEIGHT, STEP, WIDTH
from mario.effects import ParticleSystem
from mario.entities import Enemy
from mario.levels import LEVELS
from mario.profile import ProfileStore
from mario.storage import MAX_JSON_BYTES, MultiSlotStore, SaveError, restore
from mario.world import World


class WorldExtensionTests(unittest.TestCase):
    def setUp(self):
        self.floor = pygame.Rect(0, GROUND, 400, 96)

    def test_hopper_patrols_and_reverses_at_wall_and_ledge(self):
        hopper = Enemy(100.0, vx=53.0, kind="hopper")
        hopper.update(STEP, [self.floor])
        self.assertGreater(hopper.x, 100.0)
        self.assertEqual(hopper.rect.bottom, self.floor.top)
        self.assertEqual(hopper.vy, 0.0)

        wall = pygame.Rect(130, GROUND - 50, 32, 50)
        for obstacle, solids, x in (
            ("wall", [self.floor, wall], 100.0),
            ("ledge", [self.floor], 371.0),
        ):
            with self.subTest(obstacle=obstacle):
                hopper = Enemy(x, vx=53.0, kind="hopper")
                hopper.update(STEP, solids)
                self.assertLess(hopper.vx, 0)
                self.assertLess(hopper.x, x)
                self.assertEqual(hopper.rect.bottom, self.floor.top)
                self.assertEqual(hopper.rect.collidelist(solids), -1)

    def test_hopper_jumps_lands_and_jumps_again(self):
        hopper = Enemy(100.0, vx=53.0, kind="hopper", jump_timer=2 * STEP)
        hopper.update(STEP, [self.floor])
        self.assertEqual(hopper.vy, 0.0)
        hopper.update(STEP, [self.floor])
        self.assertLess(hopper.vy, 0)
        self.assertLess(hopper.y, GROUND - 28)

        descended = False
        for _ in range(120):
            hopper.update(STEP, [self.floor])
            descended |= hopper.vy > 0
            if hopper.rect.bottom == GROUND and hopper.vy == 0:
                break
        self.assertTrue(descended)
        self.assertEqual(hopper.y, GROUND - 28)
        self.assertEqual(hopper.vy, 0)
        self.assertFalse(hopper.rect.colliderect(self.floor))

        for _ in range(240):
            hopper.update(STEP, [self.floor])
            if hopper.vy < 0:
                break
        self.assertLess(hopper.vy, 0)

    def test_flyer_oscillates_around_base_and_reverses_at_both_bounds(self):
        flyer = Enemy(100.0, y=160.0, vx=53.0, kind="flyer", base_y=160.0,
                      patrol_min=80.0, patrol_max=120.0)
        turns = []
        heights = []
        for _ in range(300):
            vx = flyer.vx
            flyer.update(STEP, [])
            self.assertGreaterEqual(flyer.x, 80.0)
            self.assertLessEqual(flyer.x, 120.0)
            self.assertAlmostEqual(flyer.y, 160.0 + math.sin(flyer.phase) * 26)
            heights.append(flyer.y)
            if flyer.vx != vx:
                turns.append((flyer.x, flyer.vx))
        self.assertLess(min(heights), 140.0)
        self.assertGreater(max(heights), 180.0)
        self.assertEqual(turns[:2], [(120.0, -53.0), (80.0, 53.0)])

    def test_flyer_reverses_on_a_wall_inside_patrol_bounds(self):
        flyer = Enemy(80.0, y=160.0, vx=53.0, kind="flyer", base_y=160.0,
                      patrol_min=40.0, patrol_max=180.0)
        wall = pygame.Rect(109, 140, 32, 100)
        flyer.update(6 * STEP, [wall])
        self.assertEqual(flyer.rect.right, wall.left)
        self.assertLess(flyer.vx, 0)
        x = flyer.x
        flyer.update(STEP, [wall])
        self.assertLess(flyer.x, x)

    def test_special_enemy_defeats_award_points_and_credit_once(self):
        for kind, score in (("hopper", 250), ("flyer", 300)):
            for method, owner in (("stomp", 0), ("shield", 1)):
                with self.subTest(kind=kind, method=method):
                    world = World(2)
                    world.level.coins = []  # Measure only the enemy reward.
                    enemy = next(e for e in world.enemies if e.kind == kind)
                    player = world.players[owner]
                    player.x = enemy.x
                    if method == "stomp":
                        player.y = enemy.y - player.rect.height
                        player.vy = 300.0
                        player.grounded = False
                    else:
                        player.y = enemy.y - 4
                        player.shield = 4.0
                    world.update(STEP)
                    self.assertFalse(enemy.alive)
                    self.assertEqual(world.score, score)
                    expected = [0, 0]
                    expected[owner] = 1
                    self.assertEqual(world.player_kills, expected)
                    self.assertIn(("stomp", *enemy.rect.center, owner), world.fx_events)
                    if method == "stomp":
                        self.assertLess(player.vy, 0)
                    world.update(STEP)
                    self.assertEqual(world.score, score)
                    self.assertEqual(world.player_kills, expected)

    def test_each_level_spawns_walkers_hoppers_and_flyers(self):
        world = World()
        for index, counts in enumerate(((6, 1, 1), (8, 2, 1), (9, 2, 2))):
            with self.subTest(level=index):
                world.enter_level(index)
                for kind, count in zip(("walker", "hopper", "flyer"), counts):
                    self.assertEqual(sum(e.kind == kind for e in world.enemies), count)
                for enemy in world.enemies:
                    self.assertGreaterEqual(enemy.rect.left, 0)
                    self.assertLessEqual(enemy.rect.right, world.level.width)
                    self.assertEqual(enemy.rect.collidelist(world.collision_solids), -1)
                world.update(STEP)
                self.assertTrue(all(enemy.alive for enemy in world.enemies))

    def test_rescue_and_death_credit_survives_level_change(self):
        world = World(2)
        world.knock_down(1)
        for _ in range(180):
            world.update(STEP, rescue1=True)
        self.assertEqual(world.player_rescues, [1, 0])
        self.assertEqual(world.player_deaths, [0, 0])
        self.assertEqual(world.lives, 3)

        world.players[1].y = 701.0
        world.update(STEP)
        self.assertEqual(world.player_deaths, [0, 1])
        elapsed = world.total_elapsed
        world.enter_level(1)
        self.assertEqual(world.player_rescues, [1, 0])
        self.assertEqual(world.player_deaths, [0, 1])
        self.assertEqual(world.total_elapsed, elapsed)
        self.assertEqual(world.elapsed, 0.0)


class TemporaryDirectoryTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)


class ExtensionStorageTests(TemporaryDirectoryTest):
    def setUp(self):
        super().setUp()
        self.store = MultiSlotStore(self.directory / "slot1.json")

    def test_save_load_and_delete_three_independent_slots(self):
        snapshots = {}
        for slot, count in ((1, 1), (2, 2), (3, 1)):
            world = World(count)
            world.enter_level(slot - 1)
            world.score = slot * 100
            snapshots[slot] = world.snapshot()
            self.store.save(slot, world)

        for slot in (2, 1, 3):
            with self.subTest(slot=slot):
                for occupied, snapshot in snapshots.items():
                    self.assertEqual(self.store.load(occupied).snapshot(), snapshot)
                self.store.delete(slot)
                del snapshots[slot]
                with self.assertRaises(SaveError):
                    self.store.load(slot)

    def test_summaries_include_empty_valid_and_corrupt_slots(self):
        world = World(2)
        world.enter_level(1)
        world.add_coin(1)
        self.store.save(2, world)
        self.store.slot_path(3).write_text("{", encoding="utf-8")
        empty, valid, corrupt = self.store.summaries()
        self.assertEqual([s["slot"] for s in (empty, valid, corrupt)], [1, 2, 3])
        self.assertFalse(empty["exists"])
        self.assertFalse(empty["corrupt"])
        self.assertTrue(valid["exists"])
        self.assertFalse(valid["corrupt"])
        self.assertEqual(valid["level_name"], LEVELS[1].name)
        self.assertEqual(valid["player_count"], 2)
        self.assertEqual(valid["score"], 100)
        datetime.fromisoformat(valid["saved_at"])
        self.assertTrue(corrupt["exists"])
        self.assertTrue(corrupt["corrupt"])
        self.assertIsNone(corrupt["level_name"])
        with self.assertRaises(SaveError):
            self.store.load(3)

    def test_v4_round_trip_preserves_extensions_and_continues_simulation(self):
        world = World(2)
        world.total_elapsed = 36.5
        world.enter_level(1)
        world.player_kills = [2, 1]
        world.player_rescues = [0, 3]
        world.player_deaths = [1, 0]
        hopper = next(e for e in world.enemies if e.kind == "hopper")
        flyer = next(e for e in world.enemies if e.kind == "flyer")
        hopper.jump_timer = STEP
        world.update(STEP, 1, True, -1)
        self.assertLess(hopper.vy, 0)
        self.assertGreater(flyer.phase, 0)
        self.assertLess(flyer.patrol_min, flyer.patrol_max)

        self.store.save(2, world)
        loaded = self.store.load(2)
        expected = world.snapshot()
        self.assertEqual(expected["version"], 4)
        self.assertEqual(loaded.snapshot(), expected)
        for step in range(240):
            direction = 1 if step < 120 else -1
            world.update(STEP, direction, True, -direction)
            loaded.update(STEP, direction, True, -direction)
            self.assertEqual(loaded.snapshot(), world.snapshot(), f"frame {step}")

    def test_walker_only_v1_v2_v3_files_migrate_without_rewriting(self):
        for version, count in ((1, 1), (2, 2), (3, 2)):
            with self.subTest(version=version):
                world = World(count)
                world.enter_level(1)
                world.update(STEP)
                world.add_coin(count - 1)
                world.enemies[0].alive = False
                legacy = world.snapshot()
                legacy["version"] = version
                for key in ("player_kills", "player_rescues", "player_deaths", "total_elapsed"):
                    del legacy[key]
                if version <= 2:
                    for key in ("downed", "rescue_progress", "gate"):
                        del legacy[key]
                if version == 1:
                    legacy["player"] = legacy.pop("players")[0]
                    legacy["checkpoint"] = legacy.pop("checkpoints")[0]
                    for key in ("player_count", "player_coins", "finished"):
                        del legacy[key]
                walker_count = len(world.level.spec.enemies)
                legacy["enemies"] = [
                    {field: enemy[field] for field in ("x", "y", "vx", "alive")}
                    for enemy in legacy["enemies"][:walker_count]
                ]

                path = self.store.slot_path(1)
                original = json.dumps(legacy).encode("utf-8")
                path.write_bytes(original)
                migrated = self.store.load(1)
                expected = world.snapshot()
                fresh_level = World(count)
                fresh_level.enter_level(1)
                expected["enemies"][walker_count:] = fresh_level.snapshot()["enemies"][walker_count:]
                self.assertEqual(migrated.snapshot(), expected)
                self.assertEqual(path.read_bytes(), original)
                migrated.update(STEP)
                self.assertEqual(migrated.phase, "playing")
                self.assertFalse(migrated.enemies[0].alive)

    def test_invalid_v4_stats_and_elapsed_are_rejected(self):
        for field in ("player_kills", "player_rescues", "player_deaths"):
            for value in ([-1, 0], [0], [0, float("nan")]):
                with self.subTest(field=field, value=value):
                    data = World(2).snapshot()
                    data[field] = value
                    with self.assertRaises(SaveError):
                        restore(data)
        data = World(2).snapshot()
        data["total_elapsed"] = float("nan")
        with self.assertRaises(SaveError):
            restore(data)

    def test_invalid_v4_enemy_fields_and_count_are_rejected(self):
        world = World()
        for field, value in (
            ("kind", "ghost"), ("phase", float("nan")), ("vy", float("nan")),
            ("base_y", float("nan")), ("jump_timer", -1),
            ("patrol_min", -1), ("patrol_max", world.level.width + 1), ("patrol_max", 0),
        ):
            with self.subTest(field=field, value=value):
                data = world.snapshot()
                flyer = next(e for e in data["enemies"] if e["kind"] == "flyer")
                flyer[field] = value
                with self.assertRaises(SaveError):
                    restore(data)
        data = world.snapshot()
        data["enemies"].pop()
        with self.assertRaises(SaveError):
            restore(data)


class ProfileTests(TemporaryDirectoryTest):
    def setUp(self):
        super().setUp()
        self.path = self.directory / "profile.json"
        self.profile = ProfileStore(self.path)

    def test_level_unlock_persists_without_relocking_progress(self):
        self.assertTrue(self.profile.is_unlocked(0))
        self.assertFalse(self.profile.is_unlocked(1))
        self.assertEqual(self.profile.unlock_level(1), 1)
        reloaded = ProfileStore(self.path)
        self.assertTrue(reloaded.is_unlocked(1))
        self.assertFalse(reloaded.is_unlocked(2))
        self.assertEqual(reloaded.unlock_level(0), 1)

    def test_ranked_top_five_are_separate_for_solo_and_coop(self):
        world = World()
        world.phase = "victory"
        runs = ((100, 40, 1), (300, 20, 1), (300, 10, 1), (200, 25, 3),
                (150, 22, 4), (250, 90, 3))
        for score, elapsed, rank in runs:
            with self.subTest(score=score, elapsed=elapsed):
                world.score, world.total_elapsed = score, elapsed
                self.assertEqual(self.profile.record_run(world), (True, rank))
        world.score = 100
        self.assertEqual(self.profile.record_run(world), (False, None))

        coop = World(2)
        coop.enter_level(1)
        coop.phase, coop.score, coop.total_elapsed = "game_over", 999, 8.0
        coop.player_kills, coop.player_rescues = [2, 3], [1, 0]
        self.assertEqual(self.profile.record_run(coop), (True, 1))

        reloaded = ProfileStore(self.path)
        solo = reloaded.get_leaderboard(1)
        self.assertEqual([(entry["score"], entry["elapsed"]) for entry in solo],
                         [(300, 10), (300, 20), (250, 90), (200, 25), (150, 22)])
        self.assertTrue(all(entry["won"] for entry in solo))
        coop_entries = reloaded.get_leaderboard(2)
        self.assertEqual(len(coop_entries), 1)
        entry = coop_entries[0]
        self.assertEqual((entry["score"], entry["level_name"], entry["kills"], entry["rescues"]),
                         (999, LEVELS[1].name, 5, 1))
        self.assertFalse(entry["won"])

    def test_nonpositive_and_nonterminal_runs_are_ignored(self):
        world = World()
        for phase, score in (("playing", 100), ("clear", 100), ("victory", 0), ("game_over", -1)):
            with self.subTest(phase=phase, score=score):
                world.phase, world.score = phase, score
                self.assertEqual(self.profile.record_run(world), (False, None))
        self.assertEqual(self.profile.get_leaderboard(1), [])
        self.assertFalse(self.path.exists())

    def test_missing_corrupt_and_oversized_profiles_use_defaults(self):
        default = {"version": 1, "unlocked_level": 0, "leaderboard": {"1": [], "2": []}}
        for content in (None, b"{", b'{"version": 1}', b" " * (MAX_JSON_BYTES + 1)):
            with self.subTest(size=None if content is None else len(content)):
                if content is not None:
                    self.path.write_bytes(content)
                self.assertEqual(self.profile.load(), default)


class ParticleTests(unittest.TestCase):
    def test_supported_events_produce_particles_and_unknown_events_do_not(self):
        particles = ParticleSystem()
        for kind in ("coin", "shield", "stomp", "gate", "checkpoint", "downed", "revive", "clear"):
            with self.subTest(kind=kind):
                particles.clear()
                particles.emit(kind, 20, 30, owner=1)
                self.assertTrue(particles.particles)
                self.assertTrue(all((p.x, p.y) == (20, 30) for p in particles.particles))
        before = particles.particles.copy()
        particles.emit("unknown", 50, 60)
        self.assertEqual(particles.particles, before)

    def test_bursts_cap_particles_at_240(self):
        particles = ParticleSystem()
        self.assertEqual(ParticleSystem.MAX_PARTICLES, 240)
        for x in range(20):
            particles.emit("clear", x, 30)
            self.assertLessEqual(len(particles.particles), 240)
        self.assertEqual(len(particles.particles), 240)
        self.assertGreater(particles.particles[0].x, 0)
        self.assertEqual(particles.particles[-1].x, 19)

    def test_update_integrates_motion_removes_expired_particles_and_clear_empties(self):
        particles = ParticleSystem()
        particles.emit("coin", 20, 30)
        short, long = particles.particles[:2]
        short.lifetime = 0.01
        long.lifetime = 0.5
        vx, vy, gravity = long.vx, long.vy, long.gravity
        dt = 0.05
        particles.update(dt)
        self.assertNotIn(short, particles.particles)
        self.assertIn(long, particles.particles)
        self.assertAlmostEqual(long.x, 20 + vx * dt)
        self.assertAlmostEqual(long.y, 30 + (vy + gravity * dt) * dt)
        self.assertAlmostEqual(long.lifetime, 0.5 - dt)
        particles.clear()
        self.assertEqual(particles.particles, [])


class ExtensionAppTests(TemporaryDirectoryTest):
    def setUp(self):
        super().setUp()
        self.addCleanup(pygame.quit)
        self.app = GameApp(self.directory / "slot1.json")

    def click_at(self, pos):
        self.app.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=pos))

    def click(self, action):
        self.app.draw()
        buttons = {name: box for box, name in self.app.painter.buttons}
        self.assertIn(action, buttons)
        self.click_at(buttons[action].center)

    def finish_level(self):
        for player in self.app.world.players:
            player.x = float(self.app.world.level.goal)
        self.app.tick(STEP)
        self.assertEqual(self.app.world.phase, "clear")

    def test_clicking_locked_level_notifies_and_stays_in_level_select(self):
        self.click("levels")
        self.app.draw()
        self.click_at((512, 423))  # Lock label on the second level card.
        self.assertEqual(self.app.mode, "levels")
        self.assertIn("尚未解锁", self.app.message)
        self.assertEqual(self.app.world.level.index, 0)

    def test_clear_unlocks_level_and_selecting_it_honors_each_player_mode(self):
        self.click("start")
        self.finish_level()
        self.assertTrue(self.app.profile.is_unlocked(1))
        for count in (1, 2):
            with self.subTest(players=count):
                self.app.action("menu")
                self.click("levels")
                self.click(f"select_mode:{count}")
                self.click("start_level:1")
                self.assertEqual(self.app.mode, "playing")
                self.assertEqual(self.app.world.level.index, 1)
                self.assertEqual(self.app.world.player_count, count)

    def test_slot_modal_saves_loads_deletes_and_renders_corrupt_slot(self):
        self.click("start_coop")
        self.app.tick(12 * STEP, -1, False, 1, True)
        snapshot = self.app.world.snapshot()
        self.app.action("pause")
        self.click("slots")
        self.click("save_slot:2")
        self.assertEqual(self.app.active_slot, 2)
        self.assertEqual(self.app.slots.load(2).snapshot(), snapshot)
        self.app.world.score += 100
        self.click("load_slot:2")
        self.assertEqual(self.app.mode, "paused")
        self.assertEqual(self.app.world.snapshot(), snapshot)

        self.app.slots.slot_path(3).write_text("{", encoding="utf-8")
        self.click("slots")
        self.click("delete_slot:2")
        self.app.draw()
        self.assertEqual(self.app.mode, "slots")
        self.assertFalse(self.app.slot_summaries[1]["exists"])
        self.assertTrue(self.app.slot_summaries[2]["corrupt"])
        self.assertNotIn("load_slot:3", [action for _, action in self.app.painter.buttons])

    def test_each_terminal_run_submits_once_and_extension_screens_render_in_both_modes(self):
        for count in (1, 2):
            with self.subTest(players=count):
                self.app.start_run(count, len(LEVELS) - 1)
                self.finish_level()
                self.assertEqual(self.app.profile.get_leaderboard(count), [])
                self.click("advance")
                self.assertEqual(self.app.world.phase, "victory")
                for _ in range(3):
                    self.app.tick(STEP)
                self.assertEqual(self.app.last_rank, (True, 1))
                self.assertEqual(len(self.app.profile.get_leaderboard(count)), 1)
                self.click("restart")

                self.app.world.add_coin(count - 1)
                self.app.world.players[-1].y = 701.0
                self.app.world.lives = 1
                self.app.tick(STEP)
                self.assertEqual(self.app.world.phase, "game_over")
                for _ in range(3):
                    self.app.tick(STEP)
                self.assertEqual(self.app.last_rank, (True, 2))
                self.assertEqual([entry["won"] for entry in self.app.profile.get_leaderboard(count)],
                                 [True, False])
                with patch.object(self.app.painter, "text", wraps=self.app.painter.text) as draw_text:
                    self.app.draw()
                labels = [call.args[0] for call in draw_text.call_args_list]
                self.assertIn(f"{count}P", labels)
                self.assertTrue(any("失误 1" in label for label in labels if isinstance(label, str)))

                for modal in ("leaderboard", "levels", "slots"):
                    self.app.action(modal)
                    if modal == "leaderboard":
                        self.click(f"board_mode:{count}")
                    self.click("back")
                    self.assertEqual(self.app.mode, "playing")
                self.assertEqual(self.app.screen.get_size(), (WIDTH, HEIGHT))

    def collect_ground_coin(self):
        world = self.app.world
        x, y = next(coin for i, coin in enumerate(world.level.coins)
                    if coin[1] == GROUND - 24 and world.level.coin_owner(i, world.player_count) == 0)
        world.player.x, world.player.y = x - 12, GROUND - 32
        self.app.tick(STEP)
        self.assertEqual(world.player_coins[0], 1)
        self.assertEqual(world.fx_events, [])
        self.assertTrue(self.app.particles.particles)
        return self.app.particles.particles[-1]

    def test_world_coin_particles_render_in_solo_and_both_split_views(self):
        for count in (1, 2):
            with self.subTest(players=count):
                self.app.start_run(count)
                particle = self.collect_ground_coin()
                num_particles = len(self.app.particles.particles)
                self.app.tick(STEP)
                self.assertEqual(len(self.app.particles.particles), num_particles)
                self.app.draw()
                for offset in ([0] if count == 1 else [0, WIDTH // 2]):
                    pos = (round(particle.x) + offset, round(particle.y))
                    self.assertEqual(self.app.screen.get_at(pos)[:3], particle.color)

    def test_particles_clear_on_restart_and_return_to_title(self):
        self.click("start_coop")
        self.collect_ground_coin()
        self.app.world.phase = "game_over"
        self.click("restart")
        self.assertEqual(self.app.particles.particles, [])
        self.collect_ground_coin()
        self.app.action("pause")
        self.click("menu")
        self.assertEqual(self.app.mode, "menu")
        self.assertEqual(self.app.particles.particles, [])

    def test_resizable_window_scales_viewport_and_maps_mouse_clicks(self):
        self.app.handle(pygame.event.Event(pygame.VIDEORESIZE, w=1600, h=900))
        self.assertEqual(self.app.window.get_size(), (1600, 900))
        rect = self.app.viewport()
        self.assertEqual(rect.size, (1440, 900))
        self.assertEqual(rect.topleft, (80, 0))
        self.app.draw()
        # Click inside the letterbox margin should not trigger any button.
        self.click_at((10, 10))
        self.assertEqual(self.app.mode, "menu")
        # Map the "start_coop" logical button center into the resized window.
        btn = next(box for box, name in self.app.painter.buttons if name == "start_coop")
        win_pos = (rect.x + round(btn.centerx * rect.width / WIDTH),
                   rect.y + round(btn.centery * rect.height / 640))
        self.click_at(win_pos)
        self.assertEqual(self.app.mode, "playing")


if __name__ == "__main__":
    unittest.main()
