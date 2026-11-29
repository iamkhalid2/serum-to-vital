"""How the converter fills oscillators and noise when a preset does or does
not carry its own audio.

Serum never stores factory wavetables or noise samples inside a preset, so
the converter resolves each slot through a fixed chain (embedded, library,
built-in, recreated, approximated, stand-in).  Every preset here is built from
the Init fixtures in DebugPresets, so no third-party preset or Xfer audio is
needed.
"""

from __future__ import annotations

import base64
import hashlib
import json
import math
import struct
import zlib
from pathlib import Path

import cbor2
import pytest
import zstandard

from serum2vital import serum1, serum2, synthesis
from serum2vital.convert import Options, convert_file
from serum2vital.serum_params import PARAMS
from serum2vital.wavetables import VITAL_MAX_POSITION, keyframe_plan

ROOT = Path(__file__).resolve().parent.parent / "DebugPresets"
S1_INIT = ROOT / "serum1" / "00 init.fxp"
S2_INIT = ROOT / "1.SerumPreset"
FRAME = 2048


# --------------------------------------------------------------------------- #
# Serum 2 helpers
# --------------------------------------------------------------------------- #
def write_serum2(path: Path, meta: dict, state: dict, *, keep_hash: bool = False) -> Path:
    frame = zstandard.ZstdCompressor(level=3).compress(cbor := cbor2.dumps(state))
    meta = dict(meta)
    if not keep_hash:
        meta["hash"] = hashlib.md5(frame).hexdigest()
    header = json.dumps(meta, separators=(",", ":")).encode()
    path.write_bytes(b"XferJson\x00" + struct.pack("<Q", len(header)) + header
                     + struct.pack("<II", len(cbor), 2) + frame)
    return path


def serum2_init() -> tuple[dict, dict]:
    patch = serum2.read(str(S2_INIT))
    return dict(patch.meta), patch.state


def _frames(count: int, offset: int = 1) -> list[list[float]]:
    return [[0.5 * math.sin(2 * math.pi * (k + offset) * i / FRAME) for i in range(FRAME)]
            for k in range(count)]


def _decode(table: dict, index: int) -> tuple[float, ...]:
    keyframes = table["groups"][0]["components"][0]["keyframes"]
    return struct.unpack("<%df" % FRAME, base64.b64decode(keyframes[index]["wave_data"]))


def _component(table: dict) -> dict:
    return table["groups"][0]["components"][0]


# --------------------------------------------------------------------------- #
# Serum 2: embedded tables, table position, noise, checksum, schema drift
# --------------------------------------------------------------------------- #
def test_serum2_embedded_table_wins_and_needs_no_file(tmp_path):
    meta, state = serum2_init()
    frames = _frames(3)
    wt = state["Oscillator0"]["WTOsc0"]
    wt.pop("relativePathToWT", None)
    wt.update(embeddedWTData=[v for f in frames for v in f], numFrames=3 * FRAME,
              tableDisplayName="My Table", interpolateAfterLoad=0)
    path = write_serum2(tmp_path / "embedded.SerumPreset", meta, state)

    conv = convert_file(path, Options())
    assert conv.wavetable_sources[0] == "embedded"
    assert conv.wavetables[0]["name"] == "My Table"
    assert len(_component(conv.wavetables[0])["keyframes"]) == 3
    assert _decode(conv.wavetables[0], 2) == pytest.approx(frames[2], abs=1e-6)
    assert conv.missing_assets == []


def test_serum2_table_position_is_a_1_to_256_scale(tmp_path):
    meta, state = serum2_init()
    state["Oscillator0"]["WTOsc0"]["plainParams"] = {"kParamTablePos": 128.5}
    conv = convert_file(write_serum2(tmp_path / "pos.SerumPreset", meta, state), Options())
    assert conv.settings["osc_1_wave_frame"] == pytest.approx(256 * 127.5 / 255)


