"""Validated JSON saves; only replace live state after all checks succeed."""

import json
import math
import os
import tempfile
from dataclasses import fields
from pathlib import Path

from .config import DOWNED_SECONDS, GATE_OPEN_SECONDS, RESCUE_SECONDS
from .entities import Enemy, Player
from .world import World


class SaveError(Exception):
    pass


def number(value, low, high, integer=False):
    if type(value) not in ((int,) if integer else (int, float)):
        raise SaveError("存档数值格式错误")
    if not math.isfinite(value) or not low <= value <= high:
        raise SaveError("存档数值超出范围")
    return value


def restore(data):
    if not isinstance(data, dict) or type(data.get("version")) is not int or data["version"] not in (1, 2, 3):
        raise SaveError("不支持此存档版本")
    try:
        if data["version"] == 1:
            # Migrate original single-player saves without rewriting the file.
            data = dict(data)
            data.update(version=2, player_count=1, players=[data.pop("player")],
                        player_coins=[data["coins"]], checkpoints=[data.pop("checkpoint")],
                        finished=[data["phase"] == "clear"])
        level = number(data["level"], 0, 2, True)
        player_count = number(data["player_count"], 1, 2, True)
        world = World(player_count)
        world.enter_level(level)
        if data["version"] < 3:
            # A teammate may already be beyond the new gate in an older save.
            # Unlock it in that case so migration cannot strand either player.
            beyond = any(p["x"] + 24 > world.gate.barrier.left for p in data["players"])
            data = dict(data, version=3, downed=[0.0] * player_count,
                        rescue_progress=[0.0] * player_count,
                        gate={"opened": beyond,
                              "remaining": GATE_OPEN_SECONDS if beyond and player_count == 1 else 0.0})
        for key, low, high in (("score", 0, 100000000), ("coins", 0, 1000000),
                               ("lives", 1, 9), ("stage_score", 0, 100000000),
                               ("stage_coins", 0, 1000000)):
            setattr(world, key, number(data[key], low, high, True))
        if world.stage_score > world.score or world.stage_coins > world.coins:
            raise SaveError("存档进度不一致")
        world.remaining = number(data["remaining"], 0, 180)
        world.elapsed = number(data["elapsed"], 0, 10000000)
        if data["phase"] not in ("playing", "clear"):
            raise SaveError("存档状态错误")
        world.phase = data["phase"]
        for key in ("checkpoints", "finished"):
            values = data[key]
            if (not isinstance(values, list) or len(values) != player_count
                    or any(type(v) is not bool for v in values)):
                raise SaveError("双人进度状态错误")
            setattr(world, key, list(values))
        if (world.phase == "clear") != all(world.finished):
            raise SaveError("通关状态不一致")
        counts = data["player_coins"]
        if not isinstance(counts, list) or len(counts) != player_count:
            raise SaveError("个人金币数据不完整")
        for count in counts:
            number(count, 0, 1000000, True)
        if sum(counts) != world.coins:
            raise SaveError("个人金币与总金币不一致")
        world.player_coins = list(counts)
        players = data["players"]
        if not isinstance(players, list) or len(players) != player_count:
            raise SaveError("角色数量错误")
        for index, p in enumerate(players):
            if not isinstance(p, dict) or set(p) != {f.name for f in fields(Player)}:
                raise SaveError("角色数据不完整")
            for key, lo, hi in (("x", 0, world.level.width - 24), ("y", -1000, 701),
                                ("vx", -300, 300), ("vy", -600, 800),
                                ("shield", 0, 12), ("invincible", 0, 2),
                                ("coyote", 0, 0.1), ("jump_buffer", 0, 0.13)):
                number(p[key], lo, hi)
            number(p["jumps"], 0, 2, True)
            if type(p["facing"]) is not int or p["facing"] not in (-1, 1) or type(p["grounded"]) is not bool:
                raise SaveError("角色方向或落地状态错误")
            if world.finished[index] and p["x"] < world.level.goal:
                raise SaveError("终点位置与状态不一致")
            world.players[index] = Player(**p)
        for key, maximum in (("downed", DOWNED_SECONDS), ("rescue_progress", RESCUE_SECONDS)):
            values = data[key]
            if not isinstance(values, list) or len(values) != player_count:
                raise SaveError("救援数据不完整")
            for value in values:
                number(value, 0, maximum)
            setattr(world, key, list(values))
        for index, timer in enumerate(world.downed):
            progress = world.rescue_progress[index]
            if (timer and (player_count == 1 or world.finished[index])) or (not timer and progress):
                raise SaveError("倒地与救援状态不一致")
        gate = data["gate"]
        if not isinstance(gate, dict) or set(gate) != {"opened", "remaining"} or type(gate["opened"]) is not bool:
            raise SaveError("机关数据错误")
        timer = number(gate["remaining"], 0, GATE_OPEN_SECONDS)
        if (player_count == 2 and timer != 0) or (player_count == 1 and gate["opened"] != (timer > 0)):
            raise SaveError("机关计时状态不一致")
        world.gate.opened, world.gate.remaining = gate["opened"], timer
        enemies = data["enemies"]
        if not isinstance(enemies, list) or len(enemies) != len(world.enemies):
            raise SaveError("敌人数据不完整")
        for i, enemy in enumerate(enemies):
            if not isinstance(enemy, dict) or set(enemy) != {"x", "y", "vx", "alive"}:
                raise SaveError("敌人格式错误")
            number(enemy["x"], 0, world.level.width)
            number(enemy["y"], 0, 640)
            number(enemy["vx"], -60, 60)
            if type(enemy["alive"]) is not bool:
                raise SaveError("敌人状态错误")
            world.enemies[i] = Enemy(**enemy)
        for key, count in (("collected", len(world.level.coins)),
                           ("used_blocks", len(world.level.blocks)),
                           ("used_shields", len(world.level.shields))):
            values = data[key]
            if not isinstance(values, list) or len(values) > count:
                raise SaveError("道具数据错误")
            for value in values:
                number(value, 0, count - 1, True)
            if len(set(values)) != len(values):
                raise SaveError("道具数据重复")
            setattr(world, key, set(values))
        return world
    except (KeyError, TypeError, ValueError, OverflowError, RecursionError) as exc:
        raise SaveError("存档损坏或缺少字段") from exc


class SaveStore:
    def __init__(self, path):
        self.path = Path(path)

    def save(self, world):
        temporary = None
        try:
            data = world.snapshot()
            restore(data)
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.path.parent,
                                             prefix=".slot-", suffix=".tmp", delete=False) as f:
                temporary = f.name
                json.dump(data, f, ensure_ascii=False, indent=2, allow_nan=False)
                f.flush()
                os.fsync(f.fileno())
            os.replace(temporary, self.path)
        except (OSError, ValueError) as exc:
            raise SaveError("无法写入存档，请检查目录权限") from exc
        finally:
            if temporary and os.path.exists(temporary):
                try:
                    os.unlink(temporary)
                except OSError:
                    pass

    def load(self):
        try:
            if self.path.stat().st_size > 1024 * 1024:
                raise SaveError("存档文件过大")
            with self.path.open(encoding="utf-8") as f:
                return restore(json.load(f))
        except FileNotFoundError as exc:
            raise SaveError("还没有存档，开始冒险后按 F5 保存") from exc
        except (OSError, ValueError, RecursionError) as exc:
            raise SaveError("无法读取存档，文件可能已损坏") from exc
