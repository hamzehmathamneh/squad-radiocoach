"""Builds the portable app: python build.py  ->  release/SquadRadioCoach.zip

Needs Python 3.13 with requirements.txt and pyinstaller installed.
"""
import hashlib
import importlib.metadata as meta
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from gui import logo
from paths import VERSION

HERE = Path(__file__).parent
PARTS = ("onnx-asr", "onnxruntime", "numpy", "pillow", "sounddevice", "SoundCard", "cffi", "pycparser", "flatbuffers", "protobuf", "packaging")
NAME = "SquadRadioCoach"
MODEL_NOTICE = """Speech model (downloaded on the first start, not part of this folder)
Parakeet TDT 0.6B v2 by NVIDIA: https://huggingface.co/nvidia/parakeet-tdt-0.6b-v2
Converted to ONNX and int8 by istupakov: https://huggingface.co/istupakov/parakeet-tdt-0.6b-v2-onnx
Licence: Creative Commons Attribution 4.0, https://creativecommons.org/licenses/by/4.0/
"""
VERSION_FILE = """VSVersionInfo(ffi=FixedFileInfo(filevers={four}, prodvers={four}, mask=0x3f, flags=0, OS=0x40004, fileType=1, subtype=0, date=(0, 0)),
kids=[StringFileInfo([StringTable('040904B0', [StringStruct('FileDescription', 'Squad RadioCoach'), StringStruct('ProductName', 'Squad RadioCoach'),
StringStruct('FileVersion', '{v}'), StringStruct('ProductVersion', '{v}'), StringStruct('OriginalFilename', 'SquadRadioCoach.exe'),
StringStruct('Comments', 'Beta. Unofficial fan tool. Not affiliated with Offworld Industries.')])]), VarFileInfo([VarStruct('Translation', [1033, 1200])])])"""


def licences():
    """The licence texts of everything that is inside the app."""
    texts = [f"Squad RadioCoach {VERSION} contains or uses these parts.\n", MODEL_NOTICE]
    for part in PARTS:
        dist = meta.distribution(part)
        files = [f for f in dist.files or [] if any(w in f.name.upper() for w in ("LICENSE", "LICENCE", "COPYING", "NOTICE")) and f.suffix not in (".py", ".pyc")]
        kind = dist.metadata.get("License-Expression") or (dist.metadata.get("License") or "").split("\n")[0]
        texts.append(f"{part} {dist.version}  ({kind})\n{dist.metadata.get('Home-page') or ''}\n\n" + "\n\n".join(Path(f.locate()).read_text(encoding="utf-8", errors="replace") for f in files))
    texts.append("sounddevice contains PortAudio: http://www.portaudio.com/license.html (MIT-style)\nCopyright (c) 1999-2006 Ross Bencina and Phil Burk")
    texts.append("Python, with Tcl/Tk, OpenSSL and libffi\n\n" + (Path(sys.base_prefix) / "LICENSE.txt").read_text(encoding="utf-8", errors="replace"))
    return ("\n\n" + "=" * 100 + "\n\n").join(texts)


def main():
    with tempfile.TemporaryDirectory() as temp:
        temp = Path(temp)
        logo(256).save(temp / "icon.ico", sizes=[(n, n) for n in (16, 24, 32, 48, 64, 128, 256)])
        four = tuple(int(n) for n in (VERSION.split(".") + ["0"] * 4)[:4])
        (temp / "version.txt").write_text(VERSION_FILE.format(four=four, v=VERSION), encoding="utf-8")
        subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed", "--onedir", "--noupx", "--name", NAME, "--contents-directory", "app",
                        "--icon", temp / "icon.ico", "--version-file", temp / "version.txt", "--collect-data", "onnx_asr", "--collect-data", "soundcard",
                        "--copy-metadata", "onnx-asr", "--hidden-import", "_cffi_backend", "--exclude-module", "huggingface_hub", "--exclude-module", "setuptools",
                        "--distpath", temp / "dist", "--workpath", temp / "work", "--specpath", temp, HERE / "gui.py"], check=True)
        folder = temp / "dist" / NAME
        for file in (folder / "app" / "_sounddevice_data" / "portaudio-binaries").iterdir():
            if file.name != "libportaudio64bit.dll":          # other systems, and ASIO, which may not be passed on
                file.unlink()
        (folder / "licenses.txt").write_text(licences(), encoding="utf-8")
        release = HERE / "release"
        release.mkdir(exist_ok=True)
        made = Path(shutil.make_archive(str(release / NAME), "zip", temp / "dist", NAME))
    print(f"{made.name}: {made.stat().st_size / 1e6:.0f} MB\nSHA-256: {hashlib.sha256(made.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    main()
