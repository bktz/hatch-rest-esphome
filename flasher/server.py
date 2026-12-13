#!/usr/bin/env python3
"""Local stock BLE flasher. No scan or device command happens at startup."""
import argparse
import asyncio
import hashlib
import http.server
import ipaddress
import json
from pathlib import Path
import re
import secrets
import socket
import socketserver
import struct
import sys
import threading
import time
from urllib.parse import parse_qs, unquote, urlsplit

import webbrowser

# Beside this file, wherever Python was started from (an embedded Python does not add the script's folder itself).
sys.path.insert(0, str(Path(__file__).resolve().parent))

import improv
import startup

from stock_protocol import (JsonReplies, MAX_IMAGE_BYTES, NOTIFY, SERVICE, SLOT_BYTES, UART_NOTIFY, UART_WRITE,
                            WRITE, json_packets, read_device_info, requested_firmware)

ACK_TIMEOUT = 15
WIFI_SCAN_TIMEOUT = 60  # a stock Rest (RIOT 7.1.345) takes ~25 s: 4-5 s scan, then ~130 x 16-byte notifications
WIFI_STATUS_TIMEOUT = 10

FLASH_OBSERVE_SECONDS = 180
# The firmware URL's life. It is one deadline, moved by what happens on it:
FIRMWARE_URL_SECONDS = 300      # from the request to the unit until its first fetch
FIRMWARE_IDLE_SECONDS = 60      # after the last byte moved, or after an interrupted fetch (time for a retry)
FIRMWARE_DONE_SECONDS = 30      # after a complete download (a unit that fetches twice), then the URL is gone
# After the last byte the Hatch checks the image and restarts, and leaves Bluetooth for good. The install counts as
# done this long after the download ended; leaving Bluetooth is given at most BLE_LEAVE_SECONDS (on Windows,
# disconnecting from a unit that has already gone can hang).
INSTALL_SETTLE_SECONDS = 20
# A Hatch on stock 7.1.645 or newer answers OK and then drops the request while its light is on or a routine of its
# own is due: with no fetch by then, the request is sent once more over the same Bluetooth connection.
ASK_AGAIN_SECONDS = 75
SCAN_SECONDS = 15               # the longest a scan listens
SCAN_SETTLE_SECONDS = 3         # after the first Hatch is heard: time for a second one to show
HATCH_COMPANY = 0x0434          # the manufacturer id in a stock Hatch's advertisement
BLE_LEAVE_SECONDS = 10
# Step 6: looking for the Hatch on the home Wi-Fi once it is set up.
FIND_INTERVAL_SECONDS = 3
FIND_HTTP_TIMEOUT = 3
SETUP_NAME = re.compile(r"hatch-[0-9a-f]{6}")
IMAGE_SIZE_ERROR = (f"Image must be between 1 and {MAX_IMAGE_BYTES} bytes: a firmware slot on a Hatch holds "
                    f"{SLOT_BYTES} bytes (3 MB) and 64 KB of it is kept free")


def selected_protocol(info, body):
    override = body.get("protocol")
    if override is not None and override not in ("wsup", "state_rf"):
        raise ValueError("Choose WSUP or legacy state.rF")
    protocol = override or info["protocol"]
    if protocol not in ("wsup", "state_rf"):
        raise ValueError(info.get("reason") or "Unknown firmware: explicitly choose an update protocol")
    return protocol


def update_request(protocol, url, payload):
    if protocol == "wsup":
        return "WSUP " + url
    if protocol == "state_rf":
        # ESP app descriptor magic and version field, not a fabricated stock version.
        if payload[32:36] != struct.pack("<I", 0xABCD5432):
            raise ValueError("Application descriptor missing")
        version = payload[48:80].split(b"\0", 1)[0].decode("ascii")
        return requested_firmware(version, url)
    raise ValueError("Unsupported stock firmware; no update request sent")


def validate_credentials(body):
    # Conservative supported subset from stock analysis, not universal Wi-Fi limits.
    for field, limit in (("ssid", 31), ("password", 63)):
        value = body.get(field)
        if not isinstance(value, str) or not value or "\0" in value:
            raise ValueError(f"{field} must be nonempty text without NUL")
        try:
            length = len(value.encode("utf-8"))
        except UnicodeError:
            raise ValueError(f"{field} must be valid UTF-8") from None
        if length > limit:
            raise ValueError(f"{field} exceeds conservative supported {limit}-byte limit")


class WifiError(ValueError):
    """Only fixed, credential-free messages may use this exception."""


class WifiSession:
    def __init__(self, client, dashboard):
        self.client, self.dashboard = client, dashboard
        self.json_queue, self.uart_queue = asyncio.Queue(), asyncio.Queue()
        self.reader = JsonReplies()
        self.networks_received = asyncio.Event()

    async def subscribe(self):
        for uuid in (WRITE, NOTIFY, UART_WRITE, UART_NOTIFY):
            if self.client.services.get_characteristic(uuid) is None:
                raise WifiError("Selected device lacks Wi-Fi setup characteristics; nothing sent")
        await self.client.start_notify(NOTIFY, self.json_notify)
        await self.client.start_notify(UART_NOTIFY, self.uart_notify)

    def json_notify(self, _handle, data):
        try:
            reply = self.reader.feed(data)
            if reply is None:
                return
            self.dashboard.wifi_reply(reply)
            if isinstance(reply.get("wifiNetworks"), list):
                self.networks_received.set()
            if "result" in reply:
                self.json_queue.put_nowait(reply)
        except ValueError:
            self.json_queue.put_nowait({"result": "INVALID"})

    def uart_notify(self, _handle, data):
        # UART responses are unframed. Do not expose them in logs/status.
        self.uart_queue.put_nowait(bytes(data).strip(b"\0\r\n "))

    async def command(self, command, uart=False):
        queue = self.uart_queue if uart else self.json_queue
        while not queue.empty():
            queue.get_nowait()
        if uart:
            await self.client.write_gatt_char(UART_WRITE, command.encode("utf-8"), response=True)
        else:
            mtu = getattr(self.client, "mtu_size", 23)
            for packet in json_packets(command, mtu):
                await self.client.write_gatt_char(WRITE, packet, response=True)
        deadline = asyncio.get_running_loop().time() + ACK_TIMEOUT
        while True:
            try:
                reply = await asyncio.wait_for(queue.get(), max(0, deadline - asyncio.get_running_loop().time()))
            except asyncio.TimeoutError:
                raise WifiError("Wi-Fi command acknowledgement timed out") from None
            if uart:
                if reply != b"OK":
                    raise WifiError("Wi-Fi UART command was not accepted")
                return
            # Some revisions may echo the command. Never accept a mismatched echo.
            if "command" in reply and reply["command"] != command:
                continue
            if reply.get("result") != "OK":
                raise WifiError("Wi-Fi command was not accepted")
            return

