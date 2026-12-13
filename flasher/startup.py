"""What the flasher finds for itself at its start: this computer's address, the firmware, a free port.

Nothing here touches Bluetooth or a Hatch.
"""
import base64
import hashlib
import ipaddress
import json
from pathlib import Path
import re
import socket
import threading
import ssl
import subprocess
import urllib.error
import urllib.request

# Where the project publishes its firmware: the signed manifest and, beside it, the image it names.
PUBLISHED = "https://raw.githubusercontent.com/redi2001/hatch-rest-esphome/firmware/"
MANIFEST_BYTES = 65536
IMAGE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,120}\.bin")
OWN_BUILD = "hatch-release-*.ota.bin"   # an image someone built or was handed: it goes before the published one
KEPT = "hatch-rest*.ota.bin"            # the published image, kept from an earlier start or shipped with the bundle
PORTS = range(8000, 8010)


# ---------- this computer's address ----------
def usable(text):
    """An IPv4 address a Hatch on the home network could fetch from."""
    try:
        address = ipaddress.IPv4Address(text)
    except ValueError:
        return False
    return not (address.is_loopback or address.is_link_local or address.is_unspecified or address.is_multicast)


def route_address():
    """The address this computer would send from on its way out. No packet leaves: UDP only names the interface."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("192.0.2.1", 9))   # TEST-NET-1, never a real host
            return probe.getsockname()[0]
    except OSError:
        return None


NAME_LOOKUP_SECONDS = 1.5


def named_addresses(limit=NAME_LOOKUP_SECONDS):
    """Every IPv4 address the system gives for this computer's own name, as far as it says so within `limit`
    seconds. A system can take half a minute over its own name (a Mac that asks the network for its .local name:
    35 s, measured): the start does not wait for that, the way out's address is enough to begin with."""
    found = []
    def look():
        try:
            found.extend(item[4][0] for item in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET))
        except (OSError, UnicodeError):
            pass
    asking = threading.Thread(target=look, daemon=True)
    asking.start()
    asking.join(limit)
    return list(found)


def own_addresses(route=route_address, named=named_addresses):
    """This computer's addresses, the likeliest first: home-network ranges before anything else (a VPN's address
    is where the way out leads, and a Hatch cannot reach it), the way out's own before the others."""
    found = []
    for address in [route()] + list(named()):
        if address and usable(address) and address not in found:
            found.append(address)
    home = [a for a in found if ipaddress.IPv4Address(a).is_private]
    return home + [a for a in found if a not in home]


def free_port(ports=PORTS, host="127.0.0.1"):
    """The first of the ports nothing listens on here, or None."""
    for port in ports:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
                probe.bind((host, port))
            return port
        except OSError:
            continue
    return None


# ---------- the firmware ----------
class FetchError(Exception):
    pass


def fetch(url, limit, timeout=30):
    """The bytes at an https address, no more than `limit`. Where this Python has no certificates of its own
    (python.org's build on a Mac until its "Install Certificates" has run) the system's curl fetches instead."""
    try:
        with urllib.request.urlopen(url, timeout=timeout, context=ssl.create_default_context()) as response:
            data = response.read(limit + 1)
    except urllib.error.HTTPError as exc:
        raise FetchError(f"HTTP {exc.code}") from None
    except (urllib.error.URLError, ssl.SSLError) as exc:
        reason = getattr(exc, "reason", exc)
        if not isinstance(reason, ssl.SSLError):
            raise FetchError(str(reason) or reason.__class__.__name__) from None
        try:
            done = subprocess.run(["curl", "-fsSL", "--max-time", str(timeout), "--max-filesize", str(limit), url],
                                  capture_output=True, timeout=timeout + 5)
        except (OSError, subprocess.SubprocessError):
            raise FetchError("this Python has no certificates and curl is not here") from None
        if done.returncode != 0:
            raise FetchError(f"curl ended with {done.returncode}")
        data = done.stdout
    except (OSError, ValueError) as exc:
        raise FetchError(str(exc) or exc.__class__.__name__) from None
    if len(data) > limit:
        raise FetchError("more bytes than expected")
    return data


def statement(manifest_bytes):
    """What the published manifest's signed statement names: version, path, sha256, size."""
    try:
        manifest = json.loads(manifest_bytes)
        lines = base64.b64decode(manifest["signed"], validate=True).decode("utf-8").splitlines()
        fields = dict(line.split("=", 1) for line in lines[1:] if "=" in line)
        named = dict(version=fields["version"], path=fields["path"], sha256=fields["sha256"].lower(),
                     size=int(fields["size"]))
    except (ValueError, KeyError, TypeError, UnicodeError):
        raise FetchError("the published manifest could not be read") from None
    if not IMAGE_NAME.fullmatch(named["path"]) or not re.fullmatch(r"[0-9a-f]{64}", named["sha256"]) or named["size"] <= 0:
        raise FetchError("the published manifest names no usable image")
    return named


def newest(folder, pattern):
    files = sorted(Path(folder).glob(pattern), key=lambda p: p.stat().st_mtime, reverse=True) if Path(folder).is_dir() else []
    return files[0] if files else None


def choose_image(folder, get=fetch, check=None, limit=0x300000):
    """The firmware to install, as dict(path, source, note): an image of one's own in `folder`, else the published
    one (fetched once and kept there), else the newest kept one when the internet does not answer.

    `check(payload)` raises ValueError for bytes that are no application image. path is None when there is none;
    the note then says why.
    """
    folder = Path(folder)
    own = newest(folder, OWN_BUILD)
    if own:
        return dict(path=own, source="own", note="")
    try:
        wanted = statement(get(PUBLISHED + "manifest.json", MANIFEST_BYTES))
        kept = folder / wanted["path"]
        if kept.is_file() and hashlib.sha256(kept.read_bytes()).hexdigest() == wanted["sha256"]:
            return dict(path=kept, source="published", note=wanted["version"])
        payload = get(PUBLISHED + wanted["path"], min(limit, wanted["size"]))
        if len(payload) != wanted["size"] or hashlib.sha256(payload).hexdigest() != wanted["sha256"]:
            raise FetchError("the download is not the image the manifest names")
        if check:
            try:
                check(payload)
            except ValueError as exc:
                raise FetchError(str(exc)) from None
        folder.mkdir(parents=True, exist_ok=True)
        part = kept.with_name(kept.name + ".part")
        part.write_bytes(payload)
        part.replace(kept)
        return dict(path=kept, source="published", note=wanted["version"])
    except (FetchError, OSError) as exc:
        reason = str(exc) or exc.__class__.__name__
    kept = newest(folder, KEPT)
    if kept:
        return dict(path=kept, source="kept", note=reason)
    return dict(path=None, source=None, note=reason)