def test_serum2_generated_white_noise_is_synthesised(tmp_path):
    meta, state = serum2_init()
    noise = state["Oscillator3"]
    noise["plainParams"] = {"kParamEnable": 1.0}
    noise["NoiseOsc3"].pop("relativePathToNoiseSample")
    noise["NoiseOsc3"]["plainParams"] = {"kParamNoiseType": "White"}
    conv = convert_file(write_serum2(tmp_path / "noise.SerumPreset", meta, state), Options())
    assert conv.sample_source == "generated"
    assert conv.sample["name"] == "White Noise"
    assert conv.missing_assets == []


def test_serum2_factory_noise_sample_reports_missing_only_when_playing(tmp_path):
    meta, state = serum2_init()          # Init keeps 'Organics/AC hum1.wav' with noise off
    conv = convert_file(write_serum2(tmp_path / "off.SerumPreset", meta, state), Options())
    assert conv.missing_assets == []
    state["Oscillator3"]["plainParams"] = {"kParamEnable": 1.0}
    conv = convert_file(write_serum2(tmp_path / "on.SerumPreset", meta, state), Options())
    assert conv.sample_source == "placeholder"
    assert conv.missing_assets == ["Organics/AC hum1.wav"]


def test_serum2_embedded_noise_is_used(tmp_path):
    meta, state = serum2_init()
    state["Oscillator3"]["plainParams"] = {"kParamEnable": 1.0}
    data = [0.25 * math.sin(i / 7.0) for i in range(4000)]
    state["Oscillator3"]["NoiseOsc3"].update(embeddedNoiseData=data, numFrames=4000, numChannels=1)
    conv = convert_file(write_serum2(tmp_path / "emb.SerumPreset", meta, state), Options())
    assert conv.sample_source == "embedded"
    assert conv.sample["length"] == 4000


def test_serum2_checksum_mismatch_is_reported_not_fatal(tmp_path):
    meta, state = serum2_init()
    meta["hash"] = "0" * 32
    path = write_serum2(tmp_path / "bad.SerumPreset", meta, state, keep_hash=True)
    assert serum2.read(str(path)).checksum_ok is False
    conv = convert_file(path, Options())
    assert any("checksum" in n for n in conv.notes)
    good = write_serum2(tmp_path / "good.SerumPreset", *serum2_init())
    assert serum2.read(str(good)).checksum_ok is True


def test_serum2_word_valued_switches_do_not_break_conversion(tmp_path):
    # Serum 2.1 writes some switches as words where 2.0 wrote numbers.
    meta, state = serum2_init()
    state["Oscillator1"]["plainParams"] = {"kParamEnable": "On", "kParamVolume": "0.5"}
    state["Global0"]["plainParams"] = {"kParamLimitSameNotePolyphony": "Sustain"}
    conv = convert_file(write_serum2(tmp_path / "words.SerumPreset", meta, state), Options())
    assert conv.settings["osc_2_on"] == 1.0


def test_truncated_serum2_file_raises_a_clear_error(tmp_path):
    data = S2_INIT.read_bytes()
    path = tmp_path / "cut.SerumPreset"
    path.write_bytes(data[:40])
    with pytest.raises(serum2.SerumReadError):
        serum2.read(str(path))


# --------------------------------------------------------------------------- #
# Serum 1: the second stream (tables, tuning, noise) and stepped tables
# --------------------------------------------------------------------------- #
def _param_offset(name: str) -> int:
    index = next(i for i, p in enumerate(PARAMS) if p[0] == name)
    if index < serum1.N_PARAMS_LOW:
        return serum1.OFF_PARAMS_LOW + 4 * index
    return serum1.OFF_PARAMS_HIGH + 4 * (index - serum1.N_PARAMS_LOW)


