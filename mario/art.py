"""Original pixel sprites and scenery, drawn without external image files."""

import math

import pygame

from .config import CREAM, GOLD, GROUND, HEIGHT, INK, PLAYER_COLORS, RESCUE_SECONDS, TILE, WIDTH
from .levels import LEVELS

MARIO = (
    "....RRRRR...", "...RRRRRRRR.", "...HHHSSK...", "..HSHSSSKSS.",
    "..HSHHSSSKSS", "..HHSSSSKKK.", "....SSSSSS..", "...RRBRR....",
    "..RRRBRBRRR.", ".RRRRBBBBRRR", ".SSRBYYBYBSS", ".SSSBBBBBSSS",
    "...BBBBBBB..", "...BBB.BBB..", "..HHH...HHH.", ".HHHH...HHHH",
)
GOOMBA = (
    "....HHHH....", "..HHHHHHHH..", ".HHHHHHHHHH.", "HHHWHHHHWHHH",
    "HHHWKHHKWHHH", "HHHWKHHKWHHH", "HHHHHHHHHHHH", "..SSSSSSSS..",
    "..SSSSSSSS..", "...SSSSSS...", "..KKK..KKK..", ".KKKK..KKKK.",
)
HOPPER = (
    "...KK...KK....", "..KLLK.KLLK...", "..KLTTKTTLK...", ".KLLTTTTTTTK..",
    "KTWWWTTWWTTK..", "KTKWWTTKWTTK..", "KTKWWTTKWTTK..", ".KTTTTTTTTK...",
    "..KKTTTKKK....", "....KSSK......", "...KSSK.......", "....KSSK......",
    "...KSSK.......", "..KKKKKKK.....",
)
FLYER = (
    (
        "KK..........KK", "KWK........KWK", "KWWK.KKKK.KWWK", ".KWWKVVVVKWWK.",
        ".KLKVRRRRVKLK.", "..KVRWWRWWK...", "...VRKWRKWRK..", "...KRRRRRVK...",
        "....KVVVVK....", ".....K..K.....", "..............", "..............",
        "..............", "..............",
    ),
    (
        "..............", "..............", ".....KKKK.....", "....KVVVVK....",
        "...KVRRRRVK...", ".KKVRWWRWWKK..", "KWWVRKWRKWRLKK", "KWWKRRRRRVKWWK",
        ".KLLKVVVVKWWK.", "..KK.K..K.KK..", "..............", "..............",
        "..............", "..............",
    ),
)
LOCK = (".KKKK.", "KK..KK", "KK..KK", "KKKKKK", "KKGGKK", "KKKGKK", "KKKKKK")
TROPHY = ("GGGGGGGGG", "G.GGGGG.G", ".GGGGGGG.", "...GGG...", "....G....", "...GGG...")
PALETTE = {"R": (222, 68, 61), "H": (100, 58, 44), "S": (255, 198, 140),
           "K": INK, "B": (52, 100, 157), "Y": GOLD, "W": CREAM}
SAND = (245, 233, 199)
MUTED_INK = (105, 89, 71)
RUST = (154, 66, 48)


def sprite(pattern, scale, palette=None):
    palette = PALETTE if palette is None else palette
    image = pygame.Surface((max(map(len, pattern)) * scale, len(pattern) * scale), pygame.SRCALPHA)
    for y, row in enumerate(pattern):
        for x, char in enumerate(row):
            if char in palette:
                pygame.draw.rect(image, palette[char], (x * scale, y * scale, scale, scale))
    return image


def format_elapsed(seconds):
    minutes, seconds = divmod(int(seconds), 60)
    return f"{minutes:02d}:{seconds:02d}"


