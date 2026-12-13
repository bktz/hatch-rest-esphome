#!/usr/bin/env python3
"""Make the installer's two downloads, the files a release carries so that nobody clones the repository, installs
Python by hand or types an address.

  hatch-installer-windows.zip   flash-hatch.cmd, flasher/, release/<the firmware> and python/: python.org's
                                embeddable Python with the Bluetooth library inside. Unpack, double-click.
  hatch-installer.tar.gz        the same without python/, in a folder hatch-installer/: Mac and Linux, where
                                flash-hatch.sh makes a Python environment on the first run with the Python
                                that is there.

  build_installer.py --out DIR [--image FILE] [--work DIR]

--image: the firmware to put in (an .ota.bin application image). Left out: the published one, fetched as the
installer itself fetches it. An installer with a firmware inside still looks for a newer published one when it
starts, and uses the one inside when there is no internet.

Runs on any system: the Windows parts are downloads that are unpacked, nothing of them is run here. Needs the
`packaging` module (pip install packaging) to read which packages the Bluetooth library wants on Windows.
"""
import argparse
import hashlib
import io
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "flasher"))

import server    # noqa: E402  (validate_application)
import startup   # noqa: E402  (the published firmware)

TOP = "hatch-installer"
# python.org's embeddable package: a Python that runs from its folder, with nothing installed on the PC.
PYTHON = "3.14.11"
EMBED_URL = f"https://www.python.org/ftp/python/{PYTHON}/python-{PYTHON}-embed-amd64.zip"
EMBED_SHA256 = "52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964"
TAG = "".join(PYTHON.split(".")[:2])   # 314
# What a marker in a package's requirements is asked about: the PC the bundle runs on, not this computer.
WINDOWS = {"platform_system": "Windows", "sys_platform": "win32", "os_name": "nt", "platform_machine": "AMD64",
           "python_version": ".".join(PYTHON.split(".")[:2]), "python_full_version": PYTHON,
           "implementation_name": "cpython", "platform_python_implementation": "CPython",
           "platform_release": "10", "platform_version": "10.0", "implementation_version": PYTHON, "extra": ""}
START = """Hatch installer

Windows:    double-click flash-hatch.cmd
Mac, Linux: in a terminal, in this folder:  sh flash-hatch.sh

A page opens in your browser and takes it from there.
The guide: https://github.com/redi2001/hatch-rest-esphome/blob/home/docs/install.md
"""


