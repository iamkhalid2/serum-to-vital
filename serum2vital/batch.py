"""Local batch export shared by the desktop app and packaged smoke tests."""

from __future__ import annotations

import base64
import json
import math
import re
import struct
import zipfile
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterator

from .convert import Options, SERUM1_EXTENSIONS, SERUM2_EXTENSIONS, _walk, convert_file
from .writer import build

PRESETS = SERUM1_EXTENSIONS | SERUM2_EXTENSIONS
PACK = "Serum Converted"
SOURCES = {
    "embedded": "Embedded",
    "builtin": "Built-in",
    "library": "From WAV",
    "recreated": "Rebuilt",
    "approximated": "Approximation",
    "placeholder": "Stand-in",
    "generated": "Generated",
    "default": "Default",
}


def discover(paths: list[Path], stopped=lambda: False) -> tuple[list[Path], dict[str, Path]]:
    """Collect local presets and WAVs only, without descending into directory links."""
    presets, waves = {}, {}
    for root in paths:
        for path in _walk(root) if root.is_dir() else (root,):
            if stopped():
                return [], {}
            ext = path.suffix.lower()
            if ext not in PRESETS | {".wav"} or path.name.startswith("._"):
                continue
            if path.is_symlink() or not path.is_file():
                continue
            if ext == ".wav":
                waves.setdefault(path.name.casefold(), path)
            else:
                presets[path.resolve()] = None
    return sorted(presets, key=lambda p: str(p).casefold()), waves


@dataclass
class Report:
    source: Path
    output: str = ""
    error: str = ""
    oscillators: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    # Store only a small first-frame thumbnail, even for a multi-GB pack.
    wave: bytes = b""

    def describe(self, conv) -> None:
        self.missing = list(
            dict.fromkeys(ref.replace("\\", "/").split("/")[-1] for ref in conv.missing_assets)
        )
        self.notes = list(
            dict.fromkeys(
                note.replace("no Serum folder was given", "the WAV was not supplied")
                for note in conv.notes
            )
        )
        for i, table in enumerate(conv.wavetables):
            if not table or conv.settings.get(f"osc_{i + 1}_on", 0.0) <= 0.5:
                continue
            frames = table["groups"][0]["components"][0]["keyframes"]
            kind = SOURCES.get(conv.wavetable_sources[i], "Default")
            if not self.wave and frames and "wave_data" in frames[0]:
                data = struct.unpack("<2048f", base64.b64decode(frames[0]["wave_data"]))
                self.wave = bytes(
                    round(127 + 127 * max(-1, min(1, x))) if math.isfinite(x) else 127
                    for x in data[::8]
                )
            count = len(frames)
            noun = "frame" if count == 1 else "frames"
            self.oscillators.append(f"Osc {i + 1}   {table['name']}  ·  {kind}  ·  {count} {noun}")
        if conv.settings.get("sample_on", 0.0) > 0.5:
            self.oscillators.append(f"Noise   {SOURCES.get(conv.sample_source, 'Default')}")


def filename(source: Path) -> str:
    # Only use the input file's stem. Never use a path embedded in a preset.
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", source.stem).strip(" .") or "Preset"
    if re.match(r"^(?:CON|PRN|AUX|NUL|COM\d|LPT\d)(?:\.|$)", name, re.I):
        name = "_" + name
    return name.encode()[:210].decode(errors="ignore").rstrip(" .") + ".vital"


def _variants(name: str) -> Iterator[str]:
    yield name
    stem, ext = name.rsplit(".", 1)
    index = 2
    while True:
        yield f"{stem} ({index}).{ext}"
        index += 1


@contextmanager
def _new_file(directory: Path, name: str):
    """Exclusively create a new file. Remove our own partial output on failure."""
    for candidate in _variants(name):
        path = directory / candidate
        try:
            stream = path.open("xb")
        except FileExistsError:
            continue
        try:
            with stream:
                yield path, stream
        except BaseException:
            path.unlink(missing_ok=True)
            raise
        return


@dataclass
class Batch:
    sources: list[Path]
    destination: Path
    frames: int = 256
    waves: dict[str, Path] = field(default_factory=dict)
    archive: bool = False
    archive_path: Path | None = field(default=None, init=False)

    def run(self, update: Callable[[Report], None], stopped=lambda: False) -> None:
        if not self.sources or stopped():
            return
        self.destination.mkdir(parents=True, exist_ok=True)
        if not self.archive:
            self._convert(None, update, stopped)
            return
        with _new_file(self.destination, PACK + ".zip") as (path, stream):
            with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED, compresslevel=5) as archive:
                self._convert(archive, update, stopped)
                empty = not archive.filelist
        if empty:
            path.unlink()
        else:
            self.archive_path = path

    def _convert(self, archive, update, stopped) -> None:
        claimed = set()
        options = Options(max_frames=self.frames, wav_files=self.waves)
        for source in self.sources:
            if stopped():
                return
            report = Report(source)
            try:
                conv = convert_file(source, options)
                report.describe(conv)
                data = json.dumps(build(conv), separators=(",", ":"), allow_nan=False).encode()
            except Exception as exc:
                report.error = str(exc) or type(exc).__name__
                update(report)
                continue
            name = filename(source)
            if archive is None:
                with _new_file(self.destination, name) as (path, stream):
                    stream.write(data)
                report.output = path.name
            else:
                entry = next(n for n in _variants(name) if n.casefold() not in claimed)
                claimed.add(entry.casefold())
                report.output = f"{PACK}/Presets/{entry}"
                archive.writestr(report.output, data)
            update(report)
