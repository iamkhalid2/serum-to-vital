"""POST /api/convert — Serum preset in, Vital preset out (Vercel Python function).

Request: multipart/form-data
    preset      the .fxp (Serum 1) or .SerumPreset (Serum 2) file   (required)
    assets      any number of .wav files: wavetables / noise samples the
                preset references but does not embed                 (optional)
    max_frames  wavetable keyframes to keep, 1-256 (default 256)     (optional)

Response 200: application/octet-stream, gzip of
    <report JSON>\n<.vital document bytes>
so the .vital is delivered byte for byte and the whole payload stays under
Vercel's 4.5 MB response limit.  If even the gzip is too large, wavetables are
thinned (256 -> 128 -> 64 ...) and the report says so.

Errors: JSON {"ok": false, "error": "..."} with a 4xx/5xx status.

Nothing is stored: the upload lives in a temporary directory for the length
of the request.
"""

from __future__ import annotations

import gzip
import json
import re
import sys
import tempfile
import traceback
from email import policy
from email.parser import BytesParser
from http.server import BaseHTTPRequestHandler
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from serum2vital import serum1, serum2  # noqa: E402
from serum2vital.convert import (  # noqa: E402
    SERUM1_EXTENSIONS,
    SERUM2_EXTENSIONS,
    Options,
    convert_file,
)
from serum2vital.writer import build  # noqa: E402

ENGINE_VERSION = "serum-to-vital engine 2.0 (embedded, rebuilt and generated assets)"
MAX_REQUEST_BYTES = 4_400_000          # Vercel rejects bodies over 4.5 MB
MAX_RESPONSE_BYTES = 4_300_000
FRAME_STEPS = (256, 128, 64, 32, 16, 8)
OSC_LABELS = {
    "serum1": ("Oscillator A", "Oscillator B", "Sub oscillator"),
    # Serum 2's third oscillator takes Vital osc 3; its sub only when that is off.
    "serum2": ("Oscillator 1", "Oscillator 2", "Oscillator 3 / sub"),
}
READ_ERRORS = (
    serum1.NotASerumPreset,
    serum1.SerumReadError,
    serum2.NotASerumPreset,
    serum2.SerumReadError,
)


class RequestError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def _safe_name(name: str, fallback: str) -> str:
    """A file name that is safe to create in a temp dir and to offer for download."""
    name = Path((name or "").replace("\\", "/")).name
    name = re.sub(r"[^\w .,()\[\]&+'-]", "_", name).strip(" .")
    return name[:120] or fallback


def parse_multipart(content_type: str, body: bytes) -> tuple[dict, list[tuple[str, str, bytes]]]:
    """Return ({field: text}, [(field, filename, data)]) from a multipart body."""
    if "multipart/form-data" not in (content_type or ""):
        raise RequestError(415, "send the preset as multipart/form-data")
    message = BytesParser(policy=policy.HTTP).parsebytes(
        b"Content-Type: " + content_type.encode("latin-1") + b"\r\n\r\n" + body
    )
    if not message.is_multipart():
        raise RequestError(400, "malformed multipart body")
    fields: dict = {}
    files: list = []
    for part in message.iter_parts():
        field = part.get_param("name", header="content-disposition")
        filename = part.get_filename()
        data = part.get_payload(decode=True) or b""
        if filename is not None:
            files.append((field, filename, data))
        elif field:
            fields[field] = data.decode("utf-8", "replace")
    return fields, files


def _note_kind(text: str) -> str:
    head = text.split(":", 1)[0].strip().lower()
    return head if head in ("approximation", "conflict", "unsupported", "unknown", "warning") else "info"


def _clean_note(text: str, serum_root: Path | None) -> str:
    """Rephrase CLI wording ("--serum-root", temp paths) for the web."""
    if serum_root is not None:
        text = text.replace(f" under {serum_root}", " among the uploaded files")
        text = text.replace(str(serum_root), "the uploaded files")
    text = text.replace("no Serum folder was given", "its file was not uploaded")
    return text


def _keyframes(table: dict | None) -> int:
    try:
        return len(table["groups"][0]["components"][0]["keyframes"])
    except (TypeError, KeyError, IndexError):
        return 0


def build_report(conv, fmt: str, frames: int, requested: int, serum_root: Path | None) -> dict:
    s = conv.settings
    oscillators = []
    labels = OSC_LABELS["serum2" if fmt.startswith("Serum 2") else "serum1"]
    for slot, label in enumerate(labels):
        table = conv.wavetables[slot]
        oscillators.append({
            "label": label,
            "on": s.get(f"osc_{slot + 1}_on", 0.0) > 0.5,
            "reference": conv.wavetable_refs[slot],
            "table": (table or {}).get("name"),
            "source": conv.wavetable_sources[slot],
            "frames": _keyframes(table),
        })
    missing = []
    for ref in dict.fromkeys(conv.missing_assets):
        missing.append({"reference": ref, "file": Path(ref.replace("\\", "/")).name})
    return {
        "ok": True,
        "name": conv.name,
        "author": conv.author,
        "format": fmt,
        "category": list(conv.category) if conv.category else None,
        "oscillators": oscillators,
        "noise": {
            "on": s.get("sample_on", 0.0) > 0.5,
            "reference": conv.sample_ref,
            "source": conv.sample_source,
            "name": (conv.sample or {}).get("name"),
            "generator": conv.noise_generator,
        },
        "notes": [
            {"kind": _note_kind(n), "text": _clean_note(n, serum_root)}
            for n in dict.fromkeys(conv.notes)
        ],
        "missing_assets": missing,
        "max_frames": frames,
        "frames_reduced": frames < requested,
        "engine": ENGINE_VERSION,
    }