def shared_files(image):
    """(name in the bundle, bytes, executable) for what both downloads hold."""
    flasher = ROOT / "flasher"
    files = [("flash-hatch.cmd", (ROOT / "flash-hatch.cmd").read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"), False),
             # (A copy of the repository made on Windows can have this file with Windows line ends: sh refuses those.)
             ("flash-hatch.sh", (ROOT / "flash-hatch.sh").read_bytes().replace(b"\r\n", b"\n"), True),
             ("START.txt", START.replace("\n", "\r\n").encode(), False),
             ("LICENSE", (ROOT / "LICENSE").read_bytes(), False),
             (f"release/{image.name}", image.read_bytes(), False)]
    for path in sorted(flasher.iterdir()):
        if path.is_file() and (path.suffix in (".py", ".html", ".txt")) and not path.name.startswith("test_"):
            files.append((f"flasher/{path.name}", path.read_bytes(), False))
    for path in sorted((flasher / "windows").iterdir()):
        if path.is_file():
            files.append((f"flasher/windows/{path.name}", path.read_bytes(), False))
    return files


def fetched(url, sha256, work):
    """A download, kept in the work folder, refused unless it is byte for byte the one this script names."""
    kept = work / url.rsplit("/", 1)[1]
    if not kept.is_file() or hashlib.sha256(kept.read_bytes()).hexdigest() != sha256:
        with urllib.request.urlopen(url, timeout=120) as response:
            kept.write_bytes(response.read())
    found = hashlib.sha256(kept.read_bytes()).hexdigest()
    if found != sha256:
        raise SystemExit(f"{kept.name}: SHA-256 {found}, expected {sha256}")
    return kept.read_bytes()


def windows_wheels(requirements, folder):
    """The wheels the requirements need on Windows, for the bundle's Python: each asked for by name with pip
    (which downloads for another system only one package at a time), then read for what it needs in turn."""
    from packaging.requirements import Requirement
    from packaging.utils import canonicalize_name
    folder.mkdir(parents=True, exist_ok=True)
    todo = [Requirement(line) for line in requirements.read_text().splitlines() if line.strip() and not line.startswith("#")]
    have = {}
    while todo:
        wanted = todo.pop(0)
        name = canonicalize_name(wanted.name)
        if name in have or (wanted.marker and not wanted.marker.evaluate(WINDOWS)):
            continue
        before = set(folder.glob("*.whl"))
        done = subprocess.run(
            [sys.executable, "-m", "pip", "download", "-q", "--disable-pip-version-check", "--no-deps",
             "--only-binary=:all:", "--platform", "win_amd64", "--python-version", WINDOWS["python_version"],
             "--implementation", "cp", "--abi", f"cp{TAG}", "--abi", "abi3", "--abi", "none",
             "-d", str(folder), f"{wanted.name}{wanted.specifier}"], capture_output=True, text=True)
        new = set(folder.glob("*.whl")) - before
        if done.returncode != 0 or len(new) != 1:
            # Already there from an earlier run: pip then downloads nothing new.
            new = {p for p in folder.glob("*.whl") if canonicalize_name(p.name.split("-")[0]) == name}
            if done.returncode != 0 or len(new) != 1:
                raise SystemExit(f"pip could not fetch {wanted} for Windows:\n{done.stderr.strip()}")
        wheel = new.pop()
        have[name] = wheel
        with zipfile.ZipFile(wheel) as archive:
            metadata = next(n for n in archive.namelist() if n.endswith(".dist-info/METADATA"))
            for line in archive.read(metadata).decode("utf-8").splitlines():
                if not line.strip():
                    break   # the headers end here
                if line.startswith("Requires-Dist:"):
                    todo.append(Requirement(line.split(":", 1)[1].strip()))
    return [have[name] for name in sorted(have)]


def windows_python(work):
    """(name in the bundle, bytes) for python/: the embeddable Python and the Bluetooth library's packages."""
    files = []
    with zipfile.ZipFile(io.BytesIO(fetched(EMBED_URL, EMBED_SHA256, work))) as archive:
        for name in archive.namelist():
            if name.endswith("/"):
                continue
            data = archive.read(name)
            if name == f"python{TAG}._pth":
                # Where this Python looks for modules: itself, the packages below, and the installer's folder.
                data = f"python{TAG}.zip\r\n.\r\nLib\\site-packages\r\n..\\flasher\r\n".encode()
            files.append((f"python/{name}", data))
    seen = set()
    for wheel in windows_wheels(ROOT / "flasher" / "requirements.txt", work / f"wheels-win-{TAG}"):
        with zipfile.ZipFile(wheel) as archive:
            for name in archive.namelist():
                if name.endswith("/") or name in seen:
                    continue
                if ".data/" in name:
                    raise SystemExit(f"{wheel.name}: holds {name}; a wheel that needs installing cannot be unpacked in")
                seen.add(name)
                files.append((f"python/Lib/site-packages/{name}", archive.read(name)))
    return files


def write_zip(path, files):
    """No folder of its own inside: Windows' Extract All makes one, named after the ZIP."""
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name, data, *executable in sorted(files, key=lambda f: f[0]):
            entry = zipfile.ZipInfo(name, date_time=(2020, 1, 1, 0, 0, 0))
            entry.compress_type = zipfile.ZIP_DEFLATED
            entry.external_attr = (0o755 if executable and executable[0] else 0o644) << 16
            archive.writestr(entry, data)


def write_tar(path, files):
    with tarfile.open(path, "w:gz") as archive:
        for name, data, executable in sorted(files, key=lambda f: f[0]):
            entry = tarfile.TarInfo(f"{TOP}/{name}")
            entry.size, entry.mode, entry.mtime = len(data), 0o755 if executable else 0o644, 1577836800
            archive.addfile(entry, io.BytesIO(data))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--image", type=Path)
    parser.add_argument("--work", type=Path, default=ROOT / ".installer-build")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    args.work.mkdir(parents=True, exist_ok=True)
    image = args.image
    if image is None:
        choice = startup.choose_image(args.work / "published", check=server.validate_application)
        if choice["source"] != "published":
            raise SystemExit(f"the published firmware could not be fetched: {choice['note']}")
        image = choice["path"]
    payload = image.read_bytes()
    if not 0 < len(payload) <= server.MAX_IMAGE_BYTES:
        raise SystemExit(f"{image.name}: {len(payload)} bytes. {server.IMAGE_SIZE_ERROR}")
    try:
        server.validate_application(payload)
    except ValueError as exc:
        raise SystemExit(f"{image.name}: {exc}")
    shared = shared_files(image)
    write_tar(args.out / "hatch-installer.tar.gz", shared)
    write_zip(args.out / "hatch-installer-windows.zip", shared + windows_python(args.work))
    for made in ("hatch-installer.tar.gz", "hatch-installer-windows.zip"):
        data = (args.out / made).read_bytes()
        print(f"{made}: {len(data)} bytes, SHA-256 {hashlib.sha256(data).hexdigest()}, firmware {image.name}")


if __name__ == "__main__":
    main()
