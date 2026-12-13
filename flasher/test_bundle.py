"""The installer's two downloads (scripts/build_installer.py) and the two launchers. Nothing is fetched: the
Windows Python and the wheels are stood in for; the launchers are read, and the shell one is run by sh -n."""
import importlib.util
import io
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from test_server import app as application

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent

spec = importlib.util.spec_from_file_location("build_installer", ROOT / "scripts" / "build_installer.py")
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)


def archive(files):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as made:
        for name, content in files.items():
            made.writestr(name, content)
    return data.getvalue()


class Bundles(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.image = self.folder / "hatch-rest-2026.12.54.ota.bin"
        self.image.write_bytes(bytes(application()))
        embed = archive({"python.exe": b"MZ", f"python{build.TAG}._pth": b"python.zip\n.\n#import site\n",
                         "LICENSE.txt": b"PSF"})
        wheel = self.folder / "bleak-2.1.1-py3-none-any.whl"
        wheel.write_bytes(archive({"bleak/__init__.py": b"", "bleak-2.1.1.dist-info/METADATA": b"Name: bleak\n"}))
        with patch("sys.argv", ["build_installer.py", "--out", str(self.folder / "dist"), "--image", str(self.image),
                                "--work", str(self.folder / "work")]), \
                patch.object(build, "fetched", lambda url, sha256, work: embed), \
                patch.object(build, "windows_wheels", lambda requirements, folder: [wheel]), \
                patch("builtins.print"):
            build.main()
        self.zip = zipfile.ZipFile(self.folder / "dist" / "hatch-installer-windows.zip")
        self.tar = tarfile.open(self.folder / "dist" / "hatch-installer.tar.gz")
        self.addCleanup(self.zip.close)
        self.addCleanup(self.tar.close)

    def test_both_hold_the_installer_the_firmware_and_no_tests(self):
        in_zip = set(self.zip.namelist())
        in_tar = {name.removeprefix("hatch-installer/") for name in self.tar.getnames()}
        for name in ("flash-hatch.cmd", "flash-hatch.sh", "flasher/server.py", "flasher/startup.py",
                     "flasher/stock_protocol.py", "flasher/improv.py", "flasher/dashboard.html",
                     "flasher/requirements.txt", "flasher/windows/hotspot-flash.ps1", "LICENSE", "START.txt",
                     "release/hatch-rest-2026.12.54.ota.bin"):
            with self.subTest(name=name):
                self.assertIn(name, in_zip)
                self.assertIn(name, in_tar)
        for names in (in_zip, in_tar):
            self.assertFalse([n for n in names if "test_" in n or n.endswith((".pyc", ".cjs")) or "__pycache__" in n])
        self.assertEqual(self.zip.read("release/hatch-rest-2026.12.54.ota.bin"), self.image.read_bytes())

    def test_every_module_the_installer_imports_is_inside(self):
        import ast
        inside = {Path(n).stem for n in self.zip.namelist() if n.startswith("flasher/") and n.count("/") == 1 and n.endswith(".py")}
        local = {p.stem for p in HERE.glob("*.py")}
        for name in sorted(inside):
            tree = ast.parse(self.zip.read(f"flasher/{name}.py"))
            wanted = {a.name.split(".")[0] for node in ast.walk(tree) if isinstance(node, ast.Import) for a in node.names}
            wanted |= {node.module.split(".")[0] for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) and node.module}
            self.assertLessEqual(wanted & local, inside, name)

    def test_the_windows_one_has_its_own_python_that_finds_the_installer(self):
        names = self.zip.namelist()
        self.assertIn("python/python.exe", names)
        self.assertIn("python/Lib/site-packages/bleak/__init__.py", names)
        paths = self.zip.read(f"python/python{build.TAG}._pth").decode().split("\r\n")
        self.assertEqual(paths, [f"python{build.TAG}.zip", ".", "Lib\\site-packages", "..\\flasher", ""])
        self.assertFalse([n for n in self.tar.getnames() if "/python/" in n])
        # Windows' Extract All makes the folder: no folder of its own inside, so the launcher is at the top.
        self.assertFalse([n for n in names if n.startswith("hatch-installer/")])

    def test_line_ends_and_the_right_to_run(self):
        self.assertNotIn(b"\n", self.zip.read("flash-hatch.cmd").replace(b"\r\n", b""))
        script = self.tar.getmember("hatch-installer/flash-hatch.sh")
        self.assertEqual(script.mode & 0o111, 0o111)
        self.assertNotIn(b"\r", self.tar.extractfile(script).read())

    def test_a_file_that_is_no_firmware_is_refused(self):
        bad = self.folder / "hatch-rest-bad.ota.bin"
        bad.write_bytes(b"not firmware")
        with patch("sys.argv", ["build_installer.py", "--out", str(self.folder / "dist2"), "--image", str(bad)]), \
                self.assertRaises(SystemExit) as stop:
            build.main()
        self.assertIn("hatch-rest-bad.ota.bin", str(stop.exception))
        self.assertFalse((self.folder / "dist2" / "hatch-installer.tar.gz").exists())

    def test_a_download_that_is_not_the_one_named_is_refused(self):
        work = self.folder / "work2"
        work.mkdir()
        (work / "python-embed.zip").write_bytes(b"something else")
        with patch.object(build.urllib.request, "urlopen", side_effect=AssertionError("kept file read first")), \
                self.assertRaises((SystemExit, AssertionError)):
            build.fetched("https://example.invalid/python-embed.zip", "0" * 64, work)


