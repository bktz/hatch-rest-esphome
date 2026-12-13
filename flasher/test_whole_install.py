"""A whole install through the installer as it is started for real (its own process, its own address, its own
ports), asked what the page asks, with a stand-in for the two things a test machine lacks: a Bluetooth radio with
a stock Hatch in range, and that Hatch on the Wi-Fi afterwards.

The stand-in does what stock does: it advertises its maker's id and (a moment later) its name but not its
service, answers a request with OK or E01, fetches the address it was given with `&mac=…&hw=…` added, wants a
plain 200 with a Content-Length, and is gone from Bluetooth once it has the image. No real Hatch is touched.

Also the stand-in by itself, for a browser to drive (the timings of a real Hatch unless STAND_IN_QUICK=1):
  STAND_IN_SCENARIO=plain|e01|lamp|refused|not_pairing|two [STAND_IN_LOG=file] python test_whole_install.py serve <port> <image>
"""
import asyncio
import hashlib
import http.client
import json
import os
from pathlib import Path
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
from urllib.parse import urlsplit

import server
import startup
from stock_protocol import JsonReplies, NOTIFY, SERVICE, WRITE

SCENARIO = os.environ.get("STAND_IN_SCENARIO", "plain")
QUICK = os.environ.get("STAND_IN_QUICK") == "1"
BLE = "A0:A3:B3:16:E5:36"            # the stand-in's Bluetooth address; its Wi-Fi address ends 16:E5:34
NAME = "hatch-16e534"
world = dict(requests=[], left_at=None)


def note(**fields):
    if os.environ.get("STAND_IN_LOG"):
        with open(os.environ["STAND_IN_LOG"], "a") as log:
            log.write(json.dumps(dict(t=round(time.time(), 2), **fields)) + "\n")


class Heard:
    def __init__(self, address, name):
        self.address, self.name = address, name


class Advertised:
    def __init__(self, name, company, rssi):
        self.local_name, self.rssi = name, rssi
        self.service_uuids = []                       # a stock Hatch leaves its service out
        self.manufacturer_data = {company: b"\x01"}


class BleakScanner:
    def __init__(self, detection_callback=None, **_):
        self.callback, self.task = detection_callback, None

    async def start(self):
        if self.callback:
            self.task = asyncio.ensure_future(self.tell())

    async def tell(self):
        await asyncio.sleep(0.5)
        self.callback(Heard("5C:11:22:33:44:55", "Living room TV"), Advertised("Living room TV", 0x004C, -40))
        await asyncio.sleep(0.7)
        self.callback(Heard(BLE, None), Advertised(None, server.HATCH_COMPANY, -58))       # the id first, no name
        if SCENARIO == "two":
            self.callback(Heard("A0:A3:B3:2A:5F:4E", None), Advertised("RIOT 2A5F4E", server.HATCH_COMPANY, -71))
        await asyncio.sleep(0.6)
        self.callback(Heard(BLE, "RIOT Plus16E536"), Advertised("RIOT Plus16E536", server.HATCH_COMPANY, -57))

    async def stop(self):
        if self.task:
            self.task.cancel()


def fetch(url):
    """The stand-in's download, as stock does it: one GET of the address with its own two fields added."""
    parts = urlsplit(url)
    result = dict(host=parts.hostname, port=parts.port)
    try:
        connection = http.client.HTTPConnection(parts.hostname, parts.port, timeout=20)
        connection.request("GET", parts.path + "&mac=a0a3b316e534&hw=8.0.2",
                           headers={"User-Agent": "ESP32 HTTP Client/1.0"})
        response = connection.getresponse()
        result.update(status=response.status, length=response.getheader("Content-Length"))
        digest, got = hashlib.sha256(), 0
        while True:
            chunk = response.read(32768)
            if not chunk:
                break
            digest.update(chunk)
            got += len(chunk)
            if not QUICK:
                time.sleep(0.12)                     # a Hatch takes its time: the page's progress has something to show
        result.update(bytes=got, sha256=digest.hexdigest())
        if response.status == 200 and str(got) == result["length"]:
            world["left_at"] = time.monotonic()       # it has the image: it restarts and is gone from Bluetooth
    except Exception as exc:
        result.update(error=f"{exc.__class__.__name__}: {exc}")
    note(what="fetch", **result)


