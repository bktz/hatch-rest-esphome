#include "stock_carry.h"
#ifdef HATCH_WEB_STOCK_WIFI_SELFTEST
// A check for a test build only (-DHATCH_WEB_STOCK_WIFI_SELFTEST, asked for from the shell, never from a config),
// on a Hatch whose settings store has NOTHING of the original's and that is on its home Wi-Fi: joining the Wi-Fi the
// original firmware kept, run for real. At the build's second start it writes the Hatch's own network into the
// original's namespace as the original would have kept it, behind a network that does not exist (so that giving one
// up and trying the next is run too) and with a time zone of its own, and forgets the network under this firmware.
// The firmware then does what it does on a Hatch that has just been given it. Once that is over the check reads
// what came of it, puts the network back if it was not joined, erases everything it wrote and tells the result in
// the log every ten seconds. It refuses on a Hatch that has the original's namespace.
#include "hatch_web_kept.h"
#include "stock_read.h"
#include "stock_wifi.h"
#include "zone_book.h"
#include "esphome/components/wifi/wifi_component.h"
#include "esphome/core/log.h"
#include "esphome/core/preferences.h"
#include <nvs_flash.h>
#include <cstring>

namespace esphome::hatch_web {
static const char *const TAG = "hatch_web";
namespace {
constexpr uint32_t SELFTEST_KEY = 0x48535754;  // HSWT
constexpr const char *NOWHERE = "hatch-selftest-none", *ZONE_NAME = "America/New_York", *ZONE_RULE = "EST5EDT,M3.2.0,M11.1.0";
enum Phase : uint8_t { FIRST_START = 0, ARMED = 1, RUNNING = 2, OVER = 3 };
enum Result : uint8_t { NONE = 0, OK = 1, NO_ZONE = 2, NOT_JOINED = 3, REFUSED_ORIGINAL = 4, REFUSED_NO_NETWORK = 5 };
struct SelfTest {
  uint8_t version{1};
  uint8_t phase{FIRST_START};
  uint8_t result{NONE};
  uint8_t tried{0};
  char ssid[33]{};
};
bool original_there() {
  nvs_iterator_t it = nullptr;
  const bool there = nvs_entry_find(NVS_DEFAULT_PART_NAME, stock::NAMESPACE, NVS_TYPE_ANY, &it) == ESP_OK;
  nvs_release_iterator(it);
  return there;
}
}  // namespace

std::string stock_wifi_selftest() {
  auto kept = global_preferences->make_preference<SelfTest>(SELFTEST_KEY);
  SelfTest test{};
  if (!kept.load(&test) || test.version != 1) test = SelfTest{};
  auto network = global_preferences->make_preference<wifi::SavedWifiSettings>(ESPHOME_WIFI_KEY, true);
  wifi::SavedWifiSettings saved{};
  const bool has_network = network.load(&saved);
  auto tried_kept = global_preferences->make_preference<StockWifiTry>(STOCK_WIFI_KEY);
  auto zone_kept = global_preferences->make_preference<zones::ZoneKept>(zones::ZONE_KEPT_KEY);
  nvs_handle_t handle;

  if (test.phase == FIRST_START) {
    // The build's first start, when it is on trial: nothing yet. The check runs from the next start.
    test.phase = ARMED;
    kept.save(&test);
    global_preferences->sync();
    return "armed: runs at the next start";
  }
  if (test.phase == ARMED) {
    if (original_there()) test.result = REFUSED_ORIGINAL;
    else if (!has_network || saved.ssid[0] == 0) test.result = REFUSED_NO_NETWORK;
    else if (nvs_open(stock::NAMESPACE, NVS_READWRITE, &handle) == ESP_OK) {
      // Its own network in the first slot, joined earlier than the one in the third slot, which is nowhere.
      nvs_set_str(handle, "WFS", saved.ssid);
      nvs_set_str(handle, "WFP", saved.password);
      nvs_set_u32(handle, "CONN1", 1796000000u);
      nvs_set_str(handle, "SSID2", stock::UNUSED);
      nvs_set_str(handle, "PASS2", stock::UNUSED);
      nvs_set_u32(handle, "CONN2", 0);
      nvs_set_str(handle, "SSID3", NOWHERE);
      nvs_set_str(handle, "PASS3", "no such network");
      nvs_set_u32(handle, "CONN3", 1797000000u);
      nvs_set_str(handle, "TZO", ZONE_NAME);
      nvs_set_str(handle, "TZP", ZONE_RULE);
      nvs_commit(handle);
      nvs_close(handle);
      // As a Hatch that has just been given this firmware: no network, nothing tried, nobody has said a time zone.
      uint8_t none = 0;
      global_preferences->make_preference<uint8_t>(ESPHOME_WIFI_KEY, true).save(&none);
      StockWifiTry fresh{};
      tried_kept.save(&fresh);
      zones::ZoneKept nobody{};
      zone_kept.save(&nobody);
      std::strncpy(test.ssid, saved.ssid, sizeof(test.ssid) - 1);
      test.phase = RUNNING;
      kept.save(&test);
      global_preferences->sync();
      return "running: written, its network forgotten";
    }
    if (test.result != NONE) {
      test.phase = OVER;
      kept.save(&test);
      global_preferences->sync();
    }
  } else if (test.phase == RUNNING) {
    StockWifiTry tried{};
    if (!tried_kept.load(&tried) || tried.version != 1) tried = StockWifiTry{};
    // Over when one was joined (or all are tried and the last was given up): otherwise a try is still to come.
    const bool over = tried.next == stock::DONE || (tried.next >= 2 && !has_network);
    if (!over) {
      test.tried = tried.next;
      kept.save(&test);
      return "running: " + std::to_string(tried.next) + " tried so far";
    }
    const bool joined = tried.next == stock::DONE && has_network && std::strcmp(saved.ssid, test.ssid) == 0;
    zones::ZoneKept zone{};
    const bool zone_ok = zone_kept.load(&zone) && zone.original == 1 && zone.browser.set && std::strcmp(zone.browser.label, ZONE_NAME) == 0 &&
                         zone.browser.std_s == 5 * 3600 && zone.browser.dst_s == 4 * 3600;
    if (!joined) {
      // Its own network back from what was written, before that is erased.
      StockRead store{};
      std::string ssid, password;
      if (store.open()) {
        const bool read = store.text("WFS", ssid) && store.text("WFP", password);
        store.close();
        if (read) {
          saved = wifi::SavedWifiSettings{};
          std::strncpy(saved.ssid, ssid.c_str(), sizeof(saved.ssid) - 1);
          std::strncpy(saved.password, password.c_str(), sizeof(saved.password) - 1);
          network.save(&saved);
        }
      }
      JoinTry nothing{};
      nothing.version = 1;
      global_preferences->make_preference<JoinTry>(JOIN_KEY).save(&nothing);
    }
    // Everything it wrote goes: the namespace was not there before.
    if (nvs_open(stock::NAMESPACE, NVS_READWRITE, &handle) == ESP_OK) {
      nvs_erase_all(handle);
      nvs_commit(handle);
      nvs_close(handle);
    }
    zone.browser = Zone{};
    zone.original = 0;
    zone_kept.save(&zone);
    tried.next = stock::DONE;
    tried_kept.save(&tried);
    test.phase = OVER;
    test.result = !joined ? NOT_JOINED : zone_ok ? OK : NO_ZONE;
    kept.save(&test);
    global_preferences->sync();
  }
  const char *clean = original_there() ? "NOT cleaned up" : "cleaned up";
  switch (test.result) {
    case OK: return std::string("OK: the network that is nowhere was given up, its own was joined as the second, the time zone came along; ") + clean;
    case NO_ZONE: return std::string("FAILED: its own network was joined, the time zone did NOT come along; ") + clean;
    case NOT_JOINED: return std::string("FAILED: its own network was NOT joined (put back); ") + clean;
    case REFUSED_ORIGINAL: return "REFUSED: this Hatch has the original's namespace; nothing written";
    case REFUSED_NO_NETWORK: return "REFUSED: this Hatch keeps no network; nothing written";
    default: return "FAILED: the namespace could not be opened";
  }
}

}  // namespace esphome::hatch_web
#endif
