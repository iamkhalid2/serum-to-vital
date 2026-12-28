"""Regression coverage for the local desktop flow. Never contacts a server."""

from __future__ import annotations

from pathlib import Path
import json
import shutil
import socket
import struct
import zipfile

import pytest

from serum2vital.batch import Batch, discover, filename
from serum2vital.convert import convert_file, Options
from serum2vital.writer import build
from test_embedded_wavetables import _frames, _pack, build_fxp

ROOT = Path(__file__).resolve().parents[1]
S1 = ROOT / "DebugPresets" / "serum1" / "00 init.fxp"
S2 = ROOT / "DebugPresets" / "5.SerumPreset"


def test_site_has_no_uploads():
    assert not (ROOT / "api/convert.py").exists()
    assert "functions" not in json.loads((ROOT / "vercel.json").read_text())
    worker = json.loads((ROOT / "wrangler.json").read_text())
    assert "main" not in worker and worker["assets"]["directory"] == "./public"
    assert (ROOT / "public" / "_headers").is_file()
    for page in (ROOT / "public").glob("*.html"):
        text = page.read_text(encoding="utf-8")
        assert "/api/convert" not in text and 'type="file"' not in text
        assert "<script src=" not in text


@pytest.mark.parametrize("source", [S1, S2])
def test_offline(tmp_path, monkeypatch, source):
    def deny(*args, **kwargs):
        raise AssertionError("Conversion tried to use a network socket.")

    monkeypatch.setattr(socket, "socket", deny)
    expected = build(convert_file(source, Options(max_frames=256)))
    before = source.read_bytes()
    reports = []
    Batch([source], tmp_path).run(reports.append)
    assert not reports[0].error and len(reports[0].wave) == 256
    assert json.loads((tmp_path / reports[0].output).read_bytes()) == expected
    assert before == source.read_bytes()


def test_full_tables_are_not_thinned_by_response_size(tmp_path):
    source = build_fxp(
        tmp_path, _frames(256, 1), _frames(256, 7), params={"Osc A On": 1.0, "Osc B On": 1.0}
    )
    reports = []
    Batch([source], tmp_path).run(reports.append)
    data = (tmp_path / "synthetic.vital").read_bytes()
    assert len(data) > 4_500_000
    tables = json.loads(data)["settings"]["wavetables"]
    for table in tables[:2]:
        assert len(table["groups"][0]["components"][0]["keyframes"]) == 256
    assert not reports[0].missing
    assert "256 frames" in reports[0].oscillators[1]


def test_add_wave_and_retry(tmp_path):
    source = build_fxp(
        tmp_path, _frames(2, 1), _frames(1, 1), sizes=(0, 0), params={"Osc A On": 1.0}
    )
    reports = []
    Batch([source], tmp_path).run(reports.append)
    assert "Test Table A.wav" in reports[0].missing
    table = _pack(_frames(4, 3))
    fmt = struct.pack("<HHIIHH", 3, 1, 44100, 44100 * 4, 4, 32)
    body = (
        b"WAVEfmt " + struct.pack("<I", 16) + fmt + b"data" + struct.pack("<I", len(table)) + table
    )
    wav = tmp_path / "TEST TABLE A.WAV"
    wav.write_bytes(b"RIFF" + struct.pack("<I", len(body)) + body)
    _, waves = discover([wav])
    Batch([source], tmp_path, waves=waves).run(reports.append)
    assert not reports[-1].missing and "4 frames" in reports[-1].oscillators[0]
    assert reports[-1].output == "synthetic (2).vital"


def test_folders_repeats_and_broken_files(tmp_path):
    folder = tmp_path / "nested"
    folder.mkdir()
    a = tmp_path / "Bass.fxp"
    b = folder / "Bass.fxp"
    for path in (a, b, folder / "._Bass.fxp"):
        shutil.copy(S1, path)
    bad = folder / "broken.SerumPreset"
    bad.write_bytes(b"broken")
    (tmp_path / "ignore.txt").write_text("no")
    files, _ = discover([a, tmp_path, b])
    assert set(files) == {a, b, bad} and len(files) == 3
    old = tmp_path / "Bass.vital"
    old.write_bytes(b"unchanged")
    reports = []
    Batch([bad, a, b], tmp_path).run(reports.append)
    assert reports[0].error
    assert [r.output for r in reports[1:]] == ["Bass (2).vital", "Bass (3).vital"]
    assert old.read_bytes() == b"unchanged"


def test_archive_unique_cancel_and_empty(tmp_path):
    items = []
    batch = Batch([S1, S1, S2], tmp_path, archive=True)
    batch.run(items.append, lambda: len(items) == 2)
    with zipfile.ZipFile(batch.archive_path) as archive:
        assert archive.namelist() == [
            "Serum Converted/Presets/00 init.vital",
            "Serum Converted/Presets/00 init (2).vital",
        ]
        assert archive.testzip() is None
    broken = tmp_path / "bad.fxp"
    broken.write_bytes(b"bad")
    Batch([broken], tmp_path, archive=True).run(items.append)
    assert items[-1].error and len(list(tmp_path.glob("*.zip"))) == 1
    Batch([S1], tmp_path, archive=True).run(items.append)
    assert (tmp_path / "Serum Converted (2).zip").exists()


def test_cross_platform_filenames():
    assert filename(Path("AUX.fxp")) == "_AUX.vital"
    assert filename(Path("good.serumPRESET")) == "good.vital"
    assert len(filename(Path("音" * 200 + ".fxp")).encode()) < 250


def test_cancel_before_work_creates_nothing(tmp_path):
    out = tmp_path / "export"
    Batch([S1], out).run(lambda _: pytest.fail("unexpected output"), lambda: True)
    assert not out.exists()
