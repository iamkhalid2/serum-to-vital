"""Stand-ins for the Serum assets a preset names but does not carry.

Serum never embeds its factory wavetables or noise samples in a preset (the
WAVs carry a "factory" flag in their ``clm `` chunk), so a preset that uses one
stores only its path.  Without the user's own Serum folder the converter has
three honest options, tried in this order:

1. **Recreated** -- the factory table is made of textbook shapes, so it can be
   rebuilt sample for sample from formulas (no Xfer audio is shipped).  Each
   recipe was checked against a real copy of the table; see docs/FORMATS.md.
2. **Approximated** -- the table name says what it is ("Saw", "Square",
   "PWM", ...), so a matching analytic shape stands in, and the file stays on
   the missing list so a user who has it can still drop it in.
3. **Generated noise** -- Serum 2's generated noise types and noise samples
   named by colour ("White", "Pink", "Brown") are synthesised.

Everything here is deterministic (fixed seeds), so the same preset always
converts to the same bytes.
"""

from __future__ import annotations

import base64
import math
import random
import re
import struct
from pathlib import Path

FRAME = 2048


# --------------------------------------------------------------------------- #
# Single-cycle shapes, phase-aligned the way Serum's own tables are
# --------------------------------------------------------------------------- #
def sine() -> list[float]:
    return [math.sin(2.0 * math.pi * i / FRAME) for i in range(FRAME)]


def saw_down() -> list[float]:
    """+1 falling to -1, as in Serum's Basic Shapes frame 2."""
    return [1.0 - 2.0 * i / FRAME for i in range(FRAME)]


def triangle() -> list[float]:
    """Sine-phase triangle: 0 -> +1 -> 0 -> -1 -> 0."""
    out = []
    for i in range(FRAME):
        x = i / FRAME
        if x < 0.25:
            out.append(4.0 * x)
        elif x < 0.75:
            out.append(2.0 - 4.0 * x)
        else:
            out.append(4.0 * x - 4.0)
    return out


def pulse(low_samples: int) -> list[float]:
    """-1 for `low_samples`, then +1, with Serum's two-sample rising edge."""
    out = [-1.0 if i < low_samples - 2 else 1.0 for i in range(FRAME)]
    out[low_samples - 2] = -0.5
    out[low_samples - 1] = 0.25
    return out


def half_saw() -> list[float]:
    """Two half-cycle ramps with half-wave symmetry (odd harmonics only)."""
    half = FRAME // 2
    out = []
    for i in range(FRAME):
        if i < half:
            out.append(1.0 - i / half)
        elif i == half:
            out.append(-0.5)
        else:
            out.append(-1.0 + (i - half) / half)
    return out


def pwm(frames: int = 8) -> list[list[float]]:
    """Pulse width sweeping from 50 % down to ~6 %."""
    widths = [0.5 - 0.44 * k / max(1, frames - 1) for k in range(frames)]
    return [pulse(max(3, round(w * FRAME))) for w in widths]


# --------------------------------------------------------------------------- #
# Factory tables that can be rebuilt exactly
# --------------------------------------------------------------------------- #
def _basic_shapes() -> list[list[float]]:
    # Frames 2..7 match a real copy of the table to float32 precision; frame 1
    # is a sine (the copy we checked had that frame hand-edited).
    return [sine(), saw_down(), triangle(), pulse(1024), pulse(512), pulse(256), half_saw()]


FACTORY_RECIPES = {
    "basic shapes": _basic_shapes,
}


def _normalise(reference: str) -> str:
    stem = Path(reference.replace("\\", "/")).stem.lower()
    stem = re.sub(r"[_\-.]+", " ", stem)
    stem = re.sub(r"\s+", " ", stem).strip()
    return stem


def recreate_factory_table(reference: str) -> list[list[float]] | None:
    """Frames for a factory table rebuilt from formulas, or None."""
    recipe = FACTORY_RECIPES.get(_normalise(reference))
    return recipe() if recipe else None


# --------------------------------------------------------------------------- #
# Approximations from the table's name
# --------------------------------------------------------------------------- #
# Order matters: the first keyword found in the name wins, so specific words
# ("pwm", "square") come before generic ones ("pulse", "sub").
_NAME_HINTS: list[tuple[str, str]] = [
    (r"\bpwm\b", "pwm"),
    (r"\b(square|sqr|sq)\b", "square"),
    (r"\b(tri|triangle|triangular)\b", "triangle"),
    (r"\b(saw|sawtooth|saws|supersaw|ramp)\b", "saw"),
    (r"\b(sine|sin|sinus)\b", "sine"),
    (r"\bpulse\b", "pulse"),
    (r"\bsub\b", "sine"),
]