class Painter:
    def __init__(self, screen):
        self.screen = screen
        self.fonts = {}
        self.font_name = pygame.font.match_font("microsoftyahei,simhei,notosanscjksc,wenquanyizenhei,arial")
        self.hero = sprite(MARIO, 2)
        blue_palette = dict(PALETTE, R=(54, 161, 218), B=(40, 75, 125))
        self.heroes = (self.hero, sprite(MARIO, 2, blue_palette))
        self.enemy = pygame.transform.scale(sprite(GOOMBA, 2), (28, 28))
        hopper_palette = dict(PALETTE, T=(55, 149, 112), L=(158, 214, 132), S=(160, 216, 207))
        flyer_palette = dict(PALETTE, V=(118, 63, 148), R=(202, 68, 112), L=(192, 146, 216))
        self.enemy_sprites = {
            "walker": (self.enemy,),
            "hopper": (sprite(HOPPER, 2, hopper_palette),),
            "flyer": tuple(sprite(frame, 2, flyer_palette) for frame in FLYER),
        }
        self.lock_icon = sprite(LOCK, 2, {"K": MUTED_INK, "G": SAND})
        self.trophy_icon = sprite(TROPHY, 2, {"G": (140, 83, 22)})
        self.large_hero = sprite(MARIO, 5)
        self.large_hero2 = sprite(MARIO, 5, blue_palette)
        self.buttons = []
        self.mouse_pos = None
        self.sky_cache = {}

    def text(self, value, pos, size=20, color=INK, center=False, bold=False):
        key = size, bold
        if key not in self.fonts:
            self.fonts[key] = pygame.font.Font(self.font_name, size)
            self.fonts[key].set_bold(bold)
        image = self.fonts[key].render(str(value), True, color)
        box = image.get_rect(center=pos) if center else image.get_rect(topleft=pos)
        self.screen.blit(image, box)
        return box

    def panel(self, box, color=CREAM, border=INK, radius=14):
        pygame.draw.rect(self.screen, (22, 43, 53), pygame.Rect(box).move(0, 5), border_radius=radius)
        pygame.draw.rect(self.screen, color, box, border_radius=radius)
        if border:
            pygame.draw.rect(self.screen, border, box, width=2, border_radius=radius)

    def button(self, label, box, action, primary=False, enabled=True):
        mouse = pygame.mouse.get_pos() if self.mouse_pos is None else self.mouse_pos
        hover = pygame.Rect(box).collidepoint(mouse)
        color = (221, 74, 59) if primary else SAND
        text_color = CREAM if primary else INK
        if not enabled:
            color = (232, 224, 199)
            text_color = MUTED_INK
        elif hover:
            color = (228, 84, 62) if primary else (255, 247, 221)
        self.panel(box, color, radius=8)
        self.text(label, pygame.Rect(box).center, 21, text_color, center=True, bold=True)
        if enabled:
            self.buttons.append((pygame.Rect(box), action))

    def cloud(self, x, y, scale=1):
        color = (255, 247, 226)
        for dx, dy, w, h in ((0, 16, 92, 24), (18, 0, 32, 38), (45, 8, 32, 30)):
            pygame.draw.rect(self.screen, color, (x + dx * scale, y + dy * scale, w * scale, h * scale))
        pygame.draw.rect(self.screen, (225, 237, 218), (x + 8 * scale, y + 37 * scale, 76 * scale, 5 * scale))

    def background(self, world, camera, t):
        sky = world.level.spec.sky
        width = self.screen.get_width()
        cache_key = sky, width
        if cache_key not in self.sky_cache:
            gradient = pygame.Surface((width, HEIGHT))
            for y in range(HEIGHT):
                ratio = y / HEIGHT
                color = tuple(min(255, int(c + (242 - c) * ratio * .34)) for c in sky)
                pygame.draw.line(gradient, color, (0, y), (width, y))
            self.sky_cache[cache_key] = gradient
        self.screen.blit(self.sky_cache[cache_key], (0, 0))
        if world.level.index == 2:
            for i in range(34):
                x = (i * 89 + 23 - camera * .08) % width
                y = 104 + (i * 47) % 245
                pygame.draw.rect(self.screen, CREAM, (x, y, 3, 3))
        else:
            pygame.draw.circle(self.screen, (255, 228, 159), (int(width * .83), 170), 40)
            pygame.draw.circle(self.screen, (255, 238, 185), (int(width * .83), 170), 28)
        for i in range(5):
            x = (i * 280 + 50 - camera * .17) % 1400 - 180
            self.cloud(x, 115 + (i % 3) * 50, .8 + (i % 2) * .35)
        for layer, (color, speed, base, height) in enumerate((
                ((102, 160, 149), .12, GROUND, 200), ((74, 136, 119), .25, GROUND + 20, 150))):
            for i in range(-1, 7):
                x = i * 280 - (camera * speed) % 280
                points = [(x - 90, base), (x + 30, base - height * .6),
                          (x + 65, base - height), (x + 110, base - height),
                          (x + 160, base - height * .6), (x + 270, base)]
                pygame.draw.polygon(self.screen, color, points)
                pygame.draw.rect(self.screen, (126, 181, 151), (x + 74, base - height + 28, 7, 18))
        for i in range(14):
            x = i * 123 - camera * .5 % 123
            pygame.draw.rect(self.screen, (51, 112, 92), (x, GROUND - 20, 65, 20))
            pygame.draw.rect(self.screen, (51, 112, 92), (x + 15, GROUND - 32, 30, 15))

    def tile(self, box, platform=False):
        pygame.draw.rect(self.screen, (170, 100, 65), box)
        pygame.draw.rect(self.screen, (112, 71, 51), box, width=2)
        pygame.draw.line(self.screen, (214, 142, 87), (box.x + 3, box.y + 5), (box.right - 3, box.y + 5), 2)
        if not platform:
            pygame.draw.rect(self.screen, (65, 140, 86), (box.x, box.y, box.width, 9))
            pygame.draw.line(self.screen, (160, 200, 98), (box.x, box.y + 1), (box.right, box.y + 1), 3)

    def coin(self, x, y, t, owner=0, labeled=False):
        width = 5 + int(abs(math.sin(t * 4)) * 10)
        box = pygame.Rect(x - width // 2, y - 11, width, 22)
        pygame.draw.ellipse(self.screen, (169, 111, 39), box.move(1, 2))
        pygame.draw.ellipse(self.screen, PLAYER_COLORS[owner], box)
        if width > 8:
            if labeled:
                self.text(str(owner + 1), (x, y), 12, INK, center=True, bold=True)
            else:
                pygame.draw.line(self.screen, (255, 242, 164), (x - 2, y - 7), (x - 2, y + 5), 2)

    def flag(self, x, y, active, small=False):
        height = 95 if small else 210
        pygame.draw.rect(self.screen, CREAM, (x, y - height, 5, height))
        pygame.draw.circle(self.screen, GOLD, (int(x + 2), y - height), 6)
        color = (234, 87, 66) if active else (116, 145, 153)
        pygame.draw.polygon(self.screen, color, [(x + 5, y - height + 8),
                            (x + 53, y - height + 8), (x + 42, y - height + 25),
                            (x + 53, y - height + 43), (x + 5, y - height + 43)])

    def scene(self, world, camera, t, focus=0, particles=None, show_mechanism=True):
        self.background(world, camera, t)
        left, right = camera - TILE, camera + self.screen.get_width() + TILE
        for solid in world.level.solids:
            if solid in world.level.blocks or solid.right < left or solid.left > right:
                continue
            for x in range(solid.left, solid.right, TILE):
                for y in range(solid.top, solid.bottom, TILE):
                    box = pygame.Rect(x - camera, y, TILE, TILE)
                    self.tile(box, platform=solid.top != GROUND or y > GROUND)
        if show_mechanism:
            self.mechanism(world, camera)
        for i, block in enumerate(world.level.blocks):
            box = block.move(-camera, 0)
            used = i in world.used_blocks
            owner = world.level.coin_owner(i, world.player_count)
            pygame.draw.rect(self.screen, (142, 111, 82) if used else PLAYER_COLORS[owner], box)
            pygame.draw.rect(self.screen, (121, 78, 47), box, width=3)
            if not used:
                self.text("?", box.center, 25, INK, center=True, bold=True)
                if world.player_count == 2:
                    self.text(f"{owner + 1}P", (box.centerx, box.y - 12), 13, INK, center=True, bold=True)
            else:
                for dx in (6, 25):
                    pygame.draw.circle(self.screen, (97, 78, 65), (box.x + dx, box.y + 6), 2)
        for i, (x, y) in enumerate(world.level.coins):
            if i not in world.collected and left < x < right:
                owner = world.level.coin_owner(i, world.player_count)
                self.coin(x - camera, y + math.sin(t * 3 + i) * 3, t + i,
                          owner, labeled=world.player_count == 2)
        for i, (x, y) in enumerate(world.level.shields):
            if i not in world.used_shields and left < x < right:
                x, y = int(x - camera), int(y + math.sin(t * 3) * 4)
                pygame.draw.circle(self.screen, (171, 236, 225), (x, y), 16, 2)
                pygame.draw.polygon(self.screen, (70, 193, 192),
                                    [(x - 9, y - 9), (x + 9, y - 9), (x + 8, y + 3),
                                     (x, y + 12), (x - 8, y + 3)])
                pygame.draw.line(self.screen, CREAM, (x, y - 5), (x, y + 6), 3)
        self.flag(world.level.checkpoint_x - camera, GROUND, world.checkpoints[focus], small=True)
        self.flag(world.level.goal - camera + 24, GROUND, True)
        castle_x = int(world.level.width - 100 - camera)
        pygame.draw.rect(self.screen, (220, 193, 156), (castle_x, GROUND - 96, 96, 96))
        for i in range(3):
            pygame.draw.rect(self.screen, (220, 193, 156), (castle_x + i * 34, GROUND - 114, 24, 20))
        pygame.draw.rect(self.screen, INK, (castle_x + 36, GROUND - 44, 27, 44))
        for enemy in world.enemies:
            if enemy.alive and left < enemy.x < right:
                frames = self.enemy_sprites[enemy.kind]
                image = frames[int(t * 8 + enemy.phase) % len(frames)]
                if enemy.vx >= 0:
                    image = pygame.transform.flip(image, True, False)
                self.screen.blit(image, (round(enemy.x - camera), round(enemy.y)))
        for index, p in enumerate(world.players):
            if p.shield > 0:
                pygame.draw.circle(self.screen, (148, 248, 225), (int(p.x - camera + 12), int(p.y + 16)), 25, 2)
            if not p.invincible or int(t * 12) % 2 == 0:
                hero = self.heroes[index]
                image = hero if p.facing > 0 else pygame.transform.flip(hero, True, False)
                if world.downed[index]:
                    image = pygame.transform.rotate(image, 90)
                    self.screen.blit(image, (round(p.x - camera - 4), round(p.y + 8)))
                else:
                    self.screen.blit(image, (round(p.x - camera), round(p.y)))
            if world.player_count == 2:
                downed = world.downed[index]
                label_y = p.y - (44 + index * 20 if downed else 23)
                label = pygame.Rect(round(p.x - camera - (43 if downed else 3)), round(label_y),
                                    110 if downed else 30, 18)
                pygame.draw.rect(self.screen, INK, label, border_radius=4)
                text = f"{index + 1}P 倒地 {downed:.1f}s" if downed else f"{index + 1}P"
                self.text(text, label.center, 12, (255, 145, 128) if downed else PLAYER_COLORS[index], center=True, bold=True)
                if downed:
                    bar = pygame.Rect(round(p.x - camera - 14), round(p.y - 2), 52, 5)
                    pygame.draw.rect(self.screen, INK, bar)
                    pygame.draw.rect(self.screen, (115, 232, 173),
                                     (bar.x, bar.y, int(bar.width * world.rescue_progress[index] / RESCUE_SECONDS), bar.height))
        if particles is not None:
            for particle in particles:
                if left <= particle.x <= right:
                    box = pygame.Rect(round(particle.x - camera), round(particle.y),
                                      particle.size, particle.size)
                    pygame.draw.rect(self.screen, particle.color, box)

    def mechanism(self, world, camera):
        gate = world.gate
        pressed = gate.pressed(world.players, world.downed, world.finished)
        for index, active in enumerate(pressed):
            pad = gate.pads[index].move(-camera, 0)
            color = PLAYER_COLORS[index]
            pygame.draw.rect(self.screen, INK, (pad.x - 3, pad.y - 4, pad.width + 6, 10))
            pygame.draw.rect(self.screen, color if active else (97, 122, 128),
                             (pad.x, pad.y - (0 if active else 4), pad.width, 6))
            pygame.draw.rect(self.screen, INK, (pad.centerx - 36, GROUND + 14, 72, 20), border_radius=4)
            self.text(f"{index + 1}P 踏板", (pad.centerx, GROUND + 24), 12, color, center=True)
        door = gate.barrier.move(-camera, 0)
        pygame.draw.rect(self.screen, INK, (door.x - 4, door.y, door.width + 8, door.height), 3)
        if not gate.opened:
            pygame.draw.rect(self.screen, (70, 92, 108), door)
            for y in range(door.top + 8, door.bottom, 28):
                pygame.draw.rect(self.screen, GOLD, (door.x + 3, y, door.width - 6, 7))
            for index, char in enumerate("协作门"):
                self.text(char, (door.centerx, 300 + index * 24), 18, CREAM, center=True, bold=True)
        else:
            pygame.draw.rect(self.screen, (115, 232, 173), (door.x + 4, door.top, door.width - 8, 8))

    def gate_hint(self, world):
        if world.gate.opened:
            return "协作门：已开启" if world.player_count == 2 else f"闸门：{world.gate.remaining:.1f}s"
        pressed = world.gate.pressed(world.players, world.downed, world.finished)
        return f"协作门：{sum(pressed)}/2 踏板" if world.player_count == 2 else "踩金色踏板开门 8 秒"

    def hud(self, world, muted, show_player_hints=True):
        self.panel((24, 18, WIDTH - 48, 72), INK, border=None, radius=12)
        muted_label = "静音" if muted else "音效开"
        stats = (("SCORE / 得分", f"{world.score:06d}", 46, CREAM),
                                       ("COINS / 金币", f"{world.coins:02d}", 222, GOLD),
                                       ("WORLD / 关卡", f"0{world.level.index + 1} / 03", 400, CREAM),
                                       ("TIME / 时间", f"{int(world.remaining):03d}", 585, GOLD),
                                       ("LIVES / 生命", f"× {world.lives}", 770, (255, 160, 128)))
        if world.player_count == 2:
            stats = (("TEAM / 总得分", f"{world.score:06d}", 46, CREAM),
                     ("1P / 金色金币", f"{world.player_coins[0]:02d}", 225, PLAYER_COLORS[0]),
                     ("2P / 蓝色金币", f"{world.player_coins[1]:02d}", 355, PLAYER_COLORS[1]),
                     ("WORLD / 关卡", f"0{world.level.index + 1} / 03", 490, CREAM),
                     ("TIME / 时间", f"{int(world.remaining):03d}", 650, GOLD),
                     ("TEAM / 生命", f"× {world.lives}", 795, (255, 160, 128)))
        for label, value, x, color in stats:
            self.text(label, (x, 27), 12, (163, 191, 195))
            self.text(value, (x, 45), 25, color, bold=True)
        self.text(muted_label, (922, 48), 13, (163, 191, 195))
        if world.player_count == 2 and show_player_hints:
            for index, player in enumerate(world.players):
                x = 24 + index * (WIDTH // 2)
                self.panel((x, 102, 440, 34), INK, border=None, radius=6)
                label = "已到终点 · 等待队友" if world.finished[index] else ("AD / W 空格跳 / S 救援" if index == 0 else "← → / ↑ 跳 / ↓ 救援")
                if world.downed[index]:
                    label = f"倒地 {world.downed[index]:.1f}s · 等待队友救援"
                self.text(f"{index + 1}P  {label}", (x + 12, 108), 15, PLAYER_COLORS[index])
                self.text(self.gate_hint(world), (x + 12, 143), 14, INK, bold=True)
                if player.shield > 0:
                    self.text(f"护盾 {player.shield:.1f}s", (x + 245, 143), 14, INK, bold=True)
        elif world.player.shield > 0:
            self.panel((28, 102, 180, 34), INK, border=None, radius=6)
            self.text(f"护盾  {world.player.shield:04.1f}s", (42, 106), 17, (148, 248, 225))
        if world.player_count == 1 and show_player_hints:
            self.text(self.gate_hint(world), (28, 148), 17, INK, bold=True)
        pygame.draw.rect(self.screen, INK, (0, HEIGHT - 46, WIDTH, 46))
        if world.player_count == 2:
            self.text("1P：AD / W 空格 / 左 Shift / S 救援     2P：← → / ↑ / 右 Shift / ↓ 救援", (26, HEIGHT - 43), 14, CREAM)
            self.text("同色踏板共同开门 · 救援需靠近并按住 1.5 秒    P 暂停   F5 存档   F9 读档   F12 截图   M 音效", (26, HEIGHT - 22), 13, GOLD)
        else:
            self.text("← → / AD 移动    空格 二段跳    Shift 奔跑    P 暂停", (26, HEIGHT - 32), 15, CREAM)
            self.text("F5 存档   F9 读档   F12 截图   M 音效", (650, HEIGHT - 32), 15, GOLD)
        bar_width = (WIDTH - 48) if world.player_count == 1 else WIDTH // 2 - 48
        for index, player in enumerate(world.players):
            x = 24 + index * (WIDTH // 2)
            progress = min(1, max(0, player.x / world.level.goal))
            pygame.draw.rect(self.screen, (48, 77, 83), (x, HEIGHT - 50, bar_width, 3))
            pygame.draw.rect(self.screen, PLAYER_COLORS[index], (x, HEIGHT - 50, int(bar_width * progress), 3))

    def menu(self, world, t, muted):
        self.scene(world, 0, t, show_mechanism=False)
        self.panel((56, 112, 552, 344), CREAM, radius=14)
        self.text("超级玛丽", (92, 144), 76, INK, bold=True)
        self.button("双人合作  →", (92, 250, 232, 54), "start_coop", True)
        self.button("单人冒险", (340, 250, 232, 54), "start")
        self.button("选择关卡", (92, 320, 150, 42), "levels")
        self.button("存档管理", (257, 320, 150, 42), "slots")
        self.button("排行榜", (422, 320, 150, 42), "leaderboard")
        self.button("玩法说明", (92, 378, 232, 42), "help")
        self.button("退出游戏", (340, 378, 232, 42), "quit")
        self.screen.blit(self.large_hero, (736, GROUND - 80))
        self.screen.blit(self.large_hero2, (814, GROUND - 80))
        self.flag(926, GROUND, True)

    def overlay(self, title, subtitle=None, width=600, height=376):
        tint = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        tint.fill((13, 30, 43, 165))
        self.screen.blit(tint, (0, 0))
        box = pygame.Rect(0, 0, width, height)
        box.center = (WIDTH // 2, HEIGHT // 2)
        self.panel(box, CREAM, radius=16)
        self.text(title, (box.centerx, box.y + 50), 42, INK, center=True, bold=True)
        if subtitle:
            self.text(subtitle, (box.centerx, box.y + 95), 18, MUTED_INK, center=True)

    def mode_tabs(self, labels, action, active):
        for count, label, x in zip((2, 1), labels, (328, 520)):
            self.button(label, (x, 174, 176, 40), f"{action}:{count}", primary=count == active)

    def level_select(self, players, unlocked_level):
        self.overlay("选择关卡", width=840, height=460)
        self.mode_tabs(("双人合作", "单人冒险"), "select_mode", players)
        for index, level in enumerate(LEVELS):
            x = 118 + index * 268
            center = x + 126
            unlocked = index <= unlocked_level
            self.panel((x, 240, 252, 215), (255, 249, 226) if unlocked else SAND, radius=10)
            pygame.draw.rect(self.screen, level.sky, (x + 12, 253, 228, 8), border_radius=4)
            self.text(level.name, (center, 294), 24, INK, center=True, bold=True)
            for offset, kind, label, count in (
                (-74, "walker", "巡逻", len(level.enemies)),
                (0, "hopper", "跳跃", sum(e[1] == "hopper" for e in level.special_enemies)),
                (74, "flyer", "飞行", sum(e[1] == "flyer" for e in level.special_enemies)),
            ):
                image = self.enemy_sprites[kind][0]
                self.screen.blit(image, image.get_rect(center=(center + offset, 344)))
                self.text(f"{label} {count}", (center + offset, 376), 15, INK, center=True)
            if unlocked:
                self.button("进入关卡", (x + 24, 406, 204, 35), f"start_level:{index}", True)
            else:
                self.screen.blit(self.lock_icon, (center - 49, 416))
                self.text("未解锁", (center + 8, 423), 19, MUTED_INK, center=True, bold=True)
                self.buttons.append((pygame.Rect(x, 240, 252, 215), f"start_level:{index}"))
        self.button("返回 / Esc", (406, 488, 212, 38), "back")

    def slot_manager(self, summaries, active_slot, can_save):
        self.overlay("存档管理", "F5 / F9 使用当前槽位", width=840, height=460)
        for index, slot in enumerate(summaries):
            number = slot["slot"]
            y = 215 + index * 87
            active = number == active_slot
            self.panel((118, y, 788, 73), (255, 249, 226), GOLD if active else INK, radius=9)
            self.text(f"槽位 {number}", (140, y + 12), 21, INK, bold=True)
            if active:
                pygame.draw.rect(self.screen, GOLD, (137, y + 42, 81, 21), border_radius=4)
                self.text("当前槽位", (177, y + 52), 14, INK, center=True, bold=True)
            if slot["corrupt"]:
                self.text("文件损坏 · 可删除或覆盖", (246, y + 25), 19, RUST, bold=True)
            elif not slot["exists"]:
                self.text("空槽位", (246, y + 25), 19, MUTED_INK)
            else:
                mode = "双人" if slot["player_count"] == 2 else "单人"
                stamp = (slot["saved_at"] or "保存时间未知")[:16]
                self.text(f"{mode} · {slot['level_name']} · {stamp}", (246, y + 13), 17, INK, bold=True)
                stats = f"得分 {slot['score']}   金币 {slot['coins']}   生命 {slot['lives']}"
                self.text(stats, (246, y + 40), 16, MUTED_INK)
            readable = slot["exists"] and not slot["corrupt"]
            self.button("读取", (640, y + 17, 76, 35), f"load_slot:{number}", enabled=readable)
            if can_save:
                self.button("保存", (724, y + 17, 76, 35), f"save_slot:{number}", primary=active)
            if slot["exists"]:
                self.button("清空", (808, y + 17, 76, 35), f"delete_slot:{number}")
        self.button("返回 / Esc", (406, 488, 212, 38), "back")

    def leaderboard(self, players, entries):
        self.overlay("排行榜", width=840, height=460)
        self.mode_tabs(("双人合作榜", "单人冒险榜"), "board_mode", players)
        if entries:
            columns = (151, 238, 385, 515, 623, 743, 847)
            pygame.draw.rect(self.screen, INK, (118, 231, 788, 34), border_radius=6)
            for x, label in zip(columns, ("#", "得分", "进度", "金币", "击败/救援", "用时", "日期")):
                self.text(label, (x, 248), 16, CREAM, center=True, bold=True)
            for rank, entry in enumerate(entries, start=1):
                y = 273 + (rank - 1) * 40
                pygame.draw.rect(self.screen, SAND if rank % 2 else (255, 249, 226),
                                 (118, y, 788, 36), border_radius=5)
                level = LEVELS[entry["level"]].name.split(" / ", 1)[-1]
                progress = f"通关 · {level}" if entry["won"] else level
                stats = (rank, entry["score"], progress, entry["coins"],
                         f"{entry['kills']} / {entry['rescues']}", format_elapsed(entry["elapsed"]), entry["date"][:10])
                for x, value in zip(columns, stats):
                    self.text(value, (x, y + 18), 16, INK, center=True, bold=x == columns[0])
        else:
            self.text("暂无记录，完成一局冒险后自动上榜", (512, 343), 22, MUTED_INK, center=True)
        self.button("返回 / Esc", (406, 488, 212, 38), "back")

    def modal(self, mode, world, last_rank=None):
        if mode == "help":
            self.overlay("冒险指南", height=440)
            for i, line in enumerate(("1P：AD / W 空格 / 左 Shift；2P：← → / ↑ / 右 Shift",
                                       "金色金币归 1P，蓝色金币归 2P；两人都到终点通关",
                                       "各踩同色踏板开闸门；单人踩金色踏板开门 8 秒",
                                       "被怪物击中倒地 8 秒，队友靠近按住 S / ↓ 救援 1.5 秒",
                                       "救援成功不扣命；超时扣命重生；掉坑直接重生",
                                       "P 暂停 · F5 存档 · F9 读档 · F12 截图 · M 音效",
                                       "巡逻怪、跳跃怪、飞行怪 · 标题可选关或管理存档槽")):
                self.text(line, (WIDTH // 2, 214 + i * 35), 17, INK, center=True)
            self.button("知道了 / Esc", (362, 464, 300, 44), "back", True)
        elif mode == "paused":
            self.overlay("已暂停", height=370)
            self.button("继续冒险 / P", (260, 236, 504, 48), "resume", True)
            self.button("快速保存 / F5", (260, 304, 240, 48), "save")
            self.button("快速读档 / F9", (524, 304, 240, 48), "load")
            self.button("存档槽管理", (260, 374, 156, 48), "slots")
            self.button("返回标题", (434, 374, 156, 48), "menu")
            self.button("玩法说明", (608, 374, 156, 48), "help")
        elif world.phase in ("clear", "victory", "game_over"):
            self.match_result(world, last_rank)

    def match_result(self, world, last_rank):
        cleared = world.phase == "clear"
        won = world.phase == "victory"
        title = {"clear": "关卡完成！", "victory": "冒险成功！", "game_over": "再试一次吧"}[world.phase]
        subtitle = world.level.spec.name
        if cleared:
            subtitle += "  ·  已计入时间奖励"
        self.overlay(title, subtitle, width=640, height=440)
        totals = (("总得分", f"{world.score:06d}"), ("总金币", world.coins),
                  ("用时", format_elapsed(world.total_elapsed)))
        for x, (label, value) in zip((336, 512, 688), totals):
            self.text(label, (x, 229), 15, MUTED_INK, center=True)
            self.text(value, (x, 257), 27, RUST, center=True, bold=True)
        for index in range(world.player_count):
            y = 283 + index * 39
            pygame.draw.rect(self.screen, SAND, (246, y, 532, 34), border_radius=7)
            pygame.draw.rect(self.screen, PLAYER_COLORS[index], (259, y + 5, 44, 24), border_radius=4)
            self.text(f"{index + 1}P", (281, y + 17), 16, INK, center=True, bold=True)
            values = f"金币 {world.player_coins[index]}   ·   击败 {world.player_kills[index]}"
            if world.player_count == 2:
                values += f"   ·   救援 {world.player_rescues[index]}"
            self.text(f"{values}   ·   失误 {world.player_deaths[index]}", (321, y + 5), 17)
        if won and world.player_count == 2:
            self.text(self.partner_title(world), (512, 372), 17, RUST, center=True, bold=True)
        if not cleared and last_rank and last_rank[0]:
            pygame.draw.rect(self.screen, GOLD, (376, 389, 272, 31), border_radius=6)
            self.screen.blit(self.trophy_icon, (394, 398))
            self.text(f"登上排行榜第 {last_rank[1]} 名！", (525, 404), 18, INK, center=True, bold=True)
        if cleared:
            label = "查看冒险成果 / Enter" if world.level.index == len(LEVELS) - 1 else "前往下一关 / Enter"
            self.button(label, (290, 436, 444, 42), "advance", True)
            self.button("快速保存 / F5", (290, 487, 214, 35), "save")
            self.button("存档槽管理", (520, 487, 214, 35), "slots")
        else:
            self.button("重新冒险 / Enter", (290, 436, 444, 42), "restart", True)
            self.button("返回标题", (406, 487, 212, 35), "menu")

    def partner_title(self, world):
        for label, values in (("最佳救星", world.player_rescues), ("金币王", world.player_coins),
                              ("踩怪王", world.player_kills)):
            if values[0] != values[1]:
                return f"{1 if values[0] > values[1] else 2}P · {label}"
        return "1P + 2P · 默契搭档"

    def toast(self, message):
        box = (232, 548, 560, 38)
        self.panel(box, INK, border=None, radius=8)
        self.text(message, pygame.Rect(box).center, 17, CREAM, center=True)