class BleakClient:
    mtu_size = 185

    def __init__(self, address, timeout=10, **_):
        self.address, self.reader, self.callbacks = address, JsonReplies(), {}
        self.services = types.SimpleNamespace(get_service=lambda uuid: object() if uuid == SERVICE else None)

    async def __aenter__(self):
        await asyncio.sleep(0.4)
        if SCENARIO == "not_pairing" or world["left_at"] is not None:
            raise OSError(f"Device with address {self.address} was not found")
        return self

    async def __aexit__(self, *exc):
        return False

    async def read_gatt_char(self, uuid):
        await asyncio.sleep(0.15)
        if self.address != BLE:
            return {"2a24": b"RIOT", "2a26": b"7.1.650", "2a27": b"7.0.0"}[uuid[4:8]]
        return {"2a24": b"RIOT Plus", "2a26": b"7.1.650", "2a27": b"8.0.2"}[uuid[4:8]]

    async def start_notify(self, uuid, callback):
        self.callbacks[uuid] = callback

    async def write_gatt_char(self, uuid, packet, response=True):
        if world["left_at"] is not None:
            raise OSError("not connected")
        if uuid != WRITE:
            raise OSError(f"no such characteristic: {uuid}")
        request = self.reader.feed(packet)
        if request is None:
            return
        route = "wsup" if str(request.get("command", "")).startswith("WSUP ") else \
            "state_rf" if "rF" in request.get("state", {}) else "other"
        url = request["command"][5:] if route == "wsup" else request.get("state", {}).get("rF", {}).get("u")
        number = len(world["requests"]) + 1
        world["requests"].append(route)
        answer, takes = "OK", True
        if SCENARIO == "refused" or (SCENARIO == "e01" and route == "wsup"):
            answer, takes = "E01", False
        if SCENARIO == "lamp" and number == 1:
            takes = False                            # the lamp is on: stock says OK and drops the request
        note(what="request", number=number, route=route, answer=answer, takes=takes)
        raw = json.dumps({"result": answer}).encode()
        asyncio.get_running_loop().call_later(0.3, self.callbacks[NOTIFY], None,
                                              (0x80000000).to_bytes(4, "little") + raw)
        if takes:
            threading.Timer(0.5 if QUICK else 4.0, fetch, args=(url,)).start()


def resolve_host(host):
    """The stand-in is on the Wi-Fi a moment after it left Bluetooth, and answers to name.local only."""
    joined = world["left_at"] is not None and time.monotonic() - world["left_at"] >= (1 if QUICK else 8)
    return ["192.168.1.50"] if joined and host == NAME + ".local" else []


def fetch_state(address, host):
    return {"fw": "2026.12.60", "name": NAME, "label": "", "setup": False, "wifi": {"ip": address}}


def serve(port, image):
    sys.modules["bleak"] = types.SimpleNamespace(BleakScanner=BleakScanner, BleakClient=BleakClient)
    server.resolve_host, server.fetch_state = resolve_host, fetch_state
    if QUICK:
        server.INSTALL_SETTLE_SECONDS, server.BLUETOOTH_CHECK_SECONDS, server.FIRMWARE_DONE_SECONDS = 1, 0.3, 2
        server.SCAN_SETTLE_SECONDS = 1
    note(what="start", scenario=SCENARIO)
    sys.argv = ["server.py", "--no-browser", "--no-fetch", "--port", port, "--esphome", image]
    server.main()


# ---------- the tests ----------
def firmware(version=b"2026.12.60", size=300_000):
    """An application image the installer takes: a descriptor with a version name, a checksum, its hash."""
    header = bytearray(24)
    header[0:2] = bytes([0xE9, 1])
    header[23] = 1
    data = struct.pack("<I", 0xABCD5432) + bytes(12) + version.ljust(32, b"\0") + bytes(i * 7 % 251 for i in range(size))
    image = header + struct.pack("<II", 0x3F400020, len(data)) + data
    checksum = 0xEF
    for byte in data:
        checksum ^= byte
    image += bytes((len(image) | 15) - len(image)) + bytes([checksum])
    return bytes(image + hashlib.sha256(image).digest())


