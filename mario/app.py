"""Window, fixed-step loop, keyboard/mouse controls and user feedback."""

from datetime import datetime
from pathlib import Path

import pygame

from .art import Painter
from .audio import Audio
from .config import HEIGHT, SAVE_PATH, SHOT_DIR, STEP, WIDTH
from .effects import ParticleSystem
from .levels import LEVELS
from .profile import ProfileStore
from .storage import MultiSlotStore, SaveError, SaveStore
from .world import World


MODALS = ("help", "levels", "slots", "leaderboard")


class GameApp:
    def __init__(self, save_path=SAVE_PATH):
        pygame.mixer.pre_init(22050, -16, 1, 512)
        pygame.init()
        self.window = pygame.display.set_mode((WIDTH, HEIGHT), pygame.RESIZABLE)
        self.window_size = (WIDTH, HEIGHT)
        self.fullscreen = False
        self.screen = pygame.Surface((WIDTH, HEIGHT))
        pygame.display.set_caption("超级玛丽 · 像素冒险 | Python Course Project")
        self.painter = Painter(self.screen)
        self.views = [Painter(pygame.Surface((WIDTH // 2, HEIGHT))) for _ in range(2)]
        pygame.display.set_icon(self.painter.hero)
        self.audio = Audio()
        self.clock = pygame.time.Clock()
        self.world = World()
        self.store = SaveStore(save_path)
        self.slots = MultiSlotStore(save_path)
        self.active_slot = 1
        self.slot_summaries = None
        self.profile = ProfileStore(Path(save_path).parent / "profile.json")
        self.particles = ParticleSystem()
        self.level_select_players = 2
        self.board_players = 2
        self.mode = "menu"
        self.help_return = "menu"
        self.modal_return = "menu"
        self.recorded_run = False
        self.last_rank = None
        self.processed_clear = None
        self.running = True
        self.message = ""
        self.message_until = 0
        self.pending_shot = None
        self.accumulator = 0.0

    def notify(self, message):
        self.message = message
        self.message_until = pygame.time.get_ticks() + 3200

    def reset_run_feedback(self):
        self.particles.clear()
        self.recorded_run = False
        self.last_rank = None
        self.processed_clear = None

    def start_run(self, count, level=0):
        self.world = World(count)
        if level:
            self.world.enter_level(level)
        self.reset_run_feedback()
        self.mode = "playing"
        message = "双人出发！1P 金币金色，2P 金币蓝色" if count == 2 else "出发！空格二段跳，F5 随时保存进度"
        self.notify(message)

    def check_progress(self):
        level = self.world.level.index
        phase = self.world.phase
        if phase == "clear" and self.processed_clear != level and level + 1 < len(LEVELS):
            if self.profile.unlock_level(level + 1) > level:
                self.processed_clear = level
        elif phase in ("victory", "game_over") and not self.recorded_run:
            self.last_rank = self.profile.record_run(self.world)
            self.recorded_run = True

    def can_save(self):
        origin = self.modal_return if self.mode == "slots" else self.mode
        return origin in ("playing", "paused") and self.world.phase in ("playing", "clear")

    def save_slot(self, slot, quick=False):
        if not self.can_save():
            self.notify("请在冒险中或通关后保存进度")
            return
        self.slots.save(slot, self.world)
        self.slot_summaries = None
        if quick and slot == 1:
            self.notify("已保存当前进度 · F9 可读取")
        else:
            self.notify(f"已保存到槽位 {slot} · F5/F9 默认使用该槽位")

    def load_slot(self, slot):
        restored = self.slots.load(slot)
        self.active_slot = slot
        self.world = restored
        self.reset_run_feedback()
        self.profile.unlock_level(restored.level.index)
        self.mode = "paused" if restored.phase == "playing" else "playing"
        self.notify("存档已恢复 · 按 P 继续" if self.mode == "paused" else "已恢复通关进度")

    def slot_action(self, action):
        command, _, value = action.partition(":")
        slot = int(value) if value else self.active_slot
        try:
            if command == "save_slot":
                self.active_slot = slot
                self.save_slot(slot)
            elif command == "save":
                self.save_slot(slot, quick=True)
            elif command in ("load", "load_slot"):
                self.load_slot(slot)
            elif command == "delete_slot":
                self.slots.delete(slot)
                self.slot_summaries = None
                self.notify(f"已清空槽位 {slot}")
        except SaveError as exc:
            self.notify(str(exc))

    def action(self, action):
        if action in ("start", "start_coop", "restart"):
            count = self.world.player_count if action == "restart" else (2 if action == "start_coop" else 1)
            self.start_run(count)
        elif action == "resume":
            self.mode = "playing"
        elif action in ("pause", "paused"):
            self.mode = "paused"
        elif action == "menu":
            self.mode = "menu"
            self.particles.clear()
        elif action in MODALS and action != self.mode:
            self.modal_return = self.mode
            if action == "help":
                self.help_return = self.mode
            elif action == "slots":
                self.slot_summaries = None
            self.mode = action
        elif action == "back":
            self.mode = self.help_return if self.mode == "help" else self.modal_return
        elif action in ("select_mode:1", "select_mode:2"):
            self.level_select_players = int(action[-1])
        elif action in ("board_mode:1", "board_mode:2"):
            self.board_players = int(action[-1])
        elif action.startswith("start_level:"):
            index = int(action.split(":", 1)[1])
            if self.profile.is_unlocked(index):
                self.start_run(self.level_select_players, index)
                self.notify(f"出发！{self.world.level.spec.name}")
            else:
                self.notify("该关卡尚未解锁 · 请先通关前一关")
        elif action == "advance":
            level = self.world.level.index
            self.check_progress()
            self.world.advance()
            if self.world.level.index != level:
                self.particles.clear()
            self.check_progress()
        elif action == "quit":
            self.running = False
        elif action in ("save", "load") or action.startswith(("save_slot:", "load_slot:", "delete_slot:")):
            self.slot_action(action)
        self.accumulator = 0.0

    def viewport(self):
        win_w, win_h = self.window.get_size()
        scale = min(win_w / WIDTH, win_h / HEIGHT)
        w = max(1, round(WIDTH * scale))
        h = max(1, round(HEIGHT * scale))
        return pygame.Rect((win_w - w) // 2, (win_h - h) // 2, w, h)

    def to_canvas(self, pos):
        rect = self.viewport()
        if not rect.collidepoint(pos):
            return (-1, -1)
        return (round((pos[0] - rect.x) * WIDTH / rect.width),
                round((pos[1] - rect.y) * HEIGHT / rect.height))

    def present(self):
        rect = self.viewport()
        if rect.size == (WIDTH, HEIGHT) and rect.topleft == (0, 0):
            self.window.blit(self.screen, (0, 0))
        else:
            self.window.fill((13, 30, 43))
            scaled = pygame.transform.smoothscale(self.screen, rect.size)
            self.window.blit(scaled, rect.topleft)

    def toggle_fullscreen(self):
        self.fullscreen = not self.fullscreen
        if self.fullscreen:
            self.window = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
        else:
            self.window = pygame.display.set_mode(self.window_size, pygame.RESIZABLE)

    def handle(self, event):
        if event.type == pygame.QUIT:
            self.running = False
        elif event.type == pygame.VIDEORESIZE:
            size = (max(320, event.w), max(200, event.h))
            if not self.fullscreen:
                self.window_size = size
                self.window = pygame.display.set_mode(size, pygame.RESIZABLE)
        elif event.type == pygame.WINDOWFOCUSLOST:
            if self.mode == "playing" and self.world.phase == "playing":
                self.action("pause")
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            pos = self.to_canvas(event.pos)
            for box, action in self.painter.buttons:
                if box.collidepoint(pos):
                    self.action(action)
                    break
        elif event.type == pygame.KEYDOWN:
            key = event.key
            if key == pygame.K_F5:
                self.action("save")
            elif key == pygame.K_F9:
                self.action("load")
            elif key == pygame.K_F11:
                self.toggle_fullscreen()
            elif key == pygame.K_F12:
                self.pending_shot = SHOT_DIR / f"mario-{datetime.now():%Y%m%d-%H%M%S-%f}.png"
            elif key == pygame.K_m:
                self.audio.muted = not self.audio.muted
                self.notify("音效已关闭" if self.audio.muted else "音效已开启")
            elif key in (pygame.K_p, pygame.K_ESCAPE):
                if self.mode in MODALS:
                    self.action("back")
                elif self.mode == "paused":
                    self.action("resume")
                elif self.mode == "playing" and self.world.phase == "playing":
                    self.action("pause")
            elif key == pygame.K_RETURN:
                if self.mode == "help":
                    self.action("back")
                elif self.mode == "menu":
                    self.action("start_coop")
                elif self.mode == "playing" and self.world.phase in ("victory", "game_over"):
                    self.action("restart")
                elif self.mode == "paused":
                    self.action("resume")
                elif self.mode == "playing" and self.world.phase == "clear":
                    self.action("advance")
            elif key in (pygame.K_SPACE, pygame.K_w, pygame.K_UP):
                if self.mode == "playing" and self.world.phase == "playing":
                    index = 1 if self.world.player_count == 2 and key == pygame.K_UP else 0
                    if (self.world.players[index].jumps < 2 and not self.world.finished[index]
                            and not self.world.downed[index]):
                        self.audio.play("jump")
                    self.world.jump(index)

    def tick(self, dt, direction=0, running=False, direction2=0, running2=False,
             rescue1=False, rescue2=False):
        if self.mode != "playing":
            self.accumulator = 0.0
            return
        self.particles.update(dt)
        self.accumulator += min(dt, .1)
        while self.accumulator >= STEP and self.world.phase == "playing":
            self.world.update(STEP, direction, running, direction2, running2, rescue1, rescue2)
            self.accumulator -= STEP
        if self.world.phase != "playing":
            self.accumulator = 0.0
        for kind, x, y, owner in self.world.fx_events:
            self.particles.emit(kind, x, y, owner)
        self.world.fx_events.clear()
        self.check_progress()
        for name in self.world.events:
            self.audio.play(name)
            if name == "checkpoint":
                self.notify("检查点已激活 · 该角色失误后从这里重新出发")
            elif name == "shield":
                self.notify("护盾生效 12 秒 · 触碰敌人可消灭它")
            elif name == "life":
                self.notify("收集 30 枚金币 · 额外生命 +1")
            elif name == "finish" and self.world.phase == "playing":
                self.notify("一位玩家已到终点 · 等待队友到达后通关")
            elif name == "gate":
                self.notify("协作闸门已永久开启！" if self.world.player_count == 2 else "闸门开启 8 秒 · 快速通过！")
            elif name == "downed":
                self.notify("队友倒地！靠近后按住 S（1P）或 ↓（2P）救援")
            elif name == "revive":
                self.notify("救援成功！未扣生命，并获得 2 秒保护")
        self.world.events.clear()

    def draw(self):
        self.painter.buttons = []
        self.painter.mouse_pos = self.to_canvas(pygame.mouse.get_pos())
        t = pygame.time.get_ticks() / 1000
        origin = self.help_return if self.mode == "help" else self.modal_return
        if self.mode == "menu" or (self.mode in MODALS and origin == "menu"):
            # Use a separate scene so returning to the title never changes a run.
            preview = World(2)
            for player in preview.players:
                player.y = -200
            self.painter.menu(preview, t, self.audio.muted)
        elif self.world.player_count == 2:
            for index, painter in enumerate(self.views):
                width = painter.screen.get_width()
                player = self.world.players[index]
                camera = max(0, min(self.world.level.width - width, player.x - width * .45))
                painter.scene(self.world, camera, t, focus=index, particles=self.particles.particles)
                self.screen.blit(painter.screen, (index * width, 0))
            pygame.draw.line(self.screen, (27, 46, 61), (WIDTH // 2, 90), (WIDTH // 2, HEIGHT - 46), 4)
            self.painter.hud(self.world, self.audio.muted)
        else:
            camera = max(0, min(self.world.level.width - WIDTH, self.world.player.x - WIDTH * .36))
            self.painter.scene(self.world, camera, t, particles=self.particles.particles)
            self.painter.hud(self.world, self.audio.muted)
        if self.mode in (*MODALS, "paused") or (self.mode == "playing" and self.world.phase != "playing"):
            self.painter.buttons = []
            if self.mode == "levels":
                self.painter.level_select(self.level_select_players, self.profile.load()["unlocked_level"])
            elif self.mode == "slots":
                if self.slot_summaries is None:
                    self.slot_summaries = self.slots.summaries()
                self.painter.slot_manager(self.slot_summaries, self.active_slot, self.can_save())
            elif self.mode == "leaderboard":
                self.painter.leaderboard(self.board_players, self.profile.get_leaderboard(self.board_players))
            else:
                self.painter.modal(self.mode, self.world, self.last_rank)
        if self.message and pygame.time.get_ticks() < self.message_until:
            self.painter.toast(self.message)
        self.present()

    def screenshot(self, path):
        try:
            path = Path(path)
            path.parent.mkdir(parents=True, exist_ok=True)
            pygame.image.save(self.screen, str(path))
            self.notify(f"截图已保存 · {path.name}")
            return True
        except (OSError, pygame.error) as exc:
            self.notify("截图保存失败，请检查目录权限")
            return False

    def controls(self, keys):
        """Read independent key groups; arrows remain available in solo mode."""
        if self.world.player_count == 2:
            return (int(keys[pygame.K_d]) - int(keys[pygame.K_a]), keys[pygame.K_LSHIFT],
                    int(keys[pygame.K_RIGHT]) - int(keys[pygame.K_LEFT]), keys[pygame.K_RSHIFT])
        return (int(keys[pygame.K_RIGHT] or keys[pygame.K_d]) - int(keys[pygame.K_LEFT] or keys[pygame.K_a]),
                keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT], 0, False)

    def rescue_controls(self, keys):
        return (bool(keys[pygame.K_s]), bool(keys[pygame.K_DOWN]))

    def run(self, frame_limit=0, screenshot=None):
        frames = 0
        try:
            while self.running and (not frame_limit or frames < frame_limit):
                dt = self.clock.tick(60) / 1000
                for event in pygame.event.get():
                    self.handle(event)
                keys = pygame.key.get_pressed()
                self.tick(dt, *self.controls(keys), *self.rescue_controls(keys))
                self.draw()
                if self.pending_shot:
                    self.screenshot(self.pending_shot)
                    self.pending_shot = None
                pygame.display.flip()
                frames += 1
            if screenshot and not self.screenshot(screenshot):
                raise OSError(f"无法保存截图: {screenshot}")
        finally:
            pygame.quit()
