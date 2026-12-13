"""What the flasher does for itself so nobody has to: its own address, the firmware, a port, the other install
route, one more ask, a scan that ends when the Hatch is heard. No Bluetooth adapter, no device, no internet."""
import asyncio
import base64
import contextlib
import hashlib
import http.client
import http.server
import io
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import threading
import types
import unittest
from unittest.mock import AsyncMock, patch

import server
import startup
from server import Dashboard, Handler
from stock_protocol import JsonReplies, NOTIFY, SERVICE
from test_server import app as application

HERE = Path(__file__).resolve().parent


def manifest(payload, name="hatch-rest-2026.12.54.ota.bin", version="2026.12.54", **changed):
    fields = dict(version=version, path=name, md5=hashlib.md5(payload).hexdigest(),
                  sha256=hashlib.sha256(payload).hexdigest(), size=len(payload), channel="stable")
    fields.update(changed)
    text = "hatch-update 1\n" + "".join(f"{key}={value}\n" for key, value in fields.items())
    return json.dumps({"name": "Hatch", "version": version, "signed": base64.b64encode(text.encode()).decode(),
                       "signature": "AAAA"}).encode()


class Published:
    """Stands in for GitHub: the manifest and the image it names."""
    def __init__(self, payload, **changed):
        self.payload, self.changed, self.asked = payload, changed, []

    def __call__(self, url, limit):
        self.asked.append(url.rsplit("/", 1)[1])
        if url.endswith("manifest.json"):
            return manifest(self.payload, **self.changed)
        return self.payload


def offline(url, limit):
    raise startup.FetchError("no internet")


class OwnAddress(unittest.TestCase):
    def test_the_home_network_goes_before_a_vpn_and_the_way_out_before_the_rest(self):
        found = startup.own_addresses(route=lambda: "100.96.1.2",   # a VPN took the way out
                                      named=lambda: ["127.0.1.1", "169.254.7.7", "192.168.1.23", "10.0.0.5", "192.168.1.23"])
        self.assertEqual(found, ["192.168.1.23", "10.0.0.5", "100.96.1.2"])
        self.assertEqual(startup.own_addresses(route=lambda: "192.168.137.1", named=lambda: ["192.168.1.23"]),
                         ["192.168.137.1", "192.168.1.23"])

    def test_none_is_an_answer(self):
        self.assertEqual(startup.own_addresses(route=lambda: None, named=lambda: ["127.0.0.1"]), [])

    def test_what_a_hatch_cannot_fetch_from(self):
        for text in ("127.0.0.1", "169.254.1.1", "0.0.0.0", "224.0.0.1", "not-an-address", "::1"):
            with self.subTest(text=text):
                self.assertFalse(startup.usable(text))
        self.assertTrue(startup.usable("192.168.1.20"))

    def test_this_computer_names_real_addresses_or_none(self):   # the real calls: no packet leaves
        for address in startup.own_addresses():
            self.assertTrue(startup.usable(address))

    def test_a_computer_slow_over_its_own_name_does_not_hold_the_start_up(self):
        # A Mac took 35 s over its own .local name (GitHub's, 2026-12-13): twice at the start, before any page.
        asked = threading.Event()
        def slow(*_):
            asked.wait(20)
            return [(None, None, None, None, ("192.168.1.23", 0))]
        started = time.monotonic()
        try:
            with patch.object(startup.socket, "getaddrinfo", slow):
                self.assertEqual(startup.named_addresses(limit=0.2), [])
                self.assertEqual(startup.own_addresses(route=lambda: "192.168.1.9",
                                                       named=lambda: startup.named_addresses(limit=0.2)), ["192.168.1.9"])
            self.assertLess(time.monotonic() - started, 3)
        finally:
            asked.set()
        with patch.object(startup.socket, "getaddrinfo", lambda *_: [(None, None, None, None, ("192.168.1.23", 0))]):
            self.assertEqual(startup.named_addresses(), ["192.168.1.23"])
        with patch.object(startup.socket, "getaddrinfo", side_effect=OSError("no such name")):
            self.assertEqual(startup.named_addresses(), [])

    def test_a_listener_opens_without_asking_any_name_service(self):
        def never(*_):
            raise AssertionError("a name was looked up")
        with patch.object(server.socket, "getfqdn", never), patch.object(server.socket, "gethostbyaddr", never), \
                patch.object(server.socket, "getaddrinfo", never):
            listener = server.Listener(("127.0.0.1", 0), Handler)
        try:
            self.assertEqual((listener.server_name, listener.server_port), listener.server_address[:2])
            self.assertTrue(listener.daemon_threads)
        finally:
            listener.server_close()

    def test_the_first_free_port(self):
        with socket.socket() as taken:
            taken.bind(("127.0.0.1", 0))
            port = taken.getsockname()[1]
            self.assertIsNone(startup.free_port([port]))
            self.assertNotEqual(startup.free_port([port, 0]), port)