def convert_upload(preset_name: str, preset_data: bytes, assets: list[tuple[str, bytes]],
                   requested_frames: int) -> tuple[dict, bytes, str]:
    """Convert one uploaded preset. Returns (report, .vital bytes, download name)."""
    suffix = Path(preset_name).suffix.lower()
    if suffix not in SERUM1_EXTENSIONS | SERUM2_EXTENSIONS:
        raise RequestError(415, "expected a Serum .fxp or .SerumPreset file")
    fmt = "Serum 1 (.fxp)" if suffix in SERUM1_EXTENSIONS else "Serum 2 (.SerumPreset)"

    with tempfile.TemporaryDirectory(prefix="s2v-") as tmp:
        tmp_path = Path(tmp)
        preset_path = tmp_path / _safe_name(preset_name, "preset" + suffix)
        if preset_path.suffix.lower() != suffix:
            preset_path = preset_path.with_name(preset_path.name + suffix)
        preset_path.write_bytes(preset_data)

        serum_root = None
        if assets:
            # The converter resolves references by file name under Tables/ and
            # Noises/, so an upload works whatever folder it came from.
            serum_root = tmp_path / "serum"
            for sub in ("Tables", "Noises"):
                (serum_root / sub).mkdir(parents=True)
            for index, (name, data) in enumerate(assets):
                safe = _safe_name(name, f"asset{index}.wav")
                for sub in ("Tables", "Noises"):
                    (serum_root / sub / safe).write_bytes(data)

        steps = [requested_frames] + [f for f in FRAME_STEPS if f < requested_frames]
        for frames in steps:
            try:
                conv = convert_file(preset_path, Options(serum_root=serum_root, max_frames=frames))
            except READ_ERRORS as exc:
                raise RequestError(422, f"could not read this preset: {exc}") from exc
            document = json.dumps(build(conv), separators=(",", ":")).encode("utf-8")
            report = build_report(conv, fmt, frames, requested_frames, serum_root)
            if frames < requested_frames:
                report["notes"].append({
                    "kind": "approximation",
                    "text": f"wavetables thinned to {frames} keyframes to fit the web service's "
                            "size limit; the CLI keeps all 256",
                })
            payload_size = len(gzip.compress(document, 6))
            if payload_size <= MAX_RESPONSE_BYTES:
                break
        else:
            raise RequestError(413, "the converted preset is too large for the web service")

    download = _safe_name(conv.name, Path(preset_name).stem or "preset") + ".vital"
    report["filename"] = download
    return report, document, download


class handler(BaseHTTPRequestHandler):
    """Vercel's Python runtime looks for a class named `handler`."""

    def _send(self, status: int, body: bytes, content_type: str, extra: dict | None = None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def _error(self, status: int, message: str):
        body = json.dumps({"ok": False, "error": message}).encode("utf-8")
        self._send(status, body, "application/json")

    def do_GET(self):
        body = json.dumps({"ok": True, "service": "serum-to-vital", "engine": ENGINE_VERSION,
                           "usage": "POST multipart/form-data with a 'preset' file"}).encode()
        self._send(200, body, "application/json")

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length") or 0)
            if length <= 0:
                raise RequestError(400, "empty request")
            if length > MAX_REQUEST_BYTES:
                raise RequestError(413, "upload is larger than 4.4 MB; send fewer or smaller files")
            body = self.rfile.read(length)
            fields, files = parse_multipart(self.headers.get("Content-Type", ""), body)

            presets = [(n, d) for f, n, d in files if f == "preset"]
            if len(presets) != 1:
                raise RequestError(400, "send exactly one file in the 'preset' field")
            assets = [(n, d) for f, n, d in files
                      if f == "assets" and n.lower().endswith(".wav") and d]
            try:
                frames = int(fields.get("max_frames", 256))
            except ValueError:
                frames = 256
            frames = max(1, min(256, frames))

            report, document, _ = convert_upload(presets[0][0], presets[0][1], assets, frames)
            payload = gzip.compress(
                json.dumps(report, separators=(",", ":")).encode("utf-8") + b"\n" + document, 6
            )
            self._send(200, payload, "application/octet-stream", {"X-S2V-Format": "gzip-report-vital-1"})
        except RequestError as exc:
            self._error(exc.status, str(exc))
        except Exception:  # noqa: BLE001 - the client gets a message, the log gets the trace
            traceback.print_exc()
            self._error(500, "conversion failed unexpectedly; please open an issue with the preset name")

    def log_message(self, fmt, *args):  # keep Vercel logs free of per-request noise
        pass
