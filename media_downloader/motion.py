"""Motion language for the whole app, after the D3 Motion Pro system:

* interactive things (hover, press, values that chase a target) move on real springs,
  stepped with semi-implicit Euler, sub-stepped at 1/120 s so they feel the same at any
  frame rate, using the system's presets (stiffness, damping);
* timed things (open, close, minimize, the CRT switch-on) are pure functions of time:
  a from-rest spring for travel, a critically damped curve for fades and colour mixes.
"""
from __future__ import annotations

import math

PRESETS = {
    "follow": (900.0, 50.0),   # tracks a target: no overshoot, no lag
    "settle": (280.0, 22.0),   # lands on a value with one subtle overshoot
    "soft": (260.0, 24.0),     # large panels and windows
    "lead": (620.0, 36.0),
    "trail": (190.0, 19.0),
    "pop": (520.0, 16.0),      # icon / badge pop
    "fade": (420.0, 32.0),     # opacity and small micro-moves
}


def clamp(x: float, a: float = 0.0, b: float = 1.0) -> float:
    return min(b, max(a, x))


def mix(a: float, b: float, p: float) -> float:
    return a + (b - a) * p


def soft(p: float) -> float:
    """Critically damped, zero start velocity, no overshoot: crossfades and colour mixes."""
    if p <= 0:
        return 0.0
    if p >= 1:
        return 1.0
    f = lambda q: 1 - math.exp(-7 * q) * (1 + 7 * q)  # noqa: E731
    return f(p) / f(1)


def expo(p: float) -> float:
    """Ease-out expo: only for small reveals (never a large area, it reads as a flash)."""
    if p <= 0:
        return 0.0
    if p >= 1:
        return 1.0
    return (1 - 2 ** (-10 * p)) / (1 - 2 ** (-10))


def preset_curve(name: str, seconds: float):
    """A from-rest damped spring for a preset, as a function of p in 0..1 over `seconds`
    (zero start velocity, so the first frame never jerks; normalized to end exactly at 1)."""
    k, c = PRESETS[name]
    w = math.sqrt(k)
    z = c / (2 * w)
    if z >= 1:              # critically / over damped presets: no oscillation
        raw = lambda s: 1 - math.exp(-w * s) * (1 + w * s)  # noqa: E731
    else:
        wd = w * math.sqrt(1 - z * z)
        raw = lambda s: 1 - math.exp(-z * w * s) * (math.cos(wd * s) + (z * w / wd) * math.sin(wd * s))  # noqa: E731
    end = raw(seconds)

    def curve(p: float) -> float:
        if p <= 0:
            return 0.0
        if p >= 1:
            return 1.0
        return raw(p * seconds) / end
    return curve


class Spring:
    """An interactive spring: set a target, call step(dt) every frame."""

    def __init__(self, value: float = 0.0, preset: str = "settle"):
        self.x = float(value)
        self.v = 0.0
        self.target = float(value)
        self.k, self.c = PRESETS[preset]

    def to(self, target: float, preset: str | None = None):
        self.target = float(target)
        if preset:
            self.k, self.c = PRESETS[preset]

    def snap(self, value: float):
        self.x = self.target = float(value)
        self.v = 0.0

    def step(self, dt: float) -> float:
        dt = min(dt, 0.05)                          # a stalled frame never explodes the spring
        n = max(1, math.ceil(dt / (1 / 120)))
        h = dt / n
        for _ in range(n):
            f = -self.k * (self.x - self.target) - self.c * self.v
            self.v += f * h
            self.x += self.v * h
        return self.x

    def settled(self, eps: float = 0.001) -> bool:
        return abs(self.x - self.target) < eps and abs(self.v) < eps


def release(preset: str = "soft", v0: float = 4.0):
    """A spring let go from 1 toward 0 with a small outward push first (anticipation):
    returns (curve(p) for p in 0..1, seconds), ending exactly when it reaches 0."""
    k, c = PRESETS[preset]
    w = math.sqrt(k)
    z = c / (2 * w)
    wd = w * math.sqrt(1 - z * z)
    x = lambda s: math.exp(-z * w * s) * (math.cos(wd * s) + (v0 + z * w) / wd * math.sin(wd * s))  # noqa: E731
    lo, hi = 0.0, 2.0
    for _ in range(60):                     # first zero crossing
        mid = (lo + hi) / 2
        if x(mid) > 0 and all(x(mid * f) > 0 for f in (0.25, 0.5, 0.75)):
            lo = mid
        else:
            hi = mid
    seconds = lo

    def curve(p: float) -> float:
        if p <= 0:
            return 1.0
        if p >= 1:
            return 0.0
        return max(0.0, x(p * seconds))
    return curve, seconds
