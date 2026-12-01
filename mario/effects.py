"""Short-lived pixel particles in world coordinates."""

from dataclasses import dataclass
from random import Random

from .config import CREAM, GOLD, PLAYER_COLORS


# Each burst specifies count, accent color, speed and downward acceleration.
BURSTS = {
    "coin": (9, GOLD, 110, 290),
    "shield": (16, (114, 252, 222), 120, 100),
    "stomp": (12, (218, 148, 102), 135, 330),
    "gate": (26, (147, 218, 178), 155, 235),
    "checkpoint": (15, (255, 147, 108), 115, 140),
    "downed": (13, (255, 115, 117), 105, 290),
    "revive": (19, (145, 245, 156), 125, 100),
    "clear": (36, (236, 153, 255), 170, 235),
}


@dataclass
class Particle:
    x: float
    y: float
    vx: float
    vy: float
    color: tuple[int, int, int]
    size: int
    gravity: float
    lifetime: float


class ParticleSystem:
    MAX_PARTICLES = 240

    def __init__(self):
        self.particles = []
        self._random = Random(0)

    def emit(self, event_type, x, y, owner=0):
        if event_type not in BURSTS:
            return
        count, accent, speed, gravity = BURSTS[event_type]
        palette = (accent, accent, CREAM, PLAYER_COLORS[owner])
        rng = self._random
        for _ in range(count):
            self.particles.append(Particle(
                x, y, rng.uniform(-speed, speed), rng.uniform(-speed, -speed / 4),
                rng.choice(palette), rng.randint(2, 5), gravity, rng.uniform(0.25, 0.7),
            ))
        overflow = len(self.particles) - self.MAX_PARTICLES
        if overflow > 0:
            del self.particles[:overflow]

    def update(self, dt):
        for particle in self.particles:
            particle.lifetime -= dt
            particle.vy += particle.gravity * dt
            particle.x += particle.vx * dt
            particle.y += particle.vy * dt
        self.particles[:] = [p for p in self.particles if p.lifetime > 0]

    def clear(self):
        self.particles.clear()
        self._random.seed(0)
