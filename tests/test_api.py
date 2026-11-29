"""The /api/convert function, exercised over real HTTP with the handler class
Vercel runs (served locally by http.server)."""

from __future__ import annotations

import gzip
import json
import sys
import threading
import urllib.error
import urllib.request
import uuid
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "api"))

import convert as api  # noqa: E402
from test_embedded_wavetables import FRAME, _frames, _pack, build_fxp  # noqa: E402

FIXTURES = ROOT / "DebugPresets"


@pytest.fixture(scope="module")
def base_url():
    server = ThreadingHTTPServer(("127.0.0.1", 0), api.handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}/api/convert"
    server.shutdown()


def _multipart(fields: dict, files: list[tuple[str, str, bytes]]) -> tuple[bytes, str]:
    boundary = uuid.uuid4().hex
    out = bytearray()
    for name, value in fields.items():
        out += f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
    for field, filename, data in files:
        out += (f'--{boundary}\r\nContent-Disposition: form-data; name="{field}"; filename="{filename}"\r\n'
                "Content-Type: application/octet-stream\r\n\r\n").encode() + data + b"\r\n"
    out += f"--{boundary}--\r\n".encode()
    return bytes(out), f"multipart/form-data; boundary={boundary}"


def post(url: str, fields: dict, files: list) -> tuple[int, dict, bytes]:
    body, ctype = _multipart(fields, files)
    request = urllib.request.Request(url, data=body, method="POST", headers={"Content-Type": ctype})
    try:
        with urllib.request.urlopen(request) as response:
            raw = response.read()
            status = response.status
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read()), b""
    payload = gzip.decompress(raw)
    head, _, vital = payload.partition(b"\n")
    return status, json.loads(head), vital


def test_health(base_url):
    with urllib.request.urlopen(base_url) as response:
        assert json.loads(response.read())["ok"] is True


def test_serum1_preset_round_trip(base_url, tmp_path):
    a, b = _frames(3, 1), _frames(2, 7)
    preset = build_fxp(tmp_path, a, b, params={"Osc A On": 1.0, "Osc B On": 1.0})
    status, report, vital = post(base_url, {"max_frames": "256"}, [("preset", "My Bass.fxp", preset.read_bytes())])
    assert status == 200
    doc = json.loads(vital)
    assert doc["synth_version"] == "1.5.5"
    assert report["format"].startswith("Serum 1")
    assert [o["source"] for o in report["oscillators"][:2]] == ["embedded", "embedded"]
    assert [o["frames"] for o in report["oscillators"][:2]] == [3, 2]
    assert report["missing_assets"] == []
    assert report["filename"].endswith(".vital")
    assert len(doc["settings"]["wavetables"]) == 3


def test_serum2_preset(base_url):
    data = (FIXTURES / "5.SerumPreset").read_bytes()
    status, report, vital = post(base_url, {}, [("preset", "5.SerumPreset", data)])
    assert status == 200
    assert report["format"].startswith("Serum 2")
    assert json.loads(vital)["settings"]


def test_missing_table_is_listed_then_filled_by_an_upload(base_url, tmp_path):
    # sizes that do not match the stream: nothing usable is embedded
    preset = build_fxp(tmp_path, _frames(2, 1), _frames(1, 1), sizes=(0, 0), params={"Osc A On": 1.0})
    status, report, _ = post(base_url, {}, [("preset", "p.fxp", preset.read_bytes())])
    assert status == 200
    assert report["oscillators"][0]["source"] == "placeholder"
    assert report["missing_assets"][0]["file"] == "Test Table A.wav"
    assert "/tmp" not in json.dumps(report)

    table = _pack(_frames(4, 3))
    import struct
    fmt = struct.pack("<HHIIHH", 3, 1, 44100, 44100 * 4, 4, 32)
    body = b"WAVEfmt " + struct.pack("<I", 16) + fmt + b"data" + struct.pack("<I", len(table)) + table
    wav = b"RIFF" + struct.pack("<I", len(body)) + body
    status, report, _ = post(base_url, {}, [("preset", "p.fxp", preset.read_bytes()),
                                            ("assets", "Test Table A.wav", wav)])
    assert status == 200
    assert report["oscillators"][0]["source"] == "library"
    assert report["oscillators"][0]["frames"] == 4
    assert report["missing_assets"] == []


def test_wrong_file_type_is_rejected(base_url):
    status, body, _ = post(base_url, {}, [("preset", "song.mp3", b"ID3...")])
    assert status == 415 and body["ok"] is False


def test_garbage_preset_is_a_clean_error(base_url):
    status, body, _ = post(base_url, {}, [("preset", "broken.fxp", b"not a preset at all")])
    assert status == 422 and "could not read" in body["error"]


def test_request_without_preset(base_url):
    status, body, _ = post(base_url, {"max_frames": "64"}, [])
    assert status == 400


def test_oversized_output_is_thinned_to_fit(monkeypatch, tmp_path):
    monkeypatch.setattr(api, "MAX_RESPONSE_BYTES", 200_000)
    preset = build_fxp(tmp_path, _frames(64, 1), _frames(1, 1), params={"Osc A On": 1.0})
    report, document, _ = api.convert_upload("big.fxp", preset.read_bytes(), [], 256)
    assert report["frames_reduced"] is True
    assert report["max_frames"] < 64
    assert len(gzip.compress(document, 6)) <= 200_000
    assert any("thinned" in n["text"] for n in report["notes"])


def test_frame_count_matches_frame_constant():
    assert FRAME == 2048