def build_fxp(tmp_path: Path, frames_a, frames_b, *, tuning: bytes = b"", noise=None,
              interp=(0, 0), params=None, name="s1.fxp") -> Path:
    data = S1_INIT.read_bytes()
    header = bytearray(data[: serum1.FXP_HEADER])
    blob = bytearray(serum1.decompress(str(S1_INIT)))
    pack = lambda frames: b"".join(struct.pack("<%df" % FRAME, *f) for f in frames)
    table_a, table_b = pack(frames_a), pack(frames_b)
    struct.pack_into("<II", blob, serum1.OFF_EMBEDDED_SIZES, len(table_a), len(table_b))
    blob[serum1.OFF_EMBEDDED_INTERP] = interp[0]
    blob[serum1.OFF_EMBEDDED_INTERP + 1] = interp[1]
    struct.pack_into("<I", blob, serum1.OFF_TUNING_SIZE, len(tuning))
    noise_bytes = b""
    if noise:
        noise_bytes = b"".join(struct.pack("<%df" % len(ch), *ch) for ch in noise)
        struct.pack_into("<II", blob, serum1.OFF_NOISE_CHANNELS, len(noise), len(noise_bytes))
    for pname, value in (params or {}).items():
        struct.pack_into("<f", blob, _param_offset(pname), value)
    state = zlib.compress(bytes(blob))
    chunk = state + zlib.compress(table_a + table_b + tuning + noise_bytes) + struct.pack("<I", len(state))
    struct.pack_into(">I", header, 56, len(chunk))
    struct.pack_into(">I", header, 4, serum1.FXP_HEADER + len(chunk))
    path = tmp_path / name
    path.write_bytes(bytes(header) + chunk)
    return path


def test_serum1_tables_survive_tuning_and_noise_in_the_stream(tmp_path):
    tuning = b"; AnaMark tuning\n[Tuning]\n"
    noise = [[0.1 * math.sin(i / 3.0) for i in range(3000)]]
    path = build_fxp(tmp_path, _frames(2), _frames(1, 9), tuning=tuning, noise=noise,
                     params={"Osc N On": 1.0})
    patch = serum1.read(str(path))
    assert [len(t) for t in patch.embedded_tables] == [2, 1]
    assert patch.embedded_tuning == tuning
    assert patch.embedded_noise[0] == pytest.approx(noise[0], abs=1e-6)
    conv = convert_file(path, Options())
    assert conv.sample_source == "embedded"


def test_serum1_unaccounted_bytes_still_fall_back():
    # Extra bytes that no size field explains: refuse to guess at offsets.
    blob = bytearray(serum1.decompress(str(S1_INIT)))
    struct.pack_into("<II", blob, serum1.OFF_EMBEDDED_SIZES, 2 * FRAME * 4, FRAME * 4)
    struct.pack_into("<I", blob, serum1.OFF_TUNING_SIZE, 0)
    struct.pack_into("<II", blob, serum1.OFF_NOISE_CHANNELS, 0, 0)
    stream = b"\0" * (3 * FRAME * 4)
    assert serum1.read_embedded_data(bytes(blob), stream + b"x" * 10)["tables"] == [None, None]
    assert [len(t) for t in serum1.read_embedded_data(bytes(blob), stream)["tables"]] == [2, 1]


def test_serum1_stepped_table_parks_on_the_frame_serum_plays(tmp_path):
    path = build_fxp(tmp_path, _frames(4), _frames(1, 9), interp=(0, 1),
                     params={"Osc A On": 1.0, "A WTPos": 0.6})
    conv = convert_file(path, Options())
    component = _component(conv.wavetables[0])
    assert component["interpolation_style"] == 0                    # Vital kNone
    frame = int(0.6 * 4)                                             # Serum: floor(pos * frames)
    assert conv.settings["osc_1_wave_frame"] == dict(keyframe_plan(4))[frame]


def test_serum1_interpolated_table_keeps_crossfading(tmp_path):
    path = build_fxp(tmp_path, _frames(4), _frames(1, 9), interp=(1, 0),
                     params={"Osc A On": 1.0, "A WTPos": 0.6})
    conv = convert_file(path, Options())
    assert _component(conv.wavetables[0])["interpolation_style"] == 1
    assert conv.settings["osc_1_wave_frame"] == pytest.approx(0.6 * 256, abs=0.01)


def test_keyframes_span_vitals_full_0_to_256_range():
    plan = keyframe_plan(7)
    assert plan[0] == (0, 0) and plan[-1] == (6, VITAL_MAX_POSITION) and VITAL_MAX_POSITION == 256
    assert len(keyframe_plan(256, 64)) == 64