class WholeInstall(unittest.TestCase):
    def start(self, scenario):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.image = firmware()
        (folder / "hatch-release-test.ota.bin").write_bytes(self.image)
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            self.port = probe.getsockname()[1]
        self.log = folder / "stand-in.jsonl"
        env = dict(os.environ, STAND_IN_SCENARIO=scenario, STAND_IN_QUICK="1", STAND_IN_LOG=str(self.log),
                   PYTHONUNBUFFERED="1")
        process = subprocess.Popen([sys.executable, __file__, "serve", str(self.port),
                                    str(folder / "hatch-release-test.ota.bin")], env=env, cwd=Path(__file__).parent,
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        def stop():
            process.kill()
            process.communicate()
        self.addCleanup(stop)
        deadline = time.monotonic() + 20
        while True:
            try:
                return self.get("/api/status")
            except OSError:
                if process.poll() is not None or time.monotonic() > deadline:
                    self.fail("the installer did not start: " + (process.communicate()[0] if process.poll() is not None else ""))
                time.sleep(0.1)

    def ask(self, method, path, body=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        headers = {"Host": f"127.0.0.1:{self.port}"}
        if method == "POST":
            headers.update({"Origin": f"http://127.0.0.1:{self.port}", "Content-Type": "application/json"})
        connection.request(method, path, json.dumps(body) if body is not None else None, headers)
        response = connection.getresponse()
        answer = json.loads(response.read())
        connection.close()
        self.assertIn(response.status, (200, 202), answer)
        return answer

    def get(self, path):
        return self.ask("GET", path)

    def until(self, what, done, seconds=40, path="/api/status"):
        deadline = time.monotonic() + seconds
        while True:
            status = self.get(path)
            if done(status):
                return status
            if time.monotonic() > deadline:
                self.fail(f"never: {what}; last: {json.dumps(status)[:1500]}")
            time.sleep(0.2)

    def found(self, scenario):
        """The page's first two steps: the installer's own checks, then one scan."""
        status = self.start(scenario)
        if not startup.usable(status["advertise"]):
            self.skipTest("this machine has no address a Hatch could fetch from")
        self.ask("POST", "/api/checks", {})
        status = self.until("the checks end", lambda s: not s["checks"]["running"]
                            and s["checks"]["bluetooth"]["state"] != "unchecked")
        self.assertEqual((status["checks"]["bluetooth"]["state"], status["checks"]["address"]["state"]), ("ok", "ok"),
                         status["checks"])
        self.ask("POST", "/api/scan", {})
        return self.until("the scan ends", lambda s: not s["busy"] and s["operation"] in ("Scan finished", "Failed"))

    def install(self, status, **more):
        self.ask("POST", "/api/flash", dict(address=BLE, image="esphome", confirm=True,
                                            image_sha256=status["images"]["esphome"]["sha256"], **more))
        return self.until("the install ends", lambda s: s["install"] and s["install"]["outcome"] and not s["busy"])

    def requests(self):
        lines = [json.loads(line) for line in self.log.read_text().splitlines()]
        return [line for line in lines if line["what"] == "request"], [line for line in lines if line["what"] == "fetch"]

    def test_scan_install_and_the_hatch_on_the_wifi(self):
        status = self.found("plain")
        self.assertEqual([d["name"] for d in status["devices"]], ["RIOT Plus16E536"])       # no television
        self.assertEqual((status["device_info"]["model"], status["device_info"]["firmware"],
                          status["device_info"]["verdict"], status["device_info"]["protocol"]),
                         ("RIOT Plus", "7.1.650", "ready", "wsup"))
        status = self.install(status)
        self.assertEqual((status["install"]["outcome"], status["install"]["route"], status["install"]["asked"],
                          status["install"]["switched"], status["error"]), ("installed", "wsup", 1, False, None))
        asked, fetched = self.requests()
        self.assertEqual([r["route"] for r in asked], ["wsup"])
        # It fetched from this computer's own address, got a plain 200 with a length, and every byte of the image.
        self.assertEqual((fetched[0]["host"], fetched[0]["status"], fetched[0]["length"], fetched[0]["sha256"]),
                         (status["advertise"], 200, str(len(self.image)), hashlib.sha256(self.image).hexdigest()))
        self.assertEqual(status["transfer"], {"sent": len(self.image), "total": len(self.image)})
        answer = self.until("the Hatch is found on the Wi-Fi", lambda a: a["state"] == "found", 20,
                            "/api/find?name=" + NAME)
        self.assertEqual((answer["hatch"]["name"], answer["hatch"]["url"]), (NAME, f"http://{NAME}.local/"))
        # The address it fetched from is shut again once the install is over.
        self.until("the firmware address closes", lambda s: self.shut(status["advertise"]), 15)

    def shut(self, address):
        try:
            with socket.create_connection((address, self.port), timeout=1):
                return False
        except OSError:
            return True

    def test_e01_goes_on_by_the_other_route_with_nothing_pressed(self):
        status = self.install(self.found("e01"))
        self.assertEqual((status["install"]["outcome"], status["install"]["route"], status["install"]["switched"]),
                         ("installed", "state_rf", True))
        asked, fetched = self.requests()
        self.assertEqual([(r["route"], r["answer"]) for r in asked], [("wsup", "E01"), ("state_rf", "OK")])
        self.assertEqual(fetched[0]["sha256"], hashlib.sha256(self.image).hexdigest())

    def test_a_hatch_that_takes_neither_request_is_refused_and_the_installer_is_free_again(self):
        status = self.install(self.found("refused"))
        self.assertEqual((status["install"]["outcome"], status["install"]["answer"]), ("refused", "E01"))
        asked, fetched = self.requests()
        self.assertEqual(([r["route"] for r in asked], fetched), (["wsup", "state_rf"], []))
        self.until("the firmware address closes", lambda s: self.shut(status["advertise"]), 10)

    def test_a_hatch_that_is_not_in_pairing_mode_is_listed_and_not_read(self):
        status = self.found("not_pairing")
        self.assertEqual([(d["name"], d["wsup_service"], d["reached"]) for d in status["devices"]],
                         [("RIOT Plus16E536", False, False)])
        self.assertIsNone(status["device_info"])

    def test_two_hatches_are_listed_and_the_one_chosen_is_read(self):
        status = self.found("two")
        self.assertEqual(sorted(d["name"] for d in status["devices"]), ["RIOT 2A5F4E", "RIOT Plus16E536"])
        self.assertIsNone(status["device_info"])
        self.ask("POST", "/api/probe", dict(address=BLE, confirm=True))
        status = self.until("the Hatch is read", lambda s: not s["busy"] and s["device_info"])
        self.assertEqual(status["device_info"]["model"], "RIOT Plus")


if __name__ == "__main__":
    if sys.argv[1:2] == ["serve"]:
        serve(*sys.argv[2:4])
    else:
        unittest.main()
