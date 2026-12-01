"""Window, fixed-step loop, keyboard/mouse controls and user feedback."""

from datetime import datetime
from pathlib import Path

import pygame

from .art import Painter
from .audio import Audio
from .config import HEIGHT, SAVE_PATH, SHOT_DIR, STEP, WIDTH
from .storage import SaveError, SaveStore
from .world import World


class GameApp:
    def __init__(self, save_path=SAVE_PATH):
        pygame.mixer.pre_init(22050, -16, 1, 512)
        pygame.init()
        self.screen = pygame.display.set_mode((WIDTH, HEIGHT))
        pygame.display.set_caption("超级玛丽 · 像素冒险 | Python Course Project")
        self.painter = Painter(self.screen)
        pygame.display.set_icon(self.painter.hero)
        self.audio = Audio()
        self.clock = pygame.time.Clock()
        self.world = World()
        self.store = SaveStore(save_path)
        self.mode = "menu"
        self.help_return = "menu"
        self.running = True
        self.message = ""
        self.message_until = 0
        self.pending_shot = None
        self.accumulator = 0.0

    def notify(self, message):
        self.message = message
        self.message_until = pygame.time.get_ticks() + 3200

    def action(self, action):
        if action == "start":
            self.world = World()
            self.mode = "playing"
            self.notify("出发！空格二段跳，F5 随时保存进度")
        elif action == "resume":
            self.mode = "playing"
        elif action == "menu":
            self.mode = "menu"
        elif action == "help":
            self.help_return = self.mode
            self.mode = "help"
        elif action == "back":
            self.mode = self.help_return
        elif action == "advance":
            self.world.advance()
        elif action == "quit":
            self.running = False
        elif action == "save":
            if self.mode in ("menu", "help") or self.world.phase not in ("playing", "clear"):
                self.notify("请在冒险中或通关后保存进度")
                return
            try:
                self.store.save(self.world)
                self.notify("已保存当前进度 · F9 可读取")
            except SaveError as exc:
                self.notify(str(exc))
        elif action == "load":
            try:
                restored = self.store.load()
            except SaveError as exc:
                self.notify(str(exc))
                return
            self.world = restored
            self.mode = "paused" if restored.phase == "playing" else "playing"
            self.notify("存档已恢复 · 按 P 继续" if self.mode == "paused" else "已恢复通关进度")
        self.accumulator = 0.0

    def handle(self, event):
        if event.type == pygame.QUIT:
            self.running = False
        elif event.type == pygame.WINDOWFOCUSLOST:
            if self.mode == "playing" and self.world.phase == "playing":
                self.action("pause")
                self.mode = "paused"
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for box, action in self.painter.buttons:
                if box.collidepoint(event.pos):
                    self.action(action)
                    break
        elif event.type == pygame.KEYDOWN:
            key = event.key
            if key == pygame.K_F5:
                self.action("save")
            elif key == pygame.K_F9:
                self.action("load")
            elif key == pygame.K_F12:
                self.pending_shot = SHOT_DIR / f"mario-{datetime.now():%Y%m%d-%H%M%S-%f}.png"
            elif key == pygame.K_m:
                self.audio.muted = not self.audio.muted
                self.notify("音效已关闭" if self.audio.muted else "音效已开启")
            elif key in (pygame.K_p, pygame.K_ESCAPE):
                if self.mode == "help":
                    self.action("back")
                elif self.mode == "paused":
                    self.action("resume")
                elif self.mode == "playing" and self.world.phase == "playing":
                    self.mode = "paused"
                    self.accumulator = 0.0
            elif key == pygame.K_RETURN:
                if self.mode == "help":
                    self.action("back")
                elif self.mode == "menu" or (self.mode == "playing" and self.world.phase in ("victory", "game_over")):
                    self.action("start")
                elif self.mode == "paused":
                    self.action("resume")
                elif self.world.phase == "clear":
                    self.action("advance")
            elif key in (pygame.K_SPACE, pygame.K_w, pygame.K_UP):
                if self.mode == "playing" and self.world.phase == "playing":
                    if self.world.player.jumps < 2:
                        self.audio.play("jump")
                    self.world.jump()

    def tick(self, dt, direction=0, running=False):
        if self.mode != "playing" or self.world.phase != "playing":
            self.accumulator = 0.0
            return
        self.accumulator += min(dt, .1)
        while self.accumulator >= STEP:
            self.world.update(STEP, direction, running)
            self.accumulator -= STEP
        for name in self.world.events:
            self.audio.play(name)
            if name == "checkpoint":
                self.notify("检查点已激活 · 失误后从这里重新出发")
            elif name == "shield":
                self.notify("护盾生效 12 秒 · 触碰敌人可消灭它")
            elif name == "life":
                self.notify("收集 30 枚金币 · 额外生命 +1")
        self.world.events.clear()

    def draw(self):
        self.painter.buttons = []
        t = pygame.time.get_ticks() / 1000
        if self.mode == "menu" or (self.mode == "help" and self.help_return == "menu"):
            # Use a separate scene so returning to the title never changes a run.
            preview = World()
            preview.player.y = -200
            self.painter.menu(preview, t, self.audio.muted)
        else:
            camera = max(0, min(self.world.level.width - WIDTH, self.world.player.x - WIDTH * .36))
            self.painter.scene(self.world, camera, t)
            self.painter.hud(self.world, self.audio.muted)
        if self.mode in ("paused", "help") or (self.mode == "playing" and self.world.phase != "playing"):
            self.painter.buttons = []
            self.painter.modal(self.mode, self.world)
        if self.message and pygame.time.get_ticks() < self.message_until:
            self.painter.toast(self.message)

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

    def run(self, frame_limit=0, screenshot=None):
        frames = 0
        try:
            while self.running and (not frame_limit or frames < frame_limit):
                dt = self.clock.tick(60) / 1000
                for event in pygame.event.get():
                    self.handle(event)
                keys = pygame.key.get_pressed()
                direction = int(keys[pygame.K_RIGHT] or keys[pygame.K_d]) - int(keys[pygame.K_LEFT] or keys[pygame.K_a])
                self.tick(dt, direction, keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT])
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