# --------------------------------------------------------------------------- #
# Factory tables: rebuilt, approximated, stand-in
# --------------------------------------------------------------------------- #
def _serum1_with_reference(tmp_path, reference: str) -> Path:
    data = S1_INIT.read_bytes()
    header = bytearray(data[: serum1.FXP_HEADER])
    blob = bytearray(serum1.decompress(str(S1_INIT)))
    struct.pack_into("<II", blob, serum1.OFF_EMBEDDED_SIZES, 0, 0)     # factory: nothing embedded
    raw = reference.encode("latin-1")
    blob[serum1.OFF_WT_A : serum1.OFF_WT_A + 512] = raw + b"\0" * (512 - len(raw))
    struct.pack_into("<f", blob, _param_offset("Osc A On"), 1.0)
    state = zlib.compress(bytes(blob))
    chunk = state + zlib.compress(b"") + struct.pack("<I", len(state))
    struct.pack_into(">I", header, 56, len(chunk))
    struct.pack_into(">I", header, 4, serum1.FXP_HEADER + len(chunk))
    path = tmp_path / "ref.fxp"
    path.write_bytes(bytes(header) + chunk)
    return path


def test_basic_shapes_is_rebuilt_not_reported_missing(tmp_path):
    conv = convert_file(_serum1_with_reference(tmp_path, "\\Analog\\Basic Shapes.wav"), Options())
    assert conv.wavetable_sources[0] == "recreated"
    assert len(_component(conv.wavetables[0])["keyframes"]) == 7
    assert conv.missing_assets == []


def test_basic_shapes_recipe_has_the_expected_harmonics():
    frames = synthesis.recreate_factory_table("Basic Shapes.wav")
    n = FRAME

    def harmonic(frame, k):
        re = sum(v * math.cos(2 * math.pi * k * i / n) for i, v in enumerate(frame))
        im = sum(v * math.sin(2 * math.pi * k * i / n) for i, v in enumerate(frame))
        return math.hypot(re, im)

    saw, tri, square = frames[1], frames[2], frames[3]
    assert harmonic(saw, 2) / harmonic(saw, 1) == pytest.approx(0.5, abs=0.01)       # 1/n
    assert harmonic(tri, 3) / harmonic(tri, 1) == pytest.approx(1 / 9, abs=0.01)     # 1/n^2, odd
    assert harmonic(square, 2) / harmonic(square, 1) < 0.01                           # odd only
    assert sum(frames[4]) / n == pytest.approx(0.5, abs=0.01)                         # 25 % pulse


def test_named_shape_is_approximated_and_still_requested(tmp_path):
    conv = convert_file(_serum1_with_reference(tmp_path, "/Analog/Analog_BD_Sin.wav"), Options())
    assert conv.wavetable_sources[0] == "approximated"
    assert conv.missing_assets == ["/Analog/Analog_BD_Sin.wav"]
    assert any(n.startswith("approximation:") for n in conv.notes)


def test_unknown_factory_table_gets_a_stand_in_saw(tmp_path):
    conv = convert_file(_serum1_with_reference(tmp_path, "/Digital/HarmonicSeries.wav"), Options())
    assert conv.wavetable_sources[0] == "placeholder"
    assert _decode(conv.wavetables[0], 0)[0] == pytest.approx(1.0)                    # saw starts at +1
    assert conv.missing_assets == ["/Digital/HarmonicSeries.wav"]


@pytest.mark.parametrize("colour", ["white", "pink", "brown", "blue", "violet"])
def test_noise_colours_have_the_right_tilt(colour):
    samples = synthesis.generate_noise(colour, seconds=0.25)
    diff = [b - a for a, b in zip(samples, samples[1:])]
    # Energy of the first difference relative to the signal: high for bright
    # noise, low for dark noise (white is 2.0 in theory).
    ratio = sum(d * d for d in diff) / sum(v * v for v in samples)
    expected = {"white": (1.7, 2.3), "pink": (0.05, 1.0), "brown": (0.0, 0.05),
                "blue": (2.3, 4.0), "violet": (1.0, 4.0)}[colour]
    assert expected[0] < ratio < expected[1]
    assert max(abs(v) for v in samples) == pytest.approx(0.9)
    assert synthesis.generate_noise(colour, seconds=0.05) == synthesis.generate_noise(colour, seconds=0.05)
