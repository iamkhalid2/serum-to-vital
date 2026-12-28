"""Build a standalone bundle and exercise both preset formats before archiving."""

from __future__ import annotations

import importlib.metadata
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import sysconfig
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from serum2vital import __version__
from serum2vital.convert import Options, convert_file
from serum2vital.writer import build

NAME = "Serum to Vital"
MAC = sys.platform == "darwin"
OUTPUT = Path(os.environ.get("BUILD_ROOT", ROOT / "build")).resolve()
DIST = OUTPUT / "frozen"


def artwork():
    from PySide6.QtWidgets import QApplication
    from serum2vital.art import mark
    from PIL import Image

    app = QApplication([])
    png = OUTPUT / "mark.png"
    assert mark(1024).save(str(png))
    icon = OUTPUT / ("mark.icns" if MAC else "mark.ico")
    Image.open(png).save(icon)
    app.quit()
    return icon


def licenses(destination):
    folder = destination / "Licenses"
    folder.mkdir()
    for name in ("LICENSE", "NOTICE.md"):
        shutil.copy(ROOT / name, folder)
    for module in ("cbor2", "zstandard", "pyinstaller"):
        license_file = next(
            p
            for p in importlib.metadata.files(module)
            if p.name.lower().startswith(("license", "copying"))
        )
        shutil.copy(license_file.locate(), folder / (module + ".txt"))
    for base in (
        Path(sys.base_prefix),
        Path(sysconfig.get_path("stdlib")),
        Path(sys.executable).parent,
    ):
        if (base / "LICENSE.txt").is_file():
            shutil.copy(base / "LICENSE.txt", folder / "Python.txt")
            break
    else:
        raise RuntimeError("Missing Python license")
    (folder / "Qt.txt").write_text(
        "Qt, Qt for Python (PySide6) and Shiboken 6.10.3. Copyright The Qt Company Ltd.\n"
        "Distributed under GPL version 3. See LICENSE and https://www.qt.io/licensing/\n"
        "https://download.qt.io/archive/qt/6.10/6.10.3/submodules/\n"
        "https://download.qt.io/official_releases/QtForPython/pyside6/\n",
        encoding="utf-8",
    )


def smoke(binary, temp):
    fixtures = ROOT / "DebugPresets"
    subprocess.run(
        [str(binary), "--self-test", str(fixtures), str(temp)],
        check=True,
        timeout=90,
        env={**os.environ, "QT_QPA_PLATFORM": "offscreen"},
    )
    with zipfile.ZipFile(temp / "Serum Converted.zip") as archive:
        assert archive.testzip() is None and len(archive.namelist()) == 2
        for source in (fixtures / "serum1" / "00 init.fxp", fixtures / "5.SerumPreset"):
            expected = build(convert_file(source, Options(max_frames=256)))
            name = source.stem + ".vital"
            data = (temp / name).read_bytes()
            assert json.loads(data) == expected
            assert archive.read("Serum Converted/Presets/" + name) == data
            print("Packaged conversion verified:", source.name, len(data))


def package():
    os.chdir(ROOT)
    if sys.platform not in ("darwin", "win32"):
        raise SystemExit("Build on macOS or Windows")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    arch = platform.machine().lower()
    label = ("macOS-Apple-Silicon" if arch == "arm64" else "macOS-Intel") if MAC else "Windows-x64"
    if not MAC and arch not in ("amd64", "x86_64"):
        raise SystemExit("Use a Windows x64 build host.")
    options = ["--osx-bundle-identifier", "xyz.iamkhalid.serumtovital"] if MAC else []
    subprocess.run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--windowed",
            "--onedir",
            "--noupx",
            "--name",
            NAME,
            "--icon",
            str(artwork()),
            "--paths",
            str(ROOT),
            "--workpath",
            str(OUTPUT / "cache"),
            "--distpath",
            str(DIST),
            "--specpath",
            str(OUTPUT),
            "--exclude-module",
            "numpy",
            "--exclude-module",
            "PIL",
            "--exclude-module",
            "PySide6.QtQml",
            "--exclude-module",
            "PySide6.QtQuick",
            *options,
            "desktop/launch.py",
        ],
        check=True,
    )
    bundle = DIST / (NAME + ".app" if MAC else NAME)
    binary = bundle / ("Contents/MacOS/" + NAME if MAC else NAME + ".exe")
    if MAC:
        import plistlib

        info = bundle / "Contents/Info.plist"
        data = plistlib.loads(info.read_bytes())
        data.update(
            CFBundleShortVersionString=__version__,
            CFBundleVersion=__version__,
            LSMinimumSystemVersion="13.0",
            NSHighResolutionCapable=True,
            NSMusicUsageDescription="Save your converted Vital presets in the Music folder.",
        )
        info.write_bytes(plistlib.dumps(data))
        subprocess.run(
            ["codesign", "--force", "--sign", "-", "--timestamp=none", str(bundle)], check=True
        )
        subprocess.run(["codesign", "--verify", "--deep", "--strict", str(bundle)], check=True)
    with tempfile.TemporaryDirectory() as tmp:
        smoke(binary, Path(tmp))
    target = OUTPUT / ("Serum-to-Vital-" + label + ".zip")
    with tempfile.TemporaryDirectory(dir=OUTPUT) as tmp:
        stage = Path(tmp) / NAME
        if MAC:
            stage.mkdir()
            subprocess.run(["ditto", str(bundle), str(stage / bundle.name)], check=True)
        else:
            shutil.copytree(bundle, stage)
        licenses(stage)
        shutil.copy(ROOT / "desktop" / "Start Here.txt", stage)
        if MAC:
            subprocess.run(
                ["ditto", "-c", "-k", "--keepParent", "--norsrc", str(stage), str(target)],
                check=True,
            )
        else:
            shutil.make_archive(str(target.with_suffix("")), "zip", root_dir=tmp, base_dir=NAME)
    with zipfile.ZipFile(target) as z:
        assert z.testzip() is None and "Serum to Vital/Licenses/LICENSE" in z.namelist()
    print("Ready:", target)


if __name__ == "__main__":
    package()
