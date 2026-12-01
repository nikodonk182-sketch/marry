from pathlib import Path

WIDTH, HEIGHT = 1024, 640
TILE = 32
GROUND = 544
STEP = 1 / 120
ROOT = Path(__file__).resolve().parent.parent
SAVE_DIR = ROOT / "saves"
SAVE_SLOTS = 3
SAVE_PATH = SAVE_DIR / "slot1.json"
PROFILE_PATH = SAVE_DIR / "profile.json"
SHOT_DIR = ROOT / "screenshots"

SKY = (119, 200, 231)
INK = (27, 46, 61)
CREAM = (255, 245, 210)
GOLD = (255, 203, 83)
PLAYER_COLORS = (GOLD, (104, 214, 255))
GATE_OPEN_SECONDS = 8.0
DOWNED_SECONDS = 8.0
RESCUE_SECONDS = 1.5
RESCUE_DISTANCE = 64