class Wheels(unittest.TestCase):
    def test_only_what_windows_needs_is_asked_for_and_what_that_needs_in_turn(self):
        try:
            import packaging   # noqa: F401
        except ImportError:
            self.skipTest("the packaging module is not installed here")
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        requirements = folder / "requirements.txt"
        requirements.write_text("bleak>=1.0,<3\n")
        needs = {"bleak": ["dbus-fast (>=1.83.0) ; platform_system == \"Linux\"",
                           "pyobjc-core (>=10.3) ; platform_system == \"Darwin\"",
                           "typing-extensions (>=4.7.0) ; python_version < \"3.12\"",
                           "winrt-runtime (>=3.1) ; platform_system == \"Windows\"",
                           "winrt-Windows.Foundation (>=3.1) ; platform_system == \"Windows\""],
                 "winrt-runtime": ["typing-extensions>=4.12 ; extra == 'docs'"],
                 "winrt-Windows.Foundation": ["winrt-runtime<5,>=4.0.0", "winrt-Windows.Foundation.Collections>=4"],
                 "winrt-Windows.Foundation.Collections": []}
        asked = []

        def pip(command, **kw):
            name = command[-1].split("<")[0].split(">")[0].split("=")[0]
            asked.append(command[-1])
            self.assertIn("win_amd64", command)
            self.assertIn("--no-deps", command)
            target = Path(command[command.index("-d") + 1])
            meta = "Name: x\n" + "".join(f"Requires-Dist: {line}\n" for line in needs[name]) + "\nRequires-Dist: not-a-header\n"
            (target / f"{name.replace('-', '_').replace('.', '_').lower()}-1-py3-none-any.whl").write_bytes(
                archive({"x-1.dist-info/METADATA": meta}))
            return subprocess.CompletedProcess(command, 0, "", "")
        with patch.object(build.subprocess, "run", pip):
            wheels = build.windows_wheels(requirements, folder / "wheels")
        self.assertEqual(sorted(a.split("<")[0].split(">")[0] for a in asked),
                         ["bleak", "winrt-Windows.Foundation", "winrt-Windows.Foundation.Collections", "winrt-runtime"])
        self.assertEqual(len(wheels), 4)


class Launchers(unittest.TestCase):
    def test_the_windows_launcher_jumps_to_no_label(self):
        # The file has Unix line ends in the repository, and cmd.exe can miss a label in such a file.
        code = [line.strip().lower() for line in (ROOT / "flash-hatch.cmd").read_text().splitlines()
                if not line.strip().lower().startswith(("rem ", "echo "))]
        self.assertFalse([line for line in code if line.startswith(("goto", ":", "call :"))])

    def test_both_start_the_installer_with_nothing_it_can_find_for_itself(self):
        for name in ("flash-hatch.cmd", "flash-hatch.sh"):
            text = (ROOT / name).read_text()
            with self.subTest(name=name):
                self.assertIn("server.py", text)
                self.assertIn("--advertise", text)                 # only for an address given by hand
                for word in ("--esphome", "curl", "ipconfig", "Get-NetIPConfiguration", "hostname -I", "8000"):
                    self.assertNotIn(word, text)

    def test_the_windows_launcher_uses_the_python_inside_before_any_other(self):
        text = (ROOT / "flash-hatch.cmd").read_text()
        self.assertLess(text.index(r'set "PY=%HERE%python\python.exe"'), text.index("venv"))

    def test_the_windows_launcher_reads_its_own_folder_once_and_before_it_changes_folder(self):
        # Started as "some folder\flash-hatch.cmd" (quoted, not a full path), cmd.exe works %~dp0 out again after a
        # cd, against the new folder: the launcher then looked for its files in a folder that is not there and
        # said "started from inside the ZIP". Seen on GitHub's Windows machine 2026-12-13.
        text = (ROOT / "flash-hatch.cmd").read_text()
        self.assertEqual(text.count("%~dp0"), 1)
        self.assertLess(text.index('set "HERE=%~dp0"'), text.index("cd /d"))

    def test_the_shell_launcher_parses_and_passes_an_address_on(self):
        sh = shutil.which("sh")
        if not sh:
            self.skipTest("no sh here")
        self.assertEqual(subprocess.run([sh, "-n", str(ROOT / "flash-hatch.sh")]).returncode, 0)
        # Its last step, with a stand-in for the environment's Python that prints what it was given.
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (folder / "flasher").mkdir()
        (folder / "flasher" / "server.py").write_text("")
        (folder / ".venv-flasher" / "bin").mkdir(parents=True)
        fake = folder / ".venv-flasher" / "bin" / "python"
        fake.write_text('#!/bin/sh\nprintf "%s\\n" "$*"\n')
        fake.chmod(0o755)
        shutil.copy(ROOT / "flash-hatch.sh", folder / "flash-hatch.sh")
        for given, passed in (([], "-u flasher/server.py"), (["192.168.1.20"], "-u flasher/server.py --advertise 192.168.1.20"),
                              (["--no-browser"], "-u flasher/server.py --no-browser")):
            with self.subTest(given=given):
                done = subprocess.run([sh, str(folder / "flash-hatch.sh"), *given], capture_output=True, text=True)
                self.assertEqual(done.stdout.strip().splitlines()[-1], passed)


if __name__ == "__main__":
    unittest.main()