class Firmware(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory())) / "release"
        self.image = bytes(application())

    def choose(self, get):
        return startup.choose_image(self.folder, get=get, check=server.validate_application)

    def test_the_published_image_is_fetched_once_and_kept(self):
        github = Published(self.image)
        choice = self.choose(github)
        self.assertEqual((choice["source"], choice["note"], choice["path"].name),
                         ("published", "2026.12.54", "hatch-rest-2026.12.54.ota.bin"))
        self.assertEqual(choice["path"].read_bytes(), self.image)
        self.assertEqual(github.asked, ["manifest.json", "hatch-rest-2026.12.54.ota.bin"])
        again = Published(self.image)
        self.assertEqual(self.choose(again)["path"], choice["path"])
        self.assertEqual(again.asked, ["manifest.json"])           # the kept copy is the one the manifest names

    def test_a_newer_release_replaces_what_was_kept(self):
        self.choose(Published(self.image))
        newer = self.image[:-32] + bytes(32)                        # other bytes under a new name
        with self.assertRaises(ValueError):
            server.validate_application(newer)
        choice = startup.choose_image(self.folder, get=Published(newer, path="hatch-rest-2026.12.60.ota.bin",
                                                               version="2026.12.60"))
        self.assertEqual((choice["note"], choice["path"].read_bytes()), ("2026.12.60", newer))

    def test_an_image_of_ones_own_goes_first_and_nothing_is_fetched(self):
        self.folder.mkdir()
        (self.folder / "hatch-release-2026.12.60+abc.ota.bin").write_bytes(self.image)
        github = Published(self.image)
        choice = self.choose(github)
        self.assertEqual((choice["source"], github.asked), ("own", []))

    def test_without_internet_the_kept_image_is_used_and_the_reason_told(self):
        self.choose(Published(self.image))
        choice = self.choose(offline)
        self.assertEqual((choice["source"], choice["note"], choice["path"].name),
                         ("kept", "no internet", "hatch-rest-2026.12.54.ota.bin"))

    def test_without_internet_and_nothing_kept_there_is_none(self):
        self.assertEqual(self.choose(offline), dict(path=None, source=None, note="no internet"))

    def test_bytes_that_are_not_what_the_manifest_names_are_never_kept(self):
        for label, github, reason in (
                ("another hash", Published(self.image, sha256="0" * 64), "not the image the manifest names"),
                ("cut short", Published(self.image, size=len(self.image) + 1), "not the image the manifest names"),
                ("no firmware", Published(b"not firmware at all" * 10), ""),
                ("a path out of the folder", Published(self.image, path="../evil.bin"), "names no usable image"),
                ("no statement", lambda url, limit: b'{"version": "1"}', "could not be read")):
            with self.subTest(label):
                choice = self.choose(github)
                self.assertIsNone(choice["path"])
                self.assertIn(reason, choice["note"])
                self.assertEqual(list(self.folder.glob("*")) if self.folder.exists() else [], [])

    def test_the_real_manifest_layout_is_read(self):
        # As scripts/sign_manifest.py writes it (the lines of a published one).
        text = ("hatch-update 1\nversion=2026.12.54\npath=hatch-rest-2026.12.54.ota.bin\n"
                "md5=bd8bfa8f20b5d0fd47cf92e9bc5773b5\n"
                "sha256=c7ef8d1befbb985b3ba8ee4483c8af08e0f06479b1647f29285878bf29cebe9d\nsize=2014208\nchannel=stable\n")
        named = startup.statement(json.dumps({"signed": base64.b64encode(text.encode()).decode()}))
        self.assertEqual(named, dict(version="2026.12.54", path="hatch-rest-2026.12.54.ota.bin", size=2014208,
                                     sha256="c7ef8d1befbb985b3ba8ee4483c8af08e0f06479b1647f29285878bf29cebe9d"))


