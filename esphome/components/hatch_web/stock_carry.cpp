#include "stock_carry.h"
#ifdef USE_HATCH_WEB_STOCK_WIFI

#include "hatch_web_kept.h"
#include "stock_read.h"
#include "stock_wifi.h"
#include "esphome/components/wifi/wifi_component.h"
#include "esphome/core/log.h"
#include "esphome/core/preferences.h"
#include <cstring>

namespace esphome::hatch_web {
static const char *const TAG = "hatch_web";

#ifdef HATCH_WEB_STOCK_WIFI_SELFTEST
std::string stock_wifi_selftest();   // stock_selftest.cpp: a test build only
#endif

void StockWifi::setup() {
#ifdef HATCH_WEB_STOCK_WIFI_SELFTEST
  const std::string told = stock_wifi_selftest();
  this->set_interval("stock_wifi_selftest", 10000, [told]() { ESP_LOGW(TAG, "Stock Wi-Fi self-test %s", told.c_str()); });
#endif
  auto kept = global_preferences->make_preference<StockWifiTry>(STOCK_WIFI_KEY);
  StockWifiTry tried{};
  if (!kept.load(&tried) || tried.version != 1) tried = StockWifiTry{};
  if (tried.next == stock::DONE) return;

  stock::CarryFacts facts{};
  facts.next = tried.next;
  auto network = global_preferences->make_preference<wifi::SavedWifiSettings>(ESPHOME_WIFI_KEY, true);
  wifi::SavedWifiSettings saved{};
  facts.network_kept = network.load(&saved) || (wifi::global_wifi_component != nullptr && wifi::global_wifi_component->has_sta());
  auto join_kept = global_preferences->make_preference<JoinTry>(JOIN_KEY);
  JoinTry join{};
  if (join_kept.load(&join) && join.version == 1) facts.join = join.pending;
  TravelKept travel{};
  facts.travel = global_preferences->make_preference<TravelKept>(TRAVEL_KEY).load(&travel) && travel.version == 1 && travel.on == 1;
  std::vector<stock::Network> found;
  StockRead store{};
  if (store.open()) {
    found = stock::networks(store);
    store.close();
  }
  facts.found = found.size();

  switch (stock::carry(facts)) {
    case stock::Carry::NOT_NOW:
      return;
    case stock::Carry::DONE:
      tried.next = stock::DONE;
      kept.save(&tried);
      return;
    case stock::Carry::TRY:
      break;
  }
  const stock::Network &want = found[tried.next];
  saved = wifi::SavedWifiSettings{};
  std::strncpy(saved.ssid, want.ssid.c_str(), sizeof(saved.ssid) - 1);
  std::strncpy(saved.password, want.password.c_str(), sizeof(saved.password) - 1);
  join = JoinTry{};
  join.version = 1;
  join.pending = stock::JOIN_ORIGINAL;
  std::strncpy(join.ssid, want.ssid.c_str(), sizeof(join.ssid) - 1);
  tried.next++;
  network.save(&saved);
  join_kept.save(&join);
  kept.save(&tried);
  global_preferences->sync();
  ESP_LOGI(TAG, "Trying the Wi-Fi the original firmware kept, %u of %u: '%s'", static_cast<unsigned>(tried.next), static_cast<unsigned>(found.size()),
           want.ssid.c_str());
}

}  // namespace esphome::hatch_web
#endif
