"""Persistent level unlocks and separate solo and co-op leaderboards."""

from datetime import datetime
from pathlib import Path

from .config import PROFILE_PATH
from .levels import LEVELS
from .storage import SaveError, _read_json, _write_json, number
from .world import World


LEADERBOARD_SIZE = 5
ENTRY_FIELDS = {"score", "coins", "level", "level_name", "elapsed",
                "won", "kills", "rescues", "date"}


def _rank(entry):
    return -entry["score"], entry["elapsed"]


class ProfileStore:
    def __init__(self, path=PROFILE_PATH):
        self.path = Path(path)

    def load(self) -> dict:
        try:
            data = _read_json(self.path)
            number(data["version"], 1, 1, True)
            number(data["unlocked_level"], 0, len(LEVELS) - 1, True)
            boards = data["leaderboard"]
            if not isinstance(boards, dict) or set(boards) != {"1", "2"}:
                raise ValueError
            for entries in boards.values():
                if not isinstance(entries, list) or len(entries) > LEADERBOARD_SIZE:
                    raise ValueError
                for entry in entries:
                    if not isinstance(entry, dict) or set(entry) != ENTRY_FIELDS:
                        raise ValueError
                    number(entry["score"], 1, 100000000, True)
                    number(entry["level"], 0, len(LEVELS) - 1, True)
                    number(entry["elapsed"], 0, 10000000)
                    for key in ("coins", "kills", "rescues"):
                        number(entry[key], 0, 2000000, True)
                    if (type(entry["won"]) is not bool or not isinstance(entry["level_name"], str)
                            or not isinstance(entry["date"], str)):
                        raise ValueError
                entries.sort(key=_rank)
            return data
        except (SaveError, OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError):
            return {"version": 1, "unlocked_level": 0, "leaderboard": {"1": [], "2": []}}

    def unlock_level(self, level_index: int) -> int:
        data = self.load()
        current = data["unlocked_level"]
        unlocked = min(max(current, level_index), len(LEVELS) - 1)
        if unlocked > current:
            data["unlocked_level"] = unlocked
            if not self._save(data):
                return current
        return unlocked

    def is_unlocked(self, level_index: int) -> bool:
        return 0 <= level_index <= self.load()["unlocked_level"]

    def record_run(self, world: World) -> tuple[bool, int | None]:
        if world.phase not in ("victory", "game_over") or world.score <= 0:
            return False, None
        entry = dict(score=world.score, coins=world.coins, level=world.level.index,
                     level_name=world.level.spec.name, elapsed=world.total_elapsed,
                     won=world.phase == "victory", kills=sum(world.player_kills),
                     rescues=sum(world.player_rescues),
                     date=datetime.now().isoformat(sep=" ", timespec="minutes"))
        data = self.load()
        entries = data["leaderboard"][str(world.player_count)]
        ranked = sorted([*entries, entry], key=_rank)[:LEADERBOARD_SIZE]
        for rank, candidate in enumerate(ranked, start=1):
            if candidate is entry:
                entries[:] = ranked
                if self._save(data):
                    return True, rank
                break
        return False, None

    def get_leaderboard(self, player_count: int) -> list[dict]:
        return self.load()["leaderboard"].get(str(player_count), [])

    def _save(self, data):
        try:
            _write_json(self.path, data)
        except (OSError, ValueError):
            return False
        return True