def validate_application(payload):
    """Validate ESP32 app framing, app descriptor, checksum and optional SHA."""
    if len(payload) < 32 or payload[0] != 0xE9:
        raise ValueError("Expected an ESP32 application-only image")
    segments = payload[1]
    if not 1 <= segments <= 16 or struct.unpack_from("<H", payload, 12)[0] != 0:
        raise ValueError("Expected an ESP32 application image")
    offset, checksum = 24, 0xEF
    for index in range(segments):
        if offset + 8 > len(payload):
            raise ValueError("Truncated segment header")
        _, length = struct.unpack_from("<II", payload, offset)
        offset += 8
        if offset + length > len(payload):
            raise ValueError("Truncated application segment")
        data = payload[offset:offset+length]
        if index == 0 and (len(data) < 4 or struct.unpack_from("<I", data)[0] != 0xABCD5432):
            raise ValueError("Missing application descriptor; bootloader/factory images are not accepted")
        for byte in data:
            checksum ^= byte
        offset += length
    checksum_offset = offset | 15
    if checksum_offset >= len(payload) or payload[checksum_offset] != checksum:
        raise ValueError("Invalid application checksum")
    end = checksum_offset + 1
    if payload[23] == 1:
        if payload[end:end+32] != hashlib.sha256(payload[:end]).digest():
            raise ValueError("Invalid application SHA256")
        end += 32
    elif payload[23] != 0:
        raise ValueError("Invalid appended-hash flag")
    if end != len(payload):
        raise ValueError("Trailing flash data/signature: use an unsigned application-only OTA image")


BLUETOOTH_CHECK_SECONDS = 2.5   # how long the Bluetooth check keeps a scanner running
BLUETOOTH_CHECK_TIMEOUT = 10    # a check that has not finished by then reports a problem
READING = "Reading its model and firmware"
RESTART_HINT = "Choose this computer's address on your Wi-Fi under Advanced."


def _bluetooth_settings():
    if sys.platform.startswith("win"):
        return "Windows Settings, Bluetooth"
    if sys.platform == "darwin":
        return "System Settings, Bluetooth"
    return "the system's Bluetooth settings"


def bluetooth_problem(exc):
    """Plain words for why a Bluetooth scanner would not start."""
    if isinstance(exc, ImportError):
        return "Bluetooth support (bleak) is not installed: install flasher/requirements.txt."
    if isinstance(exc, asyncio.TimeoutError):
        return "Bluetooth did not answer: check it is on in " + _bluetooth_settings() + ", then check again."
    reason = getattr(getattr(exc, "reason", None), "name", None)   # bleak 2: BleakBluetoothNotAvailableReason
    text = str(exc).lower()
    if reason in ("NO_BLUETOOTH", "NO_BLE_CENTRAL_ROLE") or (reason is None and "adapter" in text and (
            "no " in text or "not found" in text or "not available" in text)):
        return "No Bluetooth adapter found."
    if reason == "POWERED_OFF" or (reason is None and ("powered off" in text or "turned off" in text or "is off" in text)):
        return "Bluetooth is off: turn it on in " + _bluetooth_settings() + "."
    if reason in ("DENIED_BY_USER", "DENIED_BY_SYSTEM"):
        return "Bluetooth use is not allowed for this program: allow it in " + _bluetooth_settings() + "."
    return "Bluetooth did not start: " + (str(exc) or exc.__class__.__name__)[:200]


async def bluetooth_probe(seconds=None):
    """Start and stop a scanner: proves an adapter is there and on. Contacts no device."""
    from bleak import BleakScanner
    scanner = BleakScanner()
    await scanner.start()
    try:
        await asyncio.sleep(BLUETOOTH_CHECK_SECONDS if seconds is None else seconds)
    finally:
        await scanner.stop()


def address_check(advertise, port, listening=False):
    """Is the advertised address one of this computer's own, and can the firmware port be opened on it?"""
    address = ipaddress.ip_address(advertise)
    if address.is_loopback or address.is_link_local or address.is_unspecified:
        return dict(state="problem", address=advertise,
                    text=f"{advertise} cannot be reached by the Hatch. {RESTART_HINT}")
    if listening:   # the firmware listener is open on it right now
        return dict(state="ok", address=advertise, text="")
    def can_bind(port_number):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
                if not sys.platform.startswith("win"):
                    probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)   # as the listener does
                probe.bind((advertise, port_number))
            return True
        except OSError:
            return False
    if not can_bind(0):
        return dict(state="problem", address=advertise,
                    text=f"{advertise} is not an address of this computer. {RESTART_HINT}")
    if not can_bind(port):
        return dict(state="problem", address=advertise,
                    text=f"Port {port} on {advertise} is in use by another program: close it, "
                         "or start the installer again.")
    return dict(state="ok", address=advertise, text="")


class ble_session:
    """`async with BleakClient(...)`, except that leaving never hangs: a Hatch that restarted on its new firmware is
    gone from Bluetooth, and disconnecting from it can wait a long time (Windows). Leaving is best effort."""
    def __init__(self, client):
        self.client = client

    async def __aenter__(self):
        return await self.client.__aenter__()

    async def __aexit__(self, *exc):
        try:
            await asyncio.wait_for(self.client.__aexit__(*exc), BLE_LEAVE_SECONDS)
        except (Exception, asyncio.TimeoutError):   # timed out, or the unit had already gone
            pass
        return False


def resolve_host(host):
    """IPv4 addresses for a name, by the system's own resolver (which on Windows, macOS and most Linux systems also
    answers .local names)."""
    try:
        found = socket.getaddrinfo(host, 80, socket.AF_INET, socket.SOCK_STREAM)
    except (OSError, UnicodeError):
        return []
    return list(dict.fromkeys(entry[4][0] for entry in found))


def fetch_state(address, host):
    """The Hatch's /api/state, asked at `address` under the name `host` (the Hatch answers only to its own name or its
    address). None when there is no JSON answer."""
    import http.client
    connection = http.client.HTTPConnection(address, 80, timeout=FIND_HTTP_TIMEOUT)
    try:
        connection.request("GET", "/api/state", headers={"Host": host, "Accept": "application/json"})
        response = connection.getresponse()
        if response.status != 200:
            return None
        data = json.loads(response.read(65536))
        return data if isinstance(data, dict) else None
    except (OSError, ValueError, http.client.HTTPException):
        return None
    finally:
        connection.close()


def home_address(text):
    """An address a Hatch on a home network can have: private IPv4, not loopback, link-local or this computer's."""
    try:
        address = ipaddress.IPv4Address(text)
    except (ValueError, TypeError):
        return False
    return address.is_private and not (address.is_loopback or address.is_link_local or address.is_unspecified)


