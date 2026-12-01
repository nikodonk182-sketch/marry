"""Level layouts are data; coordinates use a 32-pixel tile grid."""

from dataclasses import dataclass

from .config import GROUND, TILE


@dataclass(frozen=True)
class LevelSpec:
    name: str
    subtitle: str
    width: int
    gaps: tuple
    platforms: tuple
    enemies: tuple
    blocks: tuple
    shields: tuple
    checkpoint: int
    sky: tuple
    special_enemies: tuple = ()


LEVELS = (
    LevelSpec("01 / 青草原野", "从这里开始，向远方出发", 100,
              ((24, 27), (53, 56), (78, 81)),
              ((10, 13, 5), (19, 11, 3), (33, 13, 5), (44, 12, 4),
               (61, 13, 5), (71, 11, 3), (85, 13, 4)),
              (17, 36, 47, 63, 75, 88), (12, 34, 62), (20, 70), 42,
              (119, 200, 231), ((40, "hopper", None, 0), (30, "flyer", 14, 2))),
    LevelSpec("02 / 落日山丘", "跨过断桥，追逐最后一束光", 114,
              ((20, 24), (46, 50), (73, 77), (94, 98)),
              ((9, 13, 4), (18, 12, 2), (29, 13, 5), (39, 11, 4),
               (54, 13, 5), (66, 12, 4), (81, 13, 5), (92, 12, 2),
               (101, 13, 5)),
              (15, 32, 41, 56, 68, 84, 90, 104), (10, 30, 55, 82),
              (37, 86), 59, (238, 171, 135),
              ((27, "hopper", None, 0), (62, "hopper", None, 0), (61, "flyer", 14, 2))),
    LevelSpec("03 / 星光城堡", "最后的冒险，旗帜就在前方", 128,
              ((22, 26), (47, 51), (71, 76), (96, 101)),
              ((10, 13, 5), (20, 11, 2), (31, 13, 4), (41, 11, 4),
               (55, 13, 5), (66, 11, 3), (80, 13, 5), (91, 11, 4),
               (106, 13, 5), (116, 12, 4)),
              (17, 34, 43, 57, 63, 83, 89, 108, 119), (11, 32, 56, 81, 107),
              (38, 86, 112), 61, (87, 111, 160),
              ((29, "hopper", None, 0), (86, "hopper", None, 0),
               (38, "flyer", 14, 2), (113, "flyer", 14, 1))),
)


class Level:
    @staticmethod
    def coin_owner(index, player_count):
        """Stable ownership for both loose coins and question-block rewards."""
        return index % player_count

    def __init__(self, index):
        import pygame

        self.index = index
        self.spec = LEVELS[index]
        self.width = self.spec.width * TILE
        self.goal = self.width - 160
        self.checkpoint_x = self.spec.checkpoint * TILE
        self.solids = []
        for x in range(self.spec.width):
            if not any(a <= x < b for a, b in self.spec.gaps):
                self.solids.append(pygame.Rect(x * TILE, GROUND, TILE, 96))
        for x, y, count in self.spec.platforms:
            self.solids.append(pygame.Rect(x * TILE, y * TILE, count * TILE, TILE))
        self.blocks = [pygame.Rect(x * TILE, 10 * TILE, TILE, TILE)
                       for x in self.spec.blocks]
        self.solids.extend(self.blocks)
        self.coins = []
        for x, y, count in self.spec.platforms:
            self.coins.extend((float((x + i) * TILE + 16), float(y * TILE - 24))
                              for i in range(count))
        for start, end in ((4, 8), (28, 31), (57, 60), (83, 86)):
            for x in range(start, min(end, self.spec.width)):
                if not any(a <= x < b for a, b in self.spec.gaps):
                    self.coins.append((float(x * TILE + 16), GROUND - 24.0))
        self.shields = [(x * TILE + 16.0, GROUND - 32.0) for x in self.spec.shields]
        self.gate_rect = pygame.Rect(18 * TILE, 96, TILE, GROUND - 96)
        self.switches = (pygame.Rect(6 * TILE, GROUND - 6, 40, 6),
                         pygame.Rect(10 * TILE, GROUND - 6, 40, 6))
