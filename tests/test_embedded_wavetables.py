"""Serum 1 presets carry the oscillator A/B wavetables they play.

The .fxp chunk is two zlib streams: the state blob, then the raw float32
frames of oscillator A followed by oscillator B.  The blob stores the byte
size of each table at 0x4968 / 0x496C (Init: 8192 + 8192, one frame each).
These tests build synthetic presets from the Init fixture so no third-party
preset is needed.
"""

from __future__ import annotations

import base64
import math
import struct
import zlib
from pathlib import Path

import pytest

from serum2vital import serum1
from serum2vital.convert import Options, convert_file
from serum2vital.serum_params import PARAMS

FIXTURES = Path(__file__).resolve().parent.parent / "DebugPresets" / "serum1"
INIT = FIXTURES / "00 init.fxp"
FRAME = 2048


def _param_offset(name: str) -> int:
    index = next(i for i, p in enumerate(PARAMS) if p[0] == name)
    if index < serum1.N_PARAMS_LOW:
        return serum1.OFF_PARAMS_LOW + 4 * index
    return serum1.OFF_PARAMS_HIGH + 4 * (index - serum1.N_PARAMS_LOW)


def _frames(count: int, harmonic_offset: int) -> list[list[float]]:
    """Distinct, recognisable frames: frame k is harmonic (k + offset)."""
    return [
        [0.5 * math.sin(2 * math.pi * (k + harmonic_offset) * i / FRAME) for i in range(FRAME)]
        for k in range(count)
    ]


def _pack(frames: list[list[float]]) -> bytes:
    return b"".join(struct.pack("<%df" % FRAME, *f) for f in frames)


def build_fxp(
    tmp_path: Path,
    frames_a: list[list[float]],
    frames_b: list[list[float]],
    *,
    sizes: tuple[int, int] | None = None,
    params: dict[str, float] | None = None,
    names: tuple[str, str] = ("\\Digital\\Test Table A.wav", "\\Analog\\Test Table B.wav"),
    name: str = "synthetic.fxp",
) -> Path:
    data = INIT.read_bytes()
    header = bytearray(data[: serum1.FXP_HEADER])
    blob = bytearray(serum1.decompress(str(INIT)))

    table_a, table_b = _pack(frames_a), _pack(frames_b)
    size_a, size_b = sizes or (len(table_a), len(table_b))
    struct.pack_into("<II", blob, serum1.OFF_EMBEDDED_SIZES, size_a, size_b)
    for offset, text in zip((serum1.OFF_WT_A, serum1.OFF_WT_B), names):
        raw = text.encode("latin-1")
        blob[offset : offset + 512] = raw + b"\0" * (512 - len(raw))
    for pname, value in (params or {}).items():
        struct.pack_into("<f", blob, _param_offset(pname), value)

    state = zlib.compress(bytes(blob))
    chunk = state + zlib.compress(table_a + table_b) + struct.pack("<I", len(state))
    struct.pack_into(">I", header, 56, len(chunk))
    struct.pack_into(">I", header, 4, serum1.FXP_HEADER + len(chunk))
    path = tmp_path / name
    path.write_bytes(bytes(header) + chunk)
    return path


def _keyframe(table: dict, index: int) -> tuple[float, ...]:
    keyframes = table["groups"][0]["components"][0]["keyframes"]
    return struct.unpack("<%df" % FRAME, base64.b64decode(keyframes[index]["wave_data"]))


def test_init_fixtures_embed_one_frame_per_oscillator():
    for path in sorted(FIXTURES.glob("*.fxp")):
        tables = serum1.read(str(path)).embedded_tables
        assert [len(t) for t in tables] == [1, 1], path.name


def test_reader_splits_oscillator_a_and_b(tmp_path):
    a, b = _frames(4, 1), _frames(2, 10)
    patch = serum1.read(str(build_fxp(tmp_path, a, b)))
    got_a, got_b = patch.embedded_tables
    assert len(got_a) == 4 and len(got_b) == 2
    assert got_a[3] == pytest.approx(a[3], abs=1e-6)
    assert got_b[0] == pytest.approx(b[0], abs=1e-6)