def hatch_on_wifi(name, state, address):
    """What step 6 shows when `state` (the answer from `address`) is this Hatch, on the home Wi-Fi, running this
    firmware; otherwise None. `name` is its set-up name, hatch-<last six digits of its Wi-Fi address>."""
    if not isinstance(state, dict) or not isinstance(state.get("fw"), str) or not isinstance(state.get("name"), str):
        return None
    if state.get("setup") is True:      # answered over its own set-up Wi-Fi: not on the home network yet
        return None
    if not state["name"].lower().replace("-", " ").endswith(" " + name[len("hatch-"):]):
        return None                     # another Hatch, or something else that answers at this name
    wifi = state.get("wifi") if isinstance(state.get("wifi"), dict) else {}
    ip = wifi.get("ip") if home_address(wifi.get("ip")) else address
    label = state.get("label") if isinstance(state.get("label"), str) else ""
    return dict(name=name, address=ip, fw=state["fw"][:40], label=label[:64],
                url=f"http://{name}.local/", ip_url=f"http://{ip}/")


def find_hatch(name):
    """Look for a set-up Hatch on the home network by its name: name.local, then the name as the router knows it."""
    for host in (name + ".local", name, name + ".lan"):
        for address in resolve_host(host):
            if not home_address(address):
                continue
            found = hatch_on_wifi(name, fetch_state(address, host), address)
            if found:
                return found
    return None