def approximate_table(reference: str) -> tuple[list[list[float]], str] | None:
    """(frames, shape name) when the table's name names a basic shape."""
    name = _normalise(reference)
    # CamelCase names ("AnalogSaw") hide the keyword; split them too.
    spaced = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", Path(reference.replace("\\", "/")).stem).lower()
    for text in (name, re.sub(r"[_\-.]+", " ", spaced)):
        for pattern, shape in _NAME_HINTS:
            if re.search(pattern, text):
                return _shape_frames(shape), shape
    return None


def _shape_frames(shape: str) -> list[list[float]]:
    if shape == "pwm":
        return pwm()
    if shape == "square":
        return [pulse(1024)]
    if shape == "pulse":
        return [pulse(512)]
    if shape == "triangle":
        return [triangle()]
    if shape == "saw":
        return [saw_down()]
    return [sine()]


def stand_in_table() -> list[list[float]]:
    """What an oscillator plays when its table is unknown: a saw, which keeps
    the oscillator audible and the filters reacting the way most patches
    expect (a sine stand-in leaves nothing for a filter to work on)."""
    return [saw_down()]


# --------------------------------------------------------------------------- #
# Noise
# --------------------------------------------------------------------------- #
NOISE_SECONDS = 1.0
NOISE_RATE = 44100

_NOISE_COLOURS: list[tuple[str, str]] = [
    (r"(white|bright ?white|hiss)", "white"),
    (r"\bpink\b", "pink"),
    (r"(brown|brownian|red ?noise|\bred\b)", "brown"),
    (r"\bblue\b", "blue"),
    (r"(violet|purple)", "violet"),
    (r"(grey|gray)", "pink"),
]


def noise_colour(text: str) -> str | None:
    """Colour of noise a Serum 2 noise type or sample name describes."""
    lowered = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", text).lower()
    lowered = re.sub(r"[_\-./\\]+", " ", lowered)
    for pattern, colour in _NOISE_COLOURS:
        if re.search(pattern, lowered):
            return colour
    return None


def generate_noise(colour: str, seconds: float = NOISE_SECONDS, rate: int = NOISE_RATE,
                   seed: int = 0x5E2A) -> list[float]:
    """Deterministic coloured noise, peak-normalised to 0.9 like Vital's own."""
    rng = random.Random(seed)
    count = int(seconds * rate)
    white = [rng.uniform(-1.0, 1.0) for _ in range(count)]
    if colour == "pink" or colour == "violet":
        # Paul Kellet's refined pink filter (-3 dB/octave).
        b0 = b1 = b2 = b3 = b4 = b5 = b6 = 0.0
        out = []
        for w in white:
            b0 = 0.99886 * b0 + w * 0.0555179
            b1 = 0.99332 * b1 + w * 0.0750759
            b2 = 0.96900 * b2 + w * 0.1538520
            b3 = 0.86650 * b3 + w * 0.3104856
            b4 = 0.55000 * b4 + w * 0.5329522
            b5 = -0.7616 * b5 - w * 0.0168980
            out.append(b0 + b1 + b2 + b3 + b4 + b5 + b6 + w * 0.5362)
            b6 = w * 0.115926
        if colour == "violet":
            out = [b - a for a, b in zip([0.0] + out[:-1], out)]
    elif colour == "brown":
        level, out = 0.0, []
        for w in white:
            level = 0.998 * level + 0.02 * w     # leaky integrator (-6 dB/oct)
            out.append(level)
    elif colour == "blue":
        out = [b - a for a, b in zip([0.0] + white[:-1], white)]
    else:
        out = white
    mean = sum(out) / len(out)
    out = [v - mean for v in out]
    peak = max(abs(v) for v in out) or 1.0
    return [0.9 * v / peak for v in out]


def samples_to_vital(channels: list[list[float]], name: str, sample_rate: int = NOISE_RATE,
                     max_seconds: float = 4.0) -> dict:
    """Vital's `sample` object (16-bit PCM, base64) from float channels."""
    limit = int(sample_rate * max_seconds)
    left = channels[0][:limit]

    def encode(values: list[float]) -> str:
        pcm = struct.pack("<%dh" % len(values),
                          *[max(-32768, min(32767, int(round(v * 32767.0)))) for v in values])
        return base64.b64encode(pcm).decode("ascii")

    data = {"name": name, "length": len(left), "sample_rate": sample_rate, "samples": encode(left)}
    if len(channels) > 1:
        right = channels[1][:limit]
        if len(right) == len(left):
            data["samples_stereo"] = encode(right)
    return data