def test_inconsistent_sizes_fall_back_instead_of_guessing(tmp_path):
    a, b = _frames(4, 1), _frames(2, 10)
    path = build_fxp(tmp_path, a, b, sizes=(3 * FRAME * 4, 2 * FRAME * 4))
    assert serum1.read(str(path)).embedded_tables == [None, None]


def test_conversion_uses_embedded_tables_without_a_serum_folder(tmp_path):
    a, b = _frames(4, 1), _frames(2, 10)
    path = build_fxp(tmp_path, a, b, params={"Osc A On": 1.0, "Osc B On": 1.0})
    conv = convert_file(path, Options(serum_root=None, max_frames=256))

    assert not [n for n in conv.notes if "placeholder" in n], conv.notes
    table_a, table_b = conv.wavetables[0], conv.wavetables[1]
    assert table_a["name"] == "Test Table A"          # no Windows path left in the name
    assert table_b["name"] == "Test Table B"
    assert len(table_a["groups"][0]["components"][0]["keyframes"]) == 4
    assert _keyframe(table_a, 3) == pytest.approx(a[3], abs=1e-6)
    assert _keyframe(table_b, 1) == pytest.approx(b[1], abs=1e-6)


def test_embedded_tables_win_over_the_library_file(tmp_path):
    a, b = _frames(2, 1), _frames(1, 10)
    path = build_fxp(tmp_path, a, b, params={"Osc A On": 1.0})
    library = tmp_path / "Serum" / "Tables" / "Digital"
    library.mkdir(parents=True)
    # A library file with the same name but different content (e.g. a pack
    # update); Serum plays what the preset stored, so the converter must too.
    other = _pack(_frames(3, 20))
    fmt = struct.pack("<HHIIHH", 3, 1, 44100, 44100 * 4, 4, 32)
    body = b"WAVEfmt " + struct.pack("<I", 16) + fmt + b"data" + struct.pack("<I", len(other)) + other
    (library / "Test Table A.wav").write_bytes(b"RIFF" + struct.pack("<I", len(body)) + body)

    conv = convert_file(path, Options(serum_root=tmp_path / "Serum", max_frames=256))
    keyframes = conv.wavetables[0]["groups"][0]["components"][0]["keyframes"]
    assert len(keyframes) == 2
    assert _keyframe(conv.wavetables[0], 1) == pytest.approx(a[1], abs=1e-6)


def test_unreadable_embedded_layout_reports_the_missing_table(tmp_path):
    a, b = _frames(2, 1), _frames(1, 10)
    path = build_fxp(tmp_path, a, b, sizes=(0, 0), params={"Osc A On": 1.0})
    conv = convert_file(path, Options(serum_root=None))
    assert any("stand-in" in n for n in conv.notes)
    assert conv.wavetable_sources[0] == "placeholder"
    assert "\\Digital\\Test Table A.wav" in conv.missing_assets


def test_sources_are_reported_per_oscillator(tmp_path):
    path = build_fxp(tmp_path, _frames(2, 1), _frames(1, 10),
                     params={"Osc A On": 1.0, "Osc B On": 1.0, "Osc S On": 1.0})
    conv = convert_file(path, Options(serum_root=None))
    assert conv.wavetable_sources == ["embedded", "embedded", "builtin"]
    assert conv.missing_assets == []


def test_sub_oscillator_shapes_need_no_serum_folder(tmp_path):
    path = build_fxp(tmp_path, _frames(1, 1), _frames(1, 1),
                     params={"Osc S On": 1.0, "SubOscShape": 0.5})
    conv = convert_file(path, Options(serum_root=None))
    assert conv.wavetables[2] is not None
    assert not [n for n in conv.notes if "placeholder" in n], conv.notes


def test_missing_noise_sample_is_only_reported_when_noise_plays(tmp_path):
    quiet = build_fxp(tmp_path, _frames(1, 1), _frames(1, 1), params={"Osc N On": 0.0}, name="q.fxp")
    loud = build_fxp(tmp_path, _frames(1, 1), _frames(1, 1), params={"Osc N On": 1.0}, name="l.fxp")
    assert serum1.read(str(quiet)).noise_sample          # Init keeps a sample name
    for root in (None, tmp_path):
        assert not [n for n in convert_file(quiet, Options(serum_root=root)).notes if "noise" in n]
        assert [n for n in convert_file(loud, Options(serum_root=root)).notes if "noise sample" in n]