class Dashboard:
    def __init__(self, images, advertise, port, wifi_credentials=None):
        # (ssid, password) for the automatic post-install Wi-Fi step. Never put in status, events or errors.
        self._wifi_credentials = wifi_credentials
        self.download_ended = None
        self.download_done_at = None   # time.monotonic() of the last complete download
        self.downloads = 0      # firmware fetches in flight
        self.lan = None         # LanListener, when the firmware is fetched from an address other than loopback
        self.improv = dict(address=None, state=None, joined=False, urls=[])
        self.lookup = dict(name=None, running=False, looks=0, ended=None, hatch=None)   # step 6 (find())
        self.payloads = {k: Path(v).read_bytes() for k,v in images.items()}
        self.images = {k: {"filename":str(images[k]), "bytes":len(v), "sha256":hashlib.sha256(v).hexdigest()} for k,v in self.payloads.items()}
        self.advertise, self.port = advertise, port
        self.addresses = [advertise]   # this computer's addresses, for the choice under Advanced
        self.image_note = ""           # why no firmware is loaded, when none is
        self.lock = threading.RLock()
        self.busy = False
        self.devices = []
        self.events = []
        self.operation = "Ready"
        self.error = None
        self.transfer = {"sent":0,"total":0}
        self.lease = None
        self.device_info = None
        # The last install, for the page's progress: stage, the Hatch's answer, the time fetch, the outcome.
        self.install = None
        self.wifi = dict(address=None, networks=[], status=None, reason=None, reasonCode=None,
                         credentials_accepted=False, connectivity_verified=False)
        # What the flasher checks for itself on step 1: Bluetooth, and the address the Hatch fetches from.
        self.checks = dict(running=False, bluetooth=dict(state="unchecked", text="", earlier=False),
                           address=dict(state="unchecked", address=advertise, text=""))
        self._bluetooth_idle = threading.Event()
        self._bluetooth_idle.set()
    def event(self, message):
        with self.lock:
            self.events.append({"time":time.strftime("%H:%M:%S"),"message":message})
            self.events = self.events[-100:]
    def status(self):
        with self.lock:
            return dict(firmware_image_safety=1, busy=self.busy,devices=list(self.devices),events=list(self.events),
                        operation=self.operation,error=self.error,transfer=dict(self.transfer),images=self.images,
                        advertise=self.advertise,port=self.port, device_info=self.device_info,
                        addresses=list(self.addresses), image_note=self.image_note,
                        install=dict(self.install) if self.install else None,
                        auto_wifi=self._wifi_credentials is not None,
                        improv={**self.improv, "urls":list(self.improv["urls"])},
                        wifi={**self.wifi, "networks":list(self.wifi["networks"])},
                        checks={"running": self.checks["running"], "bluetooth": dict(self.checks["bluetooth"]),
                                "address": dict(self.checks["address"])})

    def find(self, name):
        """Step 6: is the Hatch called `name` on the home Wi-Fi yet? Answers at once with what is known, and starts
        another look in the background when none runs and the last ended FIND_INTERVAL_SECONDS ago."""
        if not isinstance(name, str) or not SETUP_NAME.fullmatch(name):
            raise ValueError("Give the Hatch's name: hatch- and six hex digits")
        with self.lock:
            if self.lookup["name"] != name:
                self.lookup = dict(name=name, running=False, looks=0, ended=None, hatch=None)
            record = self.lookup
            start = (record["hatch"] is None and not record["running"] and
                     (record["ended"] is None or time.monotonic() - record["ended"] >= FIND_INTERVAL_SECONDS))
            if start:
                record["running"] = True
            answer = dict(name=name, state="found" if record["hatch"] else "looking", looks=record["looks"],
                          hatch=dict(record["hatch"]) if record["hatch"] else None)
        if start:
            self._start_lookup(record)
        return answer

    def _start_lookup(self, record):
        threading.Thread(target=self._lookup, args=(record,), daemon=True).start()

    def _lookup(self, record):
        try:
            found = find_hatch(record["name"])
        except Exception:   # a resolver or socket surprise is one look that found nothing
            found = None
        with self.lock:
            record.update(running=False, looks=record["looks"] + 1, ended=time.monotonic(),
                          hatch=found or record["hatch"])
        if found:
            self.event(f"{found['name']} is on the home Wi-Fi at {found['address']} (firmware {found['fw']})")

    def run_checks(self):
        """Check Bluetooth and the advertised address, in the background. Not while a scan, install or check runs:
        Bluetooth then keeps its earlier result."""
        with self.lock:
            if self.checks["running"]:
                return
            in_use = self.busy or self.lease_live()
            listening = bool(self.lan and self.lan.server)
            if in_use:
                self.checks["bluetooth"] = {**self.checks["bluetooth"], "earlier": True}
            else:
                self.checks["running"] = True
                self._bluetooth_idle.clear()
        # While an install runs, the port is the flasher's own: only an open listener says anything then.
        address = address_check(self.advertise, self.port, listening) if listening or not in_use else None
        with self.lock:
            if address:
                self.checks["address"] = address
        if in_use:
            return

        def worker():
            try:
                asyncio.run(asyncio.wait_for(bluetooth_probe(), BLUETOOTH_CHECK_TIMEOUT))
                result = dict(state="ok", text="", earlier=False)
            except (Exception, asyncio.CancelledError) as exc:
                result = dict(state="problem", text=bluetooth_problem(exc), earlier=False)
            with self.lock:
                self.checks["bluetooth"] = result
                self.checks["running"] = False
                self._bluetooth_idle.set()
        threading.Thread(target=worker, daemon=True).start()
    def set_address(self, address):
        """Fetch from another of this computer's addresses (a second network card, a hotspot)."""
        if not isinstance(address, str) or not startup.usable(address):
            raise ValueError("Give an IPv4 address of this computer on the Hatch's network")
        with self.lock:
            if self.busy or self.lease_live():
                raise ValueError("An operation is already running")
            result = address_check(address, self.port)
            if result["state"] != "ok":
                raise ValueError(result["text"])
            self.advertise = address
            if address not in self.addresses:
                self.addresses.append(address)
            self.lan = LanListener(self, address, self.port)
            self.checks["address"] = result
        self.event(f"The Hatch fetches from {address}:{self.port}")
        return self.status()

    def load_esphome(self, payload, filename=None):
        with self.lock:
            if self.busy:
                raise ValueError("An operation is already running")
            if self.lease and time.monotonic() <= self.lease[2]:
                raise ValueError("A firmware download URL is still active; wait for it to expire")
            if not 0 < len(payload) <= MAX_IMAGE_BYTES:
                raise ValueError(IMAGE_SIZE_ERROR)
            if filename is not None:
                filename = filename.replace("\\", "/").rsplit("/", 1)[-1]
                if not filename or len(filename) > 255 or any(ord(c) < 32 for c in filename):
                    raise ValueError("Invalid image filename")
            validate_application(payload)
            self.image_note = ""
            self.payloads["esphome"] = payload
            self.images = {**self.images, "esphome": {
                "bytes": len(payload), "sha256": hashlib.sha256(payload).hexdigest(),
                **({"filename": filename} if filename else {})}}
            # A previous download URL must never serve a newly loaded image.
            self.lease = None
            return self.status()

    def lease_live(self):
        with self.lock:
            return bool(self.lease) and time.monotonic() <= self.lease[2]

    def _lease_deadline(self, token, seconds, extend_only=False):
        with self.lock:
            if self.lease and self.lease[0] == token:
                deadline = time.monotonic() + seconds
                self.lease = (token, self.lease[1], max(deadline, self.lease[2]) if extend_only else deadline)

    def download_started(self):
        """The (token, payload) to send for a live firmware URL; the caller owes one download_finished()."""
        with self.lock:
            if not self.lease_live():
                return None
            self.downloads += 1
            self._install_update(stage="downloading")
            return self.lease[0], self.payloads[self.lease[1]]

    def download_progress(self, token, sent):
        # Bytes moving keep the URL alive: a slow download must not lose it part-way.
        with self.lock:
            self.transfer["sent"] = sent
            self._lease_deadline(token, FIRMWARE_IDLE_SECONDS, extend_only=True)

    def download_finished(self, token, complete):
        with self.lock:
            self.downloads -= 1
            if complete:
                self.download_ended = "complete"
                self.download_done_at = time.monotonic()
                self._install_update(stage="downloaded")
                self._lease_deadline(token, FIRMWARE_DONE_SECONDS)
            elif self.download_ended != "complete":
                self.download_ended = "interrupted"
                if self.downloads == 0:
                    # Not the end: the unit may fetch again. The URL stays for that long and no longer.
                    self._lease_deadline(token, FIRMWARE_IDLE_SECONDS)
        self.event("The Hatch downloaded the whole firmware" if complete else
                   "The download broke off; waiting for the Hatch to fetch it again")

    def _install_update(self, **fields):
        with self.lock:
            if self.install is not None:
                self.install = {**self.install, **fields}

    def check_advertise_address(self):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
                probe.bind((self.advertise, 0))
        except OSError:
            raise ValueError(
                f"{self.advertise} is not an address of this computer any more. {RESTART_HINT} "
                "No update request sent.") from None

    def start(self, action, body):
        body = dict(body)
        with self.lock:
            if self.busy:
                raise ValueError("An operation is already running")
            if action not in ("scan", "probe", "flash", "wifi_scan", "wifi_configure"):
                raise ValueError("Invalid operation")
            if action != "scan":
                if body.get("confirm") is not True:
                    raise ValueError("Explicit target confirmation required")
                if not any(d["address"] == body.get("address") and d["wsup_service"] for d in self.devices):
                    raise ValueError("Select a scanned device advertising the stock BLE control service")
            if action == "flash" and body.get("image") not in self.payloads:
                raise ValueError("Explicit available image confirmation required")
            if action == "flash":
                if not self.device_info or self.device_info["address"] != body.get("address"):
                    raise ValueError("Probe the selected device before flashing")
                route = selected_protocol(self.device_info, body)
                if body.get("image_sha256") != self.images[body["image"]]["sha256"]:
                    raise ValueError("Image changed or hash not confirmed; review the image and confirm again")
                self.check_advertise_address()
            if action in ("scan", "probe"):
                self.device_info = None
            if action == "flash":
                self.install = dict(address=body["address"], image=body["image"], route=route, stage="connecting",
                                    answer=None, time=None, cloud=False, outcome=None, error=None,
                                    asked=0, switched=False)
            if action == "wifi_configure":
                validate_credentials(body)
            if action.startswith("wifi_"):
                self.wifi = dict(address=body["address"], networks=[], status=None, reason=None, reasonCode=None,
                                 credentials_accepted=False, connectivity_verified=False)
            self.busy, self.error = True, None
            self.operation = "Scanning" if action == "scan" else "Connecting to selected device"
        def worker():
            try:
                # A Bluetooth check started just before holds the adapter for a few seconds.
                self._bluetooth_idle.wait(BLUETOOTH_CHECK_TIMEOUT + 2)
                method = getattr(self, action)
                asyncio.run(method() if action == "scan" else method(body))
            except (Exception, asyncio.CancelledError) as exc:
                # A cancelled BLE connect raises CancelledError (BaseException); report it instead of a silent empty result.
                # BLE/backend exception text can contain transmitted credentials.
                message = (str(exc) if isinstance(exc, WifiError) else
                           "Wi-Fi operation failed; no flash was started") if action.startswith("wifi_") else (
                           str(exc) or f"{action} failed: {exc.__class__.__name__}")
                with self.lock:
                    self.error = message
                    self.operation = "Failed"
                    if action == "flash" and self.install and self.install["outcome"] is None:
                        self.install = {**self.install, "outcome": "failed", "error": message}
                self.event(message)
            finally:
                body.pop("password", None)
                with self.lock:
                    self.busy = False
        threading.Thread(target=worker, daemon=True).start()

    def wifi_reply(self, reply):
        # Keep only display-safe fields, never raw responses or command echoes.
        with self.lock:
            networks = reply.get("wifiNetworks")
            if isinstance(networks, list):
                self.wifi["networks"] = [
                    {"ssid": n if isinstance(n, str) else n["ssid"]}
                    for n in networks[:200]
                    if isinstance(n, str) or (isinstance(n, dict) and isinstance(n.get("ssid"), str))]
            status = reply.get("wifiStatus")
            if isinstance(status, dict):
                value = status.get("status")
                if value in ("WIFI_READY", "SCAN_DONE", "STA_START", "STA_STOP", "STA_CONNECTED",
                             "STA_DISCONNECTED", "STA_AUTHMODE_CHANGE", "STA_GOT_IP", "STA_LOST_IP",
                             "NO_INTERNET", "UNKNOWN"):
                    self.wifi["status"] = value
                reason = status.get("reason")
                if reason in ("ZERO", "UNSPECIFIED", "AUTH_EXPIRE", "AUTH_LEAVE", "ASSOC_EXPIRE",
                              "ASSOC_TOOMANY", "NOT_AUTHED", "NOT_ASSOCED", "ASSOC_LEAVE",
                              "ASSOC_NOT_AUTHED", "DISASSOC_PWRCAP_BAD", "DISASSOC_SUPCHAN_BAD",
                              "IE_INVALID", "MIC_FAILURE", "GROUP_KEY_UPDATE_TIMEOUT",
                              "IE_IN_4WAY_DIFFERS", "GROUP_CIPHER_INVALID", "PAIRWISE_CIPHER_INVALID",
                              "AKMP_INVALID", "UNSUPP_RSN_IE_VERSION", "INVALID_RSN_IE_CAP",
                              "CIPHER_SUITE_REJECTED", "BEACON_TIMEOUT", "NO_AP_FOUND", "AUTH_FAIL",
                              "ASSOC_FAIL", "HANDSHAKE_TIMEOUT", "UNKNOWN"):
                    self.wifi["reason"] = reason
                code = status.get("reasonCode")
                if isinstance(code, int) and not isinstance(code, bool):
                    self.wifi["reasonCode"] = code

    async def wifi_scan(self, body):
        await self._wifi_operation(body, configure=False)

    async def wifi_configure(self, body):
        validate_credentials(body)
        await self._wifi_operation(body, configure=True)

    async def _wifi_operation(self, body, configure):
        from bleak import BleakClient
        async with BleakClient(body["address"], timeout=20) as client:
            if client.services.get_service(SERVICE) is None:
                raise WifiError("Selected device lacks the setup service; nothing sent")
            session = WifiSession(client, self)
            await session.subscribe()
            if configure:
                self.event("Sending Wi-Fi credentials to the explicitly selected device")
                await session.command("WSIW", uart=True)
                await session.command("WSS" + body["ssid"])
                await asyncio.sleep(0.5)
                await session.command("WSs" + body["password"])
                with self.lock:
                    self.wifi["credentials_accepted"] = True
                    self.operation = "The Hatch took the Wi-Fi details; watching it join"
                await asyncio.sleep(WIFI_STATUS_TIMEOUT)
                message = "The Hatch took the Wi-Fi details"
            else:
                self.event("Requesting Wi-Fi networks from selected device")
                await session.command("WGS", uart=True)
                try:
                    await asyncio.wait_for(session.networks_received.wait(), WIFI_SCAN_TIMEOUT)
                except asyncio.TimeoutError:
                    raise WifiError("The Hatch sent no Wi-Fi list in time; move it closer and try again") from None
                message = "Wi-Fi list received"
        with self.lock:
            self.operation = message
        self.event(message)

    async def probe(self, body):
        from bleak import BleakClient
        async with BleakClient(body["address"], timeout=20) as client:
            with self.lock:
                self.operation = READING   # connected: the page shows the second stage
            info = await read_device_info(client, body["address"])
        with self.lock:
            self.device_info = info
            self.operation = "Read the Hatch"
        self.event(f"{info['model']}, stock firmware {info['firmware']}, hardware {info['hardware']}: {info['verdict']}")

    async def scan(self):
        """Listen for Hatches: until one is heard and a moment more, SCAN_SECONDS at the longest. Then look at
        each (read only), and read the model and firmware of a Hatch that is the only one."""
        from bleak import BleakClient, BleakScanner
        heard = {}
        first = None
        def on_heard(device, ad):
            nonlocal first
            name = ad.local_name or device.name or ""
            service = SERVICE in [s.lower() for s in (ad.service_uuids or [])]
            before = heard.get(device.address)
            if not (before or service or name.startswith(("RIOT", "Hatch"))
                    or HATCH_COMPANY in (getattr(ad, "manufacturer_data", None) or {})):
                return
            heard[device.address] = dict(
                address=device.address, name=name or (before["name"] if before else "Unnamed"), rssi=ad.rssi,
                wsup_service=service or bool(before and before["wsup_service"]), reached=None)
            if first is None:
                first = time.monotonic()
        self.event("Looking for Hatches")
        scanner = BleakScanner(detection_callback=on_heard)
        await scanner.start()
        try:
            started = time.monotonic()
            while time.monotonic() - started < SCAN_SECONDS and (
                    first is None or time.monotonic() - first < SCAN_SETTLE_SECONDS):
                await asyncio.sleep(0.25)
        finally:
            await scanner.stop()
        devices = list(heard.values())
        # A Hatch leaves its own service out of what it advertises: each one heard is asked for it, read only.
        only = len(devices) == 1
        info = None
        for device in devices:
            if device["wsup_service"] and not only:
                continue
            try:
                async with BleakClient(device["address"], timeout=10) as client:
                    device["reached"] = True
                    device["wsup_service"] = client.services.get_service(SERVICE) is not None
                    if only and device["wsup_service"]:
                        with self.lock:
                            self.operation = READING
                        info = await read_device_info(client, device["address"])
            except Exception as exc:
                device["reached"] = device["reached"] or False
                self.event(f"Could not inspect {device['name']}: {exc}")
        devices.sort(key=lambda d:(not d["wsup_service"],-d["rssi"]))
        with self.lock:
            self.devices = devices
            self.device_info = info
            self.operation = "Scan finished"
        self.event(f"Found {len(devices)} Hatch(es)")
        if info:
            self.event(f"{info['model']}, stock firmware {info['firmware']}, hardware {info['hardware']}: {info['verdict']}")
    def flash_reply(self, reply):
        """Display selected diagnostic fields only; never raw JSON or command echoes."""
        fields = {}
        result = reply.get("result")
        if isinstance(result, str):
            fields["result"] = result if result in ("OK", "ERROR", "FAIL", "E01", "E11") else "UNRECOGNIZED"
        if isinstance(reply.get("wifiStatus"), dict):
            # Reuse the provisioning allowlists, then report only newly supplied fields.
            with self.lock:
                previous = self.wifi
                self.wifi = {**previous, "status": None, "reason": None, "reasonCode": None}
                self.wifi_reply({"wifiStatus": reply["wifiStatus"]})
                safe = {k: self.wifi[k] for k in ("status", "reason", "reasonCode") if self.wifi[k] is not None}
                self.wifi = {**previous, **safe}
            if safe:
                fields["wifiStatus"] = safe
        iot = reply.get("iotStatus")
        if isinstance(iot, dict):
            safe = {}
            if iot.get("status") in (
                "TIME_FETCH_START", "TIME_FETCH_PASS", "TIME_FETCH_FAIL", "CERTS_GOT_CERTS", "CERTS_FAIL",
                "SHADOW_INIT_PASS", "SHADOW_INIT_FAIL", "SHADOW_CONNECT_PASS", "SHADOW_CONNECT_FAIL",
                "SHADOW_RECONNECT_SET_PASS", "SHADOW_RECONNECT_SET_FAIL", "SHADOW_DELTA_REGISTER_PASS",
                "SHADOW_DELTA_REGISTER_FAIL", "SHADOW_RECONNECTING", "SHADOW_RECONNECTED",
                "SHADOW_DISCONNECTED", "SHADOW_UPDATE", "SHADOW_GOT_DELTA", "UNKNOWN"
            ):
                safe["status"] = iot["status"]
            if isinstance(iot.get("isFail"), bool):
                safe["isFail"] = iot["isFail"]
            if type(iot.get("reason")) is int and 0 <= iot["reason"] <= 0xffffffffffffffff:
                safe["reason"] = iot["reason"]
            if safe:
                fields["iotStatus"] = safe
        updates = {}
        if "result" in fields:
            updates["answer"] = fields["result"]
        status = fields.get("iotStatus", {}).get("status")
        if status in ("TIME_FETCH_PASS", "TIME_FETCH_FAIL"):
            updates["time"] = status == "TIME_FETCH_PASS"
        if status in ("SHADOW_CONNECT_PASS", "SHADOW_RECONNECTED"):
            updates["cloud"] = True
        if updates:
            self._install_update(**updates)
        self.event("BLE diagnostic: " + json.dumps(fields, sort_keys=True) if fields else
                   "BLE JSON reply received; no recognized diagnostic fields")

    async def flash(self, body):
        self.check_advertise_address()
        from bleak import BleakClient
        address, image = body["address"], body["image"]
        token = secrets.token_urlsafe(12)
        async with ble_session(BleakClient(address, timeout=20)) as client:
            if client.services.get_service(SERVICE) is None:
                raise ValueError("Selected device does not expose the stock BLE control service; nothing sent")
            info = await read_device_info(client, address)
            with self.lock:
                previous = self.device_info
                self.device_info = info
            identity = ("address", "model", "firmware", "hardware")
            if previous is None or any(info[k] != previous.get(k) for k in identity):
                raise ValueError("Device identity/version changed; review the probe and confirm again")
            protocol = selected_protocol(info, body)
            routes = [protocol]            # the routes asked, the one in use last
            other = "state_rf" if protocol == "wsup" else "wsup"
            switch = asyncio.Event()       # the Hatch does not know the first route's request (E01)
            rejected = asyncio.Event()
            rejection = None
            payload = self.payloads[image]
            replies = JsonReplies()
            def notify(_handle, data):
                try:
                    reply = replies.feed(data)
                except ValueError:
                    self.event("BLE JSON reply could not be decoded; raw content omitted")
                    return
                if reply is not None:
                    self.flash_reply(reply)
                    result = reply.get("result")
                    if isinstance(result, str) and result != "OK":
                        nonlocal rejection
                        if result == "E01" and len(routes) == 1:
                            switch.set()   # nothing was started: the other route is asked, once
                            return
                        code = result if re.fullmatch(r"E[0-9]{2}|ERROR|FAIL", result) else "unrecognized result"
                        rejection = f"{routes[-1]} update request rejected: {code}."
                        rejected.set()
            await client.start_notify(NOTIFY, notify)
            self.check_advertise_address()
            with self.lock:
                self.lease = (token, image, time.monotonic()+FIRMWARE_URL_SECONDS)
                self.transfer = {"sent":0,"total":len(payload)}
                self.download_ended = None
            if self.lan:
                try:
                    self.lan.open()
                except ValueError:
                    with self.lock:
                        self.lease = None
                    raise
            url = f"http://{self.advertise}:{self.port}/fw/{token}.bin"
            mtu = getattr(client, "mtu_size", 23)
            asked = 0
            async def ask(route):
                nonlocal asked
                packets = json_packets(update_request(route, url, payload), mtu)
                self.event(f"Asking {address} to install the {image} image (route {route}): "
                           f"MTU {mtu}, {len(packets)} packet(s)")
                for packet in packets:
                    await client.write_gatt_char(WRITE, packet, response=True)
                asked += 1
                self._install_update(asked=asked)
            await ask(protocol)
            asked_at = time.monotonic()
            self._install_update(stage="sent")
            with self.lock:
                self.operation = "Install request sent; waiting for the Hatch"
            # Listen for its answer until it refuses, has the whole firmware (it then restarts and leaves Bluetooth),
            # the URL has lapsed, or FLASH_OBSERVE_SECONDS have passed.
            for _ in range(FLASH_OBSERVE_SECONDS):
                with self.lock:
                    over = self.download_ended == "complete" or not self.lease_live()
                    fetched = self.downloads > 0 or self.download_ended is not None
                if rejected.is_set() or over:
                    break
                if switch.is_set() and len(routes) == 1:
                    routes.append(other)
                    self.event(f"The Hatch does not know route {protocol} (E01): asking by route {other}")
                    self._install_update(route=other, answer=None, switched=True)
                    try:
                        await ask(other)
                    except ValueError as exc:   # this image cannot be asked for that way
                        rejection = f"{protocol} update request rejected: E01. Route {other}: {exc}."
                        self._install_update(answer="E01")
                        break
                    asked_at = time.monotonic()
                elif (routes[-1] == "wsup" and asked == len(routes) and not fetched
                        and time.monotonic() - asked_at >= ASK_AGAIN_SECONDS):
                    try:
                        await ask("wsup")
                        self.event("No download yet: asked once more")
                    except Exception as exc:    # the Hatch has left Bluetooth: the first request still stands
                        asked += 1
                        self.event(f"Could not ask once more: {exc.__class__.__name__}")
                await asyncio.sleep(1)
            if rejection:
                with self.lock:
                    self.lease = None
                self._install_update(outcome="refused", error=rejection)
                raise ValueError(rejection)
        # The device's HTTP download can outlast the BLE observation window. The URL's deadline decides: bytes
        # moving push it out, an interrupted fetch leaves time for another, a complete one ends the wait.
        while True:
            with self.lock:
                complete = self.download_ended == "complete"
                live = self.lease_live()
                if live and not complete:
                    self.operation = ("The Hatch is downloading the firmware" if self.downloads else
                                      "Waiting for the Hatch to fetch the firmware")
            if complete or not live:
                break
            await asyncio.sleep(1)
        if complete:
            # The Hatch checks the image, then restarts into its new firmware. Give it that moment before saying so.
            with self.lock:
                self.operation = "Downloaded; the Hatch is restarting"
                done_at = self.download_done_at if self.download_done_at is not None else time.monotonic()
            remaining = INSTALL_SETTLE_SECONDS - (time.monotonic() - done_at)
            if remaining > 0:
                await asyncio.sleep(remaining)
        with self.lock:
            if not complete:
                self.lease = None
            self.operation = "Installed; the Hatch is restarting" if complete else "Download not completed"
            if self.install is not None:
                self.install = {**self.install, "outcome": "installed" if complete else "not_fetched"}
        self.event(self.operation)
        if complete and self._wifi_credentials is not None:
            await self.auto_wifi(address)

    async def auto_wifi(self, address):
        """After an install, give the same unit (same Bluetooth address) Wi-Fi over Improv."""
        ssid, password = self._wifi_credentials
        with self.lock:
            self.improv = dict(address=address, state=None, joined=False, urls=[])
        def log(message):
            with self.lock:
                self.operation = message
            self.event(message)
        def on_state(state):
            with self.lock:
                self.improv["state"] = state
        try:
            urls = await improv.provision(address, ssid, password, log, on_state=on_state)
        except improv.NotOffered as exc:
            log(str(exc))
            return
        except improv.ImprovError as exc:
            raise ValueError(f"Automatic Wi-Fi setup failed: {exc}") from None
        except Exception as exc:
            # Bluetooth stack text never carries the credentials, but keep it short.
            raise ValueError(f"Automatic Wi-Fi setup failed: {exc.__class__.__name__}") from None
        with self.lock:
            self.improv.update(joined=True, urls=[u for u in urls if u.startswith(("http://", "https://"))][:4])

