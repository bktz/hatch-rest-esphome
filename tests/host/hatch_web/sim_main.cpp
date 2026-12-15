// A pretend Hatch behind the real request code, for the page: one request per line on stdin (a JSON object with
// post, path, query, body), one reply per line on stdout (status, body). tests/hatch_web_sim.py puts a small web
// server in front of it. Paths under /__sim/ change the pretend Hatch itself (Home Assistant connected, no time, ...).
// A line with "action" is one of Home Assistant's two actions instead ("hatch_request" with "body", "hatch_items"
// with "offset"): its reply line is the action's own reply, as Home Assistant would get it. The Hatch app's tests
// (outside this repository) use the pretend Hatch that way.
#include "fake_device.h"
#include <cstdio>
#include <cstdlib>
#include <iostream>

using namespace esphome::hatch_web;

int main() {
  FakeDevice dev;
  dev.spoken_now = 1;   // a release image: it has spoken lines, and they are on
  dev.buttons_offered = 0x3f;   // a Rest+: the top and five buttons
  dev.clock_now.on = 1; dev.power_now.fault = 0; dev.free_bytes = 109556;   // what a Rest+ reports about itself
  Api api{dev};
  bool window = false;   // the bottom button's window for requests over the Hatch's own network
  std::string line;
  while (std::getline(std::cin, line)) {
    JsonDocument in, out;
    if (deserializeJson(in, line) != DeserializationError::Ok) continue;
    const std::string path = in["path"] | "", action = in["action"] | "";
    if (!action.empty()) {
      if (action == "hatch_request") api.ha_request(in["body"] | "", out.to<JsonObject>());
      else if (action == "hatch_items") api.ha_items(in["offset"] | 0L, out.to<JsonObject>());
      else out["error"] = "no such action";
      std::string text;
      serializeJson(out, text);
      std::cout << text << std::endl;
      continue;
    }
    Reply r;
    if (path.rfind("/__sim/", 0) == 0) {
      const std::string what = path.substr(7), query = in["query"] | "";
      const bool on = internal::query_value(query, "on") != "0";
      if (what == "ha") dev.ha = on;
      else if (what == "match") {
        dev.trip.supported = true;
        dev.card["/Recordings"].push_back({"Hello.wav", "hatch-library:///Recordings/Hello.wav", false, 1024});
        dev.up.supported = dev.up.has_address = dev.up.older = dev.up.trial = true;
        dev.up.current = "2026.12.2";
        dev.up.latest = "2026.12.1";
        dev.up.state = 2;
        dev.up.automatic = 1;
        dev.up.early = 0;
        dev.up.trial_text = "on trial (start 1 of 5)";
      }
      else if (what == "time") dev.time_valid = on;
      // Home Assistant reports its timezone: /__sim/hazone?zone=berlin (sydney, newfoundland, kathmandu, central).
      else if (what == "hazone") dev.report(FakeDevice::named_zone(internal::query_value(query, "zone")));
      else if (what == "fail") dev.fail_save = on;
      else if (what == "busy") dev.card_busy = on;
      else if (what == "lag") dev.sound_lag_ms = std::atol(internal::query_value(query, "ms").c_str());
      else if (what == "first_login") { dev.first_login = on; dev.setup_network = on; }
      // A new Hatch on its own Wi-Fi, with networks around it (for looking at the set-up screen).
      else if (what == "setup") {
        dev.setup_network = on; dev.wifi_kept = !on;
        dev.seen = on ? std::vector<WifiSeen>{{"Maple House", -48, true}, {"Maple House Guest", -52, true}, {"NETGEAR-5G", -71, true}, {"CoffeeShop", -84, false}} : std::vector<WifiSeen>{};
      }
      // A Hatch that has a home Wi-Fi, reached over its own network (it lost its Wi-Fi, or travel mode's page):
      // "own" puts the page there, "window" presses the bottom button.
      else if (what == "own") { dev.setup_network = on; dev.wifi_kept = true; window = false; }
      else if (what == "window") window = on;
      // Music from another app: /__sim/music?title=...&artist=... (no title: it plays without naming the track).
      else if (what == "music") {
        dev.sound_now.state = on ? Playing::PLAYING : Playing::IDLE; dev.sound_now.uri.clear(); dev.sound_now.position = -1; dev.sound_now.duration = 0;
        dev.sound_now.title = on ? internal::query_value(query, "title") : ""; dev.sound_now.artist = on ? internal::query_value(query, "artist") : "";
      }
      else if (what == "tick") { if (dev.sound_now.state == Playing::PLAYING && dev.sound_now.position >= 0) dev.sound_now.position += 30; }
      else if (what == "log") {
        JsonDocument d;
        auto a = d["log"].to<JsonArray>();
        for (const auto &l : dev.log) a.add(l);
        dev.log.clear();
        serializeJson(d, r.body);
      }
      if (r.body.empty()) r.body = "{\"ok\":true}";
    } else {
      // "upload": 1 the file is about to come ("bytes" long), 2 it is all there, 3 it was given up (hatch_web_sim.py
      // takes the bytes themselves, as the Hatch's web server does).
      r = api.handle(Request{in["post"] | false, path, in["query"] | "", in["body"] | "", dev.setup_network,
                             static_cast<UploadStep>(in["upload"] | 0), in["bytes"] | 0ull, window});
    }
    out["status"] = r.status;
    out["body"] = r.body;
    std::string text;
    serializeJson(out, text);
    std::cout << text << std::endl;
  }
  return 0;
}