class Start(unittest.TestCase):
    """main() with nothing given: an address, the firmware, a port and the page, all by itself."""
    def run_main(self, *arguments, image=True, addresses=("192.168.1.23", "10.0.0.5"), choice=None):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        kept = folder / "hatch-rest-2026.12.54.ota.bin"
        kept.write_bytes(bytes(application()))
        made = {}

        class Server:
            server_port = 8003
            def __init__(self, where, handler):
                made["where"] = where
                made["server"] = self
            def serve_forever(self):
                made["served"] = True

        opened = []
        chosen = choice or (dict(path=kept, source="published", note="2026.12.54") if image
                            else dict(path=None, source=None, note="no internet"))
        out = io.StringIO()
        with patch("sys.argv", ["server.py", *arguments]), contextlib.redirect_stdout(out), \
                patch.object(startup, "own_addresses", lambda: list(addresses)), \
                patch.object(startup, "choose_image", lambda *a, **kw: made.setdefault("asked", kw) and chosen), \
                patch.object(startup, "free_port", lambda: 8003), \
                patch.object(server, "Listener", Server), \
                patch.object(server.webbrowser, "open", opened.append), \
                patch.object(server.threading, "Timer", lambda delay, call: types.SimpleNamespace(start=call)):
            server.main()
        return made, opened, out.getvalue()

    def test_nothing_given(self):
        made, opened, said = self.run_main()
        app = made["server"].app
        self.assertEqual(made["where"], ("127.0.0.1", 8003))
        self.assertEqual((app.advertise, app.port, app.addresses), ("192.168.1.23", 8003, ["192.168.1.23", "10.0.0.5"]))
        self.assertEqual(app.images["esphome"]["bytes"], len(application()))
        self.assertEqual((app.lan.address, app.lan.port), ("192.168.1.23", 8003))
        self.assertEqual(opened, ["http://127.0.0.1:8003/"])
        self.assertIn("the published 2026.12.54", said)
        self.assertTrue(made["served"])

    def test_no_address_found_still_starts_and_the_page_says_so(self):
        made, _, _ = self.run_main(addresses=())
        app = made["server"].app
        self.assertEqual(app.advertise, "127.0.0.1")
        self.assertIsNone(app.lan)
        self.assertIn("under Advanced", server.address_check(app.advertise, app.port)["text"])

    def test_no_firmware_still_starts_and_the_page_says_why(self):
        made, _, said = self.run_main(image=False)
        status = made["server"].app.status()
        self.assertEqual(status["images"], {})
        self.assertIn("no internet", status["image_note"])
        self.assertIn("could not be fetched", said)

    def test_an_address_given_goes_first_and_no_browser_when_asked(self):
        made, opened, _ = self.run_main("--advertise", "192.168.137.1", "--no-browser", "--port", "8000")
        app = made["server"].app
        self.assertEqual((app.advertise, app.addresses[0], made["where"][1]), ("192.168.137.1", "192.168.137.1", 8000))
        self.assertEqual(opened, [])

    def test_the_bundles_own_check_runs_for_real(self):
        if "bleak" not in sys.modules:
            try:
                import bleak   # noqa: F401
            except ImportError:
                self.skipTest("bleak is not installed here")
        done = subprocess.run([sys.executable, str(HERE / "server.py"), "--self-check", "--no-fetch", "--port", "0"],
                              capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("self-check ok", done.stdout)


class AnotherAddress(unittest.TestCase):
    def setUp(self):
        self.app = Dashboard({}, "192.0.2.7", 8000)
        self.app.addresses = ["192.0.2.7", "127.0.0.2"]

    def test_only_an_address_of_this_computer_is_taken(self):
        for address in ("192.0.2.99", "127.0.0.1", "nonsense", None, 7):
            with self.subTest(address=address), self.assertRaises(ValueError):
                self.app.set_address(address)
        self.assertEqual(self.app.advertise, "192.0.2.7")

    def test_the_choice_moves_the_firmware_address(self):
        with patch.object(server, "address_check", lambda address, port, *a: dict(state="ok", address=address, text="")):
            status = self.app.set_address("192.168.137.1")
        self.assertEqual((status["advertise"], self.app.lan.address, status["checks"]["address"]["address"]),
                         ("192.168.137.1", "192.168.137.1", "192.168.137.1"))
        self.assertIn("192.168.137.1", status["addresses"])

    def test_not_while_an_install_runs(self):
        self.app.busy = True
        with self.assertRaisesRegex(ValueError, "already running"):
            self.app.set_address("192.168.137.1")

    def test_the_page_asks_for_it_and_another_sites_page_cannot(self):
        main = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        main.app = self.app
        self.app.port = main.server_port
        threading.Thread(target=main.serve_forever, daemon=True).start()
        self.addCleanup(main.server_close)
        self.addCleanup(main.shutdown)

        def post(origin):
            connection = http.client.HTTPConnection("127.0.0.1", main.server_port, timeout=3)
            connection.request("POST", "/api/address", body=json.dumps({"address": "192.168.137.1"}),
                               headers={"Host": f"127.0.0.1:{main.server_port}", "Origin": origin,
                                        "Content-Type": "application/json"})
            response = connection.getresponse()
            result = response.status, json.loads(response.read())
            connection.close()
            return result
        with patch.object(server, "address_check", lambda address, port, *a: dict(state="ok", address=address, text="")):
            self.assertEqual(post("http://attacker.example")[0], 403)
            self.assertEqual(self.app.advertise, "192.0.2.7")
            status, body = post(f"http://127.0.0.1:{main.server_port}")
        self.assertEqual((status, body["advertise"]), (200, "192.168.137.1"))


# ---------- the scan ----------
class Heard:
    def __init__(self, address, name=None, rssi=-60, service=False, company=None):
        self.device = types.SimpleNamespace(address=address, name=name)
        self.ad = types.SimpleNamespace(local_name=name, rssi=rssi, service_uuids=[SERVICE.upper()] if service else [],
                                        manufacturer_data={company: b"\0"} if company is not None else {})


def scanning(heard_at, clients, clock):
    """A bleak whose scanner hears `heard_at` {second: [Heard]} and whose clients are `clients` {address: client}."""
    class Scanner:
        def __init__(self, detection_callback):
            self.callback = detection_callback
        async def start(self):
            clock["scanner"] = self
        async def stop(self):
            clock["stopped_at"] = clock["now"]

    async def sleep(seconds):
        clock["now"] += seconds
        for second in sorted(heard_at):
            if second <= clock["now"]:
                for heard in heard_at.pop(second):
                    clock["scanner"].callback(heard.device, heard.ad)

    def client(address, timeout):
        clock.setdefault("connected", []).append(address)
        made = clients[address]
        if isinstance(made, Exception):
            raise made
        return made
    return types.SimpleNamespace(BleakScanner=Scanner, BleakClient=client), sleep


class StockHatch:
    """A connection to a stock Hatch: its services and the three readings."""
    def __init__(self, model=b"RIOT Plus", firmware=b"7.1.650", hardware=b"8.0.2", service=True):
        self.values = {"2a24": model, "2a26": firmware, "2a27": hardware}
        self.services = types.SimpleNamespace(get_service=lambda uuid: object() if service else None)
        self.reads = 0
    async def __aenter__(self):
        return self
    async def __aexit__(self, *exc):
        return False
    async def read_gatt_char(self, uuid):
        self.reads += 1
        return self.values[uuid[4:8]]


class Scan(unittest.IsolatedAsyncioTestCase):
    async def scan(self, heard_at, clients):
        app = Dashboard({}, "192.0.2.7", 8000)
        clock = {"now": 0.0}
        bleak, sleep = scanning(heard_at, clients, clock)
        with patch.dict("sys.modules", {"bleak": bleak}), patch("server.asyncio.sleep", sleep), \
                patch("server.time.monotonic", lambda: clock["now"]):
            await app.scan()
        return app, clock

    async def test_it_ends_soon_after_the_hatch_is_heard_and_reads_the_only_one(self):
        hatch = StockHatch()
        app, clock = await self.scan({2: [Heard("AA", "RIOT Plus16E536")], 1: [Heard("TV", "Living room TV")]},
                                     {"AA": hatch})
        self.assertLessEqual(clock["stopped_at"], 2 + server.SCAN_SETTLE_SECONDS + 0.5)
        self.assertLess(clock["stopped_at"], server.SCAN_SECONDS)
        self.assertEqual([(d["address"], d["wsup_service"], d["reached"]) for d in app.devices], [("AA", True, True)])
        self.assertEqual(clock["connected"], ["AA"])                 # one connection: the service and the reading
        self.assertEqual((app.device_info["address"], app.device_info["firmware"], app.device_info["verdict"]),
                         ("AA", "7.1.650", "ready"))

    async def test_a_hatch_is_known_by_its_makers_id_when_it_sends_no_name(self):
        app, _ = await self.scan({1: [Heard("AA", None, company=server.HATCH_COMPANY), Heard("BB", None, company=0x004C)]},
                                 {"AA": StockHatch()})
        self.assertEqual([d["address"] for d in app.devices], ["AA"])

    async def test_a_name_that_comes_later_is_kept(self):
        app, _ = await self.scan({1: [Heard("AA", None, company=server.HATCH_COMPANY)], 2: [Heard("AA", "RIOT 2A5F4E")],
                                  3: [Heard("AA", None)]}, {"AA": StockHatch(model=b"RIOT")})
        self.assertEqual(app.devices[0]["name"], "RIOT 2A5F4E")

    async def test_two_hatches_are_both_listed_and_neither_is_read(self):
        first, second = StockHatch(), StockHatch()
        app, _ = await self.scan({1: [Heard("AA", "RIOT Plus111111", rssi=-80)], 3: [Heard("BB", "RIOT Plus222222", rssi=-50)]},
                                 {"AA": first, "BB": second})
        self.assertEqual([d["address"] for d in app.devices], ["BB", "AA"])     # the nearer one first
        self.assertTrue(all(d["wsup_service"] for d in app.devices))
        self.assertIsNone(app.device_info)
        self.assertEqual(first.reads + second.reads, 0)

    async def test_a_hatch_that_does_not_let_it_connect_is_told_apart(self):
        app, _ = await self.scan({1: [Heard("AA", "RIOT Plus16E536")]}, {"AA": OSError("not connectable")})
        self.assertEqual([(d["wsup_service"], d["reached"]) for d in app.devices], [(False, False)])
        self.assertIsNone(app.device_info)

    async def test_nothing_heard_ends_at_the_limit(self):
        app, clock = await self.scan({1: [Heard("TV", "Living room TV")]}, {})
        self.assertEqual(app.devices, [])
        self.assertAlmostEqual(clock["stopped_at"], server.SCAN_SECONDS, delta=0.5)


# ---------- the install request ----------
def versioned(version=b"2026.12.60"):
    image = bytearray(application())
    image[48:48 + len(version)] = version
    return bytes(image)


class Unit:
    """A stock Hatch on Bluetooth for flash(): `answers` says what it answers to each request, in order."""
    mtu_size = 185

    def __init__(self, answers, firmware=b"7.1.650"):
        self.answers = list(answers)
        self.requests = []
        self.reader = JsonReplies()
        self.callbacks = {}
        self.values = {"2a24": b"RIOT Plus", "2a26": firmware, "2a27": b"8.0.2"}
        self.services = types.SimpleNamespace(get_service=lambda uuid: object())
        self.gone = False

    async def __aenter__(self):
        return self
    async def __aexit__(self, *exc):
        return False
    async def read_gatt_char(self, uuid):
        return self.values[uuid[4:8]]
    async def start_notify(self, uuid, callback):
        self.callbacks[uuid] = callback
    async def write_gatt_char(self, uuid, packet, response):
        if self.gone:
            raise OSError("not connected")
        request = self.reader.feed(packet)
        if request is None:
            return
        self.requests.append(request)
        answer = self.answers.pop(0) if self.answers else None
        if answer:
            raw = json.dumps({"result": answer}).encode()
            self.callbacks[NOTIFY](None, (0x80000000).to_bytes(4, "little") + raw)


class Routes(unittest.IsolatedAsyncioTestCase):
    async def flash(self, unit, script=lambda app, second, unit: None, firmware="7.1.650", protocol="wsup", body=None,
                    payload=None):
        app = Dashboard({}, "192.0.2.7", 8000)
        app.payloads["esphome"] = versioned() if payload is None else payload
        app.device_info = {"address": "unit", "model": "RIOT Plus", "firmware": firmware, "hardware": "8.0.2",
                           "protocol": protocol, "supported": True}
        app.install = dict(address="unit", image="esphome", route=protocol, stage="connecting", answer=None,
                           time=None, cloud=False, outcome=None, error=None, asked=0, switched=False)
        clock = {"now": 1000.0, "second": 0}

        async def sleep(seconds):
            clock["now"] += seconds
            clock["second"] += 1
            self.assertLess(clock["second"], 400, "the wait never ended")
            script(app, clock["second"], unit)

        error = None
        with patch.object(app, "check_advertise_address"), patch("server.asyncio.sleep", sleep), \
                patch("server.time.monotonic", lambda: clock["now"]), \
                patch.dict("sys.modules", {"bleak": types.SimpleNamespace(BleakClient=lambda *a, **kw: unit)}):
            try:
                await app.flash({"address": "unit", "image": "esphome", **(body or {})})
            except ValueError as exc:
                error = str(exc)
        return app, error, clock

    @staticmethod
    def fetch_at(second):
        def script(app, now, unit):
            if now == second:
                token, _ = app.download_started()
                app.download_finished(token, True)
        return script

    async def test_e01_sends_the_other_route_by_itself(self):
        # A stock version no install has been run on: the page sends the route it guessed.
        unit = Unit(["E01", "OK"], firmware=b"7.1.600")
        app, error, _ = await self.flash(unit, self.fetch_at(5), firmware="7.1.600", protocol="unsupported",
                                         body={"protocol": "wsup"})
        self.assertIsNone(error)
        self.assertEqual(unit.requests[0]["command"][:9], "WSUP http")
        rf = unit.requests[1]["state"]["rF"]
        self.assertEqual((rf["v"], rf["i"]), ("2026.12.60", True))
        self.assertEqual(rf["u"], unit.requests[0]["command"][5:])   # the same address, still live
        self.assertEqual((app.install["route"], app.install["switched"], app.install["answer"], app.install["outcome"]),
                         ("state_rf", True, "OK", "installed"))

    async def test_the_other_way_round_too(self):
        unit = Unit(["E01", "OK"])
        app, error, _ = await self.flash(unit, self.fetch_at(5), body={"protocol": "state_rf"})
        self.assertIsNone(error)
        self.assertEqual(([*unit.requests[0]][0], unit.requests[1]["command"][:4]), ("state", "WSUP"))
        self.assertEqual((app.install["route"], app.install["outcome"]), ("wsup", "installed"))

    async def test_e01_twice_is_refused_and_says_so_once(self):
        unit = Unit(["E01", "E01"])
        app, error, _ = await self.flash(unit)
        self.assertEqual(error, "state_rf update request rejected: E01.")
        self.assertEqual(len(unit.requests), 2)
        self.assertEqual((app.install["outcome"], app.install["answer"], app.install["switched"]), ("refused", "E01", True))
        self.assertIsNone(app.lease)

    async def test_another_refusal_is_not_a_reason_to_switch(self):
        unit = Unit(["E11"])
        app, error, _ = await self.flash(unit)
        self.assertEqual(error, "wsup update request rejected: E11.")
        self.assertEqual(len(unit.requests), 1)

    async def test_ok_and_no_fetch_is_asked_once_more_and_only_once(self):
        unit = Unit(["OK", "OK"])
        app, error, clock = await self.flash(unit, self.fetch_at(server.ASK_AGAIN_SECONDS + 20))
        self.assertIsNone(error)
        self.assertEqual([r["command"] for r in unit.requests], [unit.requests[0]["command"]] * 2)
        self.assertEqual((app.install["asked"], app.install["outcome"]), (2, "installed"))

        never = Unit(["OK", "OK", "OK"])
        app, error, clock = await self.flash(never)
        self.assertEqual((len(never.requests), app.install["outcome"]), (2, "not_fetched"))
        # The address lives as long as it did before: the second ask adds no wait.
        self.assertLessEqual(clock["now"] - 1000.0, server.FIRMWARE_URL_SECONDS + 2)

    async def test_a_fetch_under_way_is_never_asked_again(self):
        state = {}

        def slow(app, now, unit):
            if now == 10:
                state["token"], _ = app.download_started()
            if now == server.ASK_AGAIN_SECONDS + 30:
                app.download_finished(state["token"], True)
        unit = Unit(["OK"])
        app, _, _ = await self.flash(unit, slow)
        self.assertEqual((len(unit.requests), app.install["outcome"]), (1, "installed"))

    async def test_a_hatch_that_left_bluetooth_keeps_its_first_request(self):
        def leaves(app, now, unit):
            unit.gone = now >= 30
            if now == server.ASK_AGAIN_SECONDS + 40:
                token, _ = app.download_started()
                app.download_finished(token, True)
        unit = Unit(["OK"])
        app, error, _ = await self.flash(unit, leaves)
        self.assertIsNone(error)
        self.assertEqual((len(unit.requests), app.install["outcome"]), (1, "installed"))

    async def test_the_older_route_is_not_asked_twice(self):
        unit = Unit(["OK"], firmware=b"7.1.503")
        app, _, _ = await self.flash(unit, firmware="7.1.503", protocol="state_rf")
        self.assertEqual((len(unit.requests), app.install["outcome"]), (1, "not_fetched"))


if __name__ == "__main__":
    unittest.main()