class Handler(http.server.BaseHTTPRequestHandler):
    """The dashboard and its API, for a browser on this computer; also the firmware URL."""
    def local(self):
        return ipaddress.ip_address(self.client_address[0]).is_loopback
    def own_host(self):
        # A page from elsewhere that points its own name at 127.0.0.1 arrives with that name as Host.
        return self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"
    def reply(self, status, data, content_type="application/json"):
        raw = json.dumps(data).encode() if content_type == "application/json" else data
        self.send_response(status)
        self.send_header("Content-Type",content_type)
        self.send_header("Content-Length",str(len(raw)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.end_headers()
        self.wfile.write(raw)
    def send_firmware(self):
        app = self.server.app
        with app.lock:
            started = app.download_started() if app.lease and self.path.startswith(f"/fw/{app.lease[0]}.bin") else None
        if not started:
            return self.reply(404,{"error":"No active firmware URL"})
        token, payload = started
        complete = False
        try:
            # A fetch that stops taking bytes must end, or it would hold its thread for good.
            self.connection.settimeout(FIRMWARE_IDLE_SECONDS)
            self.send_response(200)
            self.send_header("Content-Type","application/octet-stream")
            self.send_header("Content-Length",str(len(payload)))
            self.end_headers()
            app.event("The Hatch is fetching the firmware")
            for start in range(0,len(payload),16384):
                chunk = payload[start:start+16384]
                self.wfile.write(chunk)
                self.wfile.flush()
                app.download_progress(token, start+len(chunk))
            complete = True
        except OSError:   # reset, closed or stalled connection
            pass
        finally:
            app.download_finished(token, complete)
    def do_GET(self):
        app = self.server.app
        if self.path.startswith("/fw/"):
            return self.send_firmware()
        if not self.local():
            return self.reply(403,{"error":"Dashboard is localhost-only"})
        if not self.own_host():
            if self.path == "/" and self.headers.get("Host") == f"localhost:{self.server.server_port}":
                self.send_response(307)
                self.send_header("Location", f"http://127.0.0.1:{self.server.server_port}/")
                self.send_header("Content-Length", "0")
                return self.end_headers()
            return self.reply(403,{"error":f"Open http://127.0.0.1:{self.server.server_port}/"})
        path, _, query = self.path.partition("?")
        if self.path == "/api/status":
            return self.reply(200,app.status())
        if path == "/api/find":
            # It makes this computer look on the network: only for the page itself, never for another site's page
            # that sends a request here blind.
            origin = self.headers.get("Origin")
            if (origin is not None and origin != f"http://{self.headers.get('Host')}") or \
                    self.headers.get("Sec-Fetch-Site", "same-origin") not in ("same-origin", "none"):
                return self.reply(403, {"error": "Use the local dashboard"})
            try:
                return self.reply(200, app.find(parse_qs(query).get("name", [""])[0]))
            except ValueError as exc:
                return self.reply(400, {"error": str(exc)})
        if self.path == "/":
            return self.reply(200,Path(__file__).with_name("dashboard.html").read_bytes(),"text/html; charset=utf-8")
        self.reply(404,{"error":"Not found"})
    def do_POST(self):
        origin = urlsplit(self.headers.get("Origin", ""))
        if not self.local() or not self.own_host() or origin.netloc != self.headers.get("Host") or origin.scheme != "http":
            return self.reply(403,{"error":"Use the local dashboard"})
        try:
            length = int(self.headers.get("Content-Length",0))
            if self.path == "/api/image/esphome":
                if self.headers.get_content_type() != "application/octet-stream" or self.headers.get("Transfer-Encoding"):
                    raise ValueError("Send a raw application/octet-stream image with Content-Length")
                if not 0 < length <= MAX_IMAGE_BYTES:
                    raise ValueError(IMAGE_SIZE_ERROR)
                payload = self.rfile.read(length)
                if len(payload) != length:
                    raise ValueError("Truncated image upload")
                filename = self.headers.get("X-Image-Filename")
                return self.reply(200, self.server.app.load_esphome(
                    payload, unquote(filename) if filename is not None else None))
            if not 0 < length <= 4096:
                raise ValueError("Invalid request size")
            body = json.loads(self.rfile.read(length))
            if self.path == "/api/checks":
                self.server.app.run_checks()
                return self.reply(202,{"ok":True})
            if self.path == "/api/address":
                if not isinstance(body, dict):
                    raise ValueError("Invalid operation")
                return self.reply(200, self.server.app.set_address(body.get("address")))
            action = {"/api/scan":"scan", "/api/flash":"flash",
                      "/api/probe":"probe", "/api/wifi_scan":"wifi_scan", "/api/wifi_configure":"wifi_configure"}.get(self.path)
            if not action or not isinstance(body,dict):
                raise ValueError("Invalid operation")
            self.server.app.start(action,body)
            self.reply(202,{"ok":True})
        except (ValueError,TypeError) as exc:
            self.reply(400,{"error":str(exc)})
    def log_message(self,*args):
        pass

class FirmwareHandler(Handler):
    """The listener on the advertised address: the firmware URL and nothing else."""
    def do_GET(self):
        if self.path.startswith("/fw/"):
            return self.send_firmware()
        self.reply(403,{"error":"Dashboard is localhost-only"})
    def do_POST(self):
        self.reply(403,{"error":"Use the local dashboard"})


class Listener(http.server.ThreadingHTTPServer):
    """An HTTP listener that asks no name service when it opens. The standard one looks up a name for its own
    address, which nothing here uses and which can take half a minute on a computer whose own name is slow to
    look up: at the start, and again in the middle of an install when the firmware address opens."""
    def server_bind(self):
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]


class LanListener:
    """Listens on the advertised address only while a firmware URL is live, then closes again."""
    def __init__(self, app, address, port):
        self.app, self.address, self.port = app, address, port
        self.lock = threading.Lock()
        self.server = None

    def open(self):
        with self.lock:
            if self.server:
                return
            try:
                server = Listener((self.address, self.port), FirmwareHandler)
            except OSError:
                raise ValueError(
                    f"Cannot listen on {self.address}:{self.port}. {RESTART_HINT} No update request sent.") from None
            server.daemon_threads = True
            server.app = self.app
            self.server = server
        threading.Thread(target=server.serve_forever, daemon=True).start()
        threading.Thread(target=self._close_when_done, args=(server,), daemon=True).start()

    def _close_when_done(self, server):
        while True:
            with self.lock:
                if not self.app.lease_live():
                    server.shutdown()
                    server.server_close()
                    self.server = None
                    return
            time.sleep(1)


ROOT = Path(__file__).resolve().parent.parent
RELEASE = ROOT / "release"


def self_check(server):
    """For a bundle's own test: Bluetooth support loads, the page and the status answer. Touches no radio."""
    import importlib
    import urllib.request
    import bleak   # noqa: F401
    # The part of the Bluetooth library for this system, with everything it loads (on Windows: the WinRT packages).
    importlib.import_module("bleak.backends." + ("winrt" if sys.platform.startswith("win") else
                                                 "corebluetooth" if sys.platform == "darwin" else "bluezdbus") + ".scanner")
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}"
    with urllib.request.urlopen(base + "/api/status", timeout=10) as response:
        status = json.loads(response.read())
    with urllib.request.urlopen(base + "/", timeout=10) as response:
        page = response.read()
    server.shutdown()
    if b"Hatch installer" not in page or status.get("firmware_image_safety") != 1:
        raise SystemExit("self-check: the page or the status is not as expected")
    from importlib import metadata
    print(f"self-check ok: Python {sys.version.split()[0]}, bleak {metadata.version('bleak')}, "
          f"firmware {'loaded' if status['images'].get('esphome') else 'none'}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--esphome",type=Path,
                        help="The application image to install. Left out: the newest hatch-release-*.ota.bin in "
                             "release/, else the published firmware, fetched from GitHub and kept in release/")
    parser.add_argument("--stock",type=Path,help="Optional archived stock application; not recovery from ESPHome")
    parser.add_argument("--advertise",
                        help="This computer's IPv4 address on the network the Hatch is on. Left out: found by itself")
    parser.add_argument("--port",type=int,help="Left out: the first free one from 8000")
    parser.add_argument("--no-fetch",action="store_true",help="Do not fetch the published firmware")
    parser.add_argument("--no-browser",action="store_true",help="Do not open the page in a browser")
    parser.add_argument("--self-check",action="store_true",help=argparse.SUPPRESS)
    parser.add_argument("--wifi-secrets",type=Path,
                        help="Local ESPHome secrets.yaml (wifi_ssid, wifi_password): after a completed install, "
                             "give the same unit this Wi-Fi over Bluetooth. Only for an image with Improv "
                             "(the original Rest firmware); the release image has its own set-up network.")
    args = parser.parse_args()
    wifi_credentials = None
    if args.wifi_secrets:
        try:
            wifi_credentials = improv.read_secrets(args.wifi_secrets)
        except (OSError, improv.ImprovError) as exc:
            parser.error(f"--wifi-secrets: {exc}")
    addresses = startup.own_addresses()
    if args.advertise:
        try:
            advertise = ipaddress.IPv4Address(args.advertise)
        except ValueError:
            parser.error(f"--advertise: {args.advertise!r} is not an IPv4 address (example: 192.168.1.20)")
        if advertise.is_unspecified or advertise.is_multicast:
            parser.error("--advertise: give this computer's own address on the network the Hatch is on")
        addresses = [str(advertise)] + [a for a in addresses if a != str(advertise)]
    else:
        # None found: the page's first step says so and takes an address under Advanced.
        advertise = ipaddress.IPv4Address(addresses[0] if addresses else "127.0.0.1")
    images, image_note = {}, ""
    if args.esphome:
        images["esphome"] = args.esphome
    else:
        def not_asked(*_):
            raise startup.FetchError("not fetched (--no-fetch)")
        print("Looking for the firmware...", flush=True)
        choice = startup.choose_image(RELEASE, get=not_asked if args.no_fetch else startup.fetch,
                                      check=validate_application)
        if choice["path"]:
            images["esphome"] = choice["path"]
            print({"own": "Firmware: your own image {name}",
                   "published": "Firmware: the published {note} ({name})",
                   "kept": "Firmware: {name}, kept from before (no look for a newer one: {note})",
                   }[choice["source"]].format(name=choice["path"].name, note=choice["note"]), flush=True)
        else:
            image_note = ("The firmware could not be fetched (" + choice["note"] + "). Check the internet connection "
                          "and start the installer again, or load a file under Advanced.")
            print(image_note, flush=True)
    if args.stock:
        images["stock"] = args.stock
    for path in images.values():
        try:
            payload = path.read_bytes()
            if not 0 < len(payload) <= MAX_IMAGE_BYTES:
                raise ValueError(f"{len(payload)} bytes. {IMAGE_SIZE_ERROR}")
            validate_application(payload)
        except (OSError, ValueError) as exc:
            parser.error(f"{path.name}: {exc}")
    port = args.port if args.port is not None else startup.free_port()
    if port is None:
        parser.error("ports 8000 to 8009 are all in use on this computer: close another copy of the installer")
    # The dashboard listens on loopback only. The advertised address is opened for the firmware URL alone, and
    # only while an install is under way.
    try:
        server = Listener(("127.0.0.1",port),Handler)
    except OSError as exc:
        parser.error(f"cannot listen on 127.0.0.1:{port}: {exc.strerror or exc}")
    server.app = Dashboard(images,str(advertise),port,wifi_credentials)
    server.app.addresses = addresses or [str(advertise)]
    server.app.image_note = image_note
    if not advertise.is_loopback:
        server.app.lan = LanListener(server.app, str(advertise), port)
    if args.self_check:
        return self_check(server)
    page = f"http://127.0.0.1:{port}/"
    print(f"The installer's page: {page}", flush=True)
    print(f"The Hatch fetches the firmware from {advertise}:{port}, only during an install", flush=True)
    if wifi_credentials:
        print(f"After a completed install, the unit will be given Wi-Fi network {wifi_credentials[0]!r} over Bluetooth",flush=True)
    if not args.no_browser:
        threading.Timer(0.5, lambda: webbrowser.open(page)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nThe installer stopped.", flush=True)

if __name__ == "__main__":
    main()
