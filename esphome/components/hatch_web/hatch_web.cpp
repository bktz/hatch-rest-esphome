// The Hatch's own web page on the device, as a whole: what is set up at the start and what the main loop does each
// pass. Its parts: hatch_web_http.cpp (the web server's task), hatch_web_device.cpp (the Device the requests are
// answered from), hatch_web_setup.cpp (the Hatch's own Wi-Fi and the first set-up), hatch_web_travel.cpp (travel mode).
#include "hatch_web.h"
#include "restart_gate.h"
#include "stock_store.h"
#include "voice.h"
#ifdef USE_ESP32

#include "page_gz.h"
#include "esphome/components/wifi/wifi_component.h"
#include "esphome/core/application.h"
#include "esphome/core/log.h"
#ifdef USE_API
#include "esphome/components/api/api_server.h"
#endif
#include <esp_attr.h>
#include <esp_system.h>
#include <nvs.h>
#include <nvs_flash.h>
#include <algorithm>
#include <cstring>

namespace esphome::hatch_web {
static const char *const TAG = "hatch_web";
static constexpr uint32_t ADDRESS_AT_MS = 30000;
// A recording that is coming in and has brought nothing for this long: its phone went away (the web server itself
// gives a silent connection up after 5 s, and tells nobody).
static constexpr uint32_t UPLOAD_QUIET_MS = 20000;
// Kept through a restart, lost in a power cut. Not initialised: see boot_guard.h.
static RTC_NOINIT_ATTR BootGuard rtc_boot_guard;

void HatchWeb::setup() {
  // First of all, before anything of this component that could bring the Hatch down.
  if (!guard_begin(rtc_boot_guard, esp_reset_reason() == ESP_RST_POWERON)) {
    this->off_ = true;
    // The clock keeps its timezone on such a start too: the schedules run by it.
    this->zone_begin_();
    ESP_LOGE(TAG, "The Hatch did not stay up the last %u starts: the web page is off for this one", static_cast<unsigned>(GUARD_LIMIT));
#ifdef USE_HATCH_WEB_TRAVEL
    this->travel_begin_();   // the button must still bring the Wi-Fi back
#endif
    return;
  }
  this->preference_ = global_preferences->make_preference<Saved>(SAVED_KEY);
  Saved stored{};
  if (this->preference_.load(&stored) && stored.version == 1 && std::memchr(stored.label, 0, sizeof(stored.label)) != nullptr &&
      (!stored.zone.set || valid_zone(stored.zone))) {
    this->saved_ = stored;
  }
  if (this->browser_password_enabled()) {
    this->password_preference_ = global_preferences->make_preference<BrowserPassword>(BROWSER_PASSWORD_KEY);
    BrowserPassword saved{};
    if (this->password_preference_.load(&saved) && saved.version == 1 &&
        std::memchr(saved.value, 0, sizeof(saved.value)) != nullptr && internal::valid_browser_password(saved.value)) {
      this->saved_password_ = saved;
    }
  }
  this->zone_begin_();
#ifdef USE_HATCH_WEB_SETUP
  if (this->generate_ap_password_) this->make_ap_password_();
  // A network given on the set-up screen is on trial for its first start (see loop()).
  this->join_preference_ = global_preferences->make_preference<JoinTry>(JOIN_KEY);
  JoinTry tried{};
  if (this->join_preference_.load(&tried) && tried.version == 1 && std::memchr(tried.ssid, 0, sizeof(tried.ssid)) != nullptr) {
    if (tried.pending == 1 || tried.pending == 3) this->join_pending_ = true;
    else if (tried.pending == 2) this->join_failed_ = tried.ssid;
    this->join_original_ = tried.pending == 3;
  }
  this->scan_at_ = (millis() + 5000u) | 1u;
#endif
#ifdef USE_HATCH_WEB_TRAVEL
  this->travel_begin_();
#endif
#ifdef USE_HATCH_WEB_OTA_PASSWORD
  this->make_ota_password_();
#endif
  this->queue_ = xQueueCreate(4, sizeof(Job *));
  if (this->queue_ == nullptr) {
    ESP_LOGE(TAG, "No memory for the request queue");
    this->mark_failed();
    return;
  }
  this->base_->init();
  this->base_->add_handler(this);
#ifdef HATCH_WEB_STOCK_SELFTEST
  this->stock_selftest_();
#endif
}

void HatchWeb::dump_config() {
  if (this->off_) {
    ESP_LOGCONFIG(TAG, "Hatch web page: OFF for this start (the Hatch did not stay up the last starts)");
    return;
  }
  const ZoneNow zone = this->zone_now();
  ESP_LOGCONFIG(TAG, "Hatch web page: %u bytes gzipped, port %u, timezone %s %s (from: %s)", static_cast<unsigned>(PAGE_GZ_SIZE),
                static_cast<unsigned>(this->base_->get_port()), zone.name.c_str(), zone.rule.c_str(), zone.from.c_str());
}

void HatchWeb::loop() {
  this->zone_watch();
  this->zone_publish_();
  if (!this->survived_ && millis() > GUARD_SURVIVED_MS) {
    this->survived_ = true;
    guard_survived(rtc_boot_guard);
  }
  // After a spoken line the Hatch's own volume comes back (not into the line: it waits for the player).
  if (this->volume_back_at_ != 0 && static_cast<int32_t>(millis() - this->volume_back_at_) >= 0 && this->player_ != nullptr &&
      this->player_->state != media_player::MEDIA_PLAYER_STATE_PLAYING) {
    this->volume_back_at_ = 0;
    this->player_->make_call().set_volume(this->volume_back_).perform();
  }
#ifdef USE_HATCH_WEB_TRAVEL
  this->travel_loop_();
#endif
  // A restart that was asked for happens on every kind of start: starting over (the button hold, Home Assistant)
  // and leaving travel mode work on a start where the page is off, too.
  // Not with the bottom button still down: the original bootloader would start its maker's recovery program instead
  // of this firmware (restart_gate.h).
#ifdef USE_HATCH_WEB_TRAVEL
  const bool button_down = this->travel_button_ != nullptr && this->travel_button_->state;
#else
  const bool button_down = false;
#endif
  if (this->start_over_at_ != 0 && restart_now(millis(), this->start_over_at_, button_down)) {
    this->start_over_at_ = 0;
    App.safe_reboot();
  }
  if (this->restart_at_ != 0 && restart_now(millis(), this->restart_at_, button_down)) {
    this->restart_at_ = 0;
    App.safe_reboot();
  }
  if (this->off_) return;
  // The button's window is for the Hatch's own network: back on the home Wi-Fi it is shut.
  if (wifi::global_wifi_component != nullptr && wifi::global_wifi_component->is_connected()) this->window_.close();
#ifdef USE_HATCH_WEB_SETUP
  if (this->setup_card_at_ != 0 && static_cast<int32_t>(millis() - this->setup_card_at_) >= 0) this->show_setup_cards_();
#endif
#ifdef USE_API
  // Once a Home Assistant (or anything else that speaks its protocol) has connected, the ring and the schedules are
  // its to keep until the next start.
  if (!this->ha_seen_ && api::global_api_server != nullptr && api::global_api_server->is_connected()) this->ha_seen_ = true;
#endif
  // One request a pass: two in one (a page load asks for its state and its items together) made this the longest
  // thing the main loop did, 100 ms. The second waits one pass, about 16 ms.
  Job *job = this->listing_;
  if (job != nullptr || xQueueReceive(this->queue_, &job, 0) == pdTRUE) {
    if (job->request.setup) {
      // Over the Hatch's own network: whether the button's window is open, which a request keeps open (access.h).
      const uint32_t now = millis();
      job->request.window = this->window_.is_open(now);
      this->window_.request(now);
#ifdef USE_HATCH_WEB_TRAVEL
      // In travel mode the Hatch's own network stays open five minutes from the last thing a phone on it asked.
      this->travel_.request(now);
#endif
    }
    if (this->listing_ == nullptr || job->state.load() == 0) job->reply = this->api_.handle(job->request);
    if (job->reply.pending && job->state.load() == 0) {
      this->listing_ = job;
    } else {
      if (this->listing_ != nullptr || job->reply.pending) {
        this->source_->cancel_library_listing();
        this->listing_ = nullptr;
      }
      uint8_t waiting = 0;
      if (job->state.compare_exchange_strong(waiting, 1)) {
        xSemaphoreGive(job->done);
        this->page_answered_ = true;
      } else {
        delete job;  // nobody is waiting for it any more
      }
    }
  }
  if (this->source_->recording_active() && this->source_->recording_idle_ms() > UPLOAD_QUIET_MS) this->source_->recording_abort_page();
  if (const uint32_t left = this->up_stack_left_.exchange(0); left != 0)
    ESP_LOGD(TAG, "A recording was taken; the web server's task had %u bytes of stack to spare", static_cast<unsigned>(left));
#ifdef USE_HATCH_WEB_SETUP
  this->setup_loop_();
#endif
  if (this->starter_ring_ && !this->starter_checked_ && millis() > 12000u) this->starter_ring_once_();
  // The address on the clock, for a Hatch nobody's Home Assistant looks after: once it has been on the Wi-Fi for ten
  // seconds (not before half a minute after the start), and again whenever the address is another one. A Hatch
  // that is given its Wi-Fi on the set-up page joins minutes after it started: it shows the address then.
  if (this->address_at_start_ && !this->ha_seen_ && static_cast<uint32_t>(millis() - this->address_checked_) >= 2000) {
    this->address_checked_ = millis();
    const bool connected = wifi::global_wifi_component != nullptr && wifi::global_wifi_component->is_connected();
    if (!connected) {
      this->connected_since_ = 0;
    } else if (this->connected_since_ == 0) {
      this->connected_since_ = millis() | 1;
    } else if (millis() > ADDRESS_AT_MS && static_cast<uint32_t>(millis() - this->connected_since_) >= 10000) {
      const std::string ip = this->net().ip;
      if (!ip.empty() && ip != this->address_shown_) {
        this->address_shown_ = ip;
        this->display_->show_scrolling_text_once(ip);
      }
    }
  }
}

// Through the page's own request code, so what is kept is exactly what the page would have saved.
void HatchWeb::starter_ring_once_() {
  this->starter_checked_ = true;
  auto marker = global_preferences->make_preference<uint8_t>(STARTER_KEY);
  uint8_t done = 0;
  if (marker.load(&done) && done == 1) return;
  if (this->controller_->ring_count() == 0 && !this->ha_seen_) {
    static const char *const ITEMS[] = {
        R"({"op":"ring_save","name":"White noise","step":{"on":true,"rgbw":[255,169,0,0],"b":20,"vol":30,"uri":"hatch-library:///Rest_Sounds/wav/003_pinknoise16.wav"}})",
        R"({"op":"ring_save","name":"Ocean","step":{"on":true,"rgbw":[0,235,255,0],"b":20,"vol":50,"uri":"hatch-library:///Sleep_Sounds/Crashing_Ocean_Waves_20210412.wav"}})",
        R"({"op":"ring_save","name":"Lullaby","step":{"on":true,"rgbw":[255,0,0,0],"b":10,"vol":25,"uri":"hatch-library:///Rest_Sounds/wav/011_brahms16.wav"}})",
        R"({"op":"ring_save","name":"Night light","step":{"on":true,"rgbw":[0,0,0,255],"b":40,"vol":0,"uri":""}})",
    };
    int kept = 0;
    for (const char *item : ITEMS) kept += this->api_.handle(Request{true, "/api/do", "", item, false}).status == 200;
    ESP_LOGI(TAG, "A new Hatch: %d starter items on the touch ring", kept);
  }
  done = 1;
  marker.save(&done);
}
void HatchWeb::say_(const char *name, bool by_button) {
  if (!this->voice_ || this->player_ == nullptr) return;
  const bool spoken_on = this->voice_switch_ == nullptr || this->voice_switch_->state;
  const bool playing = this->player_->state == media_player::MEDIA_PLAYER_STATE_PLAYING;
  if (!voice::may_say(name, by_button, spoken_on, playing)) return;
  // Over a sound from the card: the controller keeps it and brings it back after the line, at its own volume.
  const bool comes_back = playing && this->controller_->give_way_to_line();
  // Once, at a volume that is heard without startling; the Hatch's own volume comes back when the line is over.
  this->player_->make_call().set_command(media_player::MEDIA_PLAYER_COMMAND_REPEAT_OFF).perform();
  if (!voice::own_volume_suits(this->player_->volume)) {
    if (!comes_back && this->volume_back_at_ == 0) {
      this->volume_back_ = this->player_->volume;
      this->volume_back_at_ = (millis() + 3500u) | 1u;
    }
    this->player_->make_call().set_volume(voice::MIDDLING).perform();
  }
  this->player_->make_call().set_media_url(std::string("hatch-voice://") + name).perform();
}
// A restart inside a spoken line's few seconds (leaving travel mode or Bluetooth mode): the Hatch's own volume is
// put back first, because the player keeps its volume through a restart.
void HatchWeb::on_safe_shutdown() { guard_restart_asked(rtc_boot_guard); }
void HatchWeb::on_shutdown() {
  if (this->volume_back_at_ == 0 || this->player_ == nullptr) return;
  this->volume_back_at_ = 0;
  this->player_->make_call().set_volume(this->volume_back_).perform();
}
void HatchWeb::start_over(bool by_button) {
  if (this->start_over_at_ != 0) return;
  // Forgotten at once: with the power button held, the power chip cuts the power by itself a few seconds on (the
  // rc4 hold said "starting over" and then came back with everything still there). The words and the restart follow.
  global_preferences->reset();
  if (this->forget_stock_) this->forget_stock_data_();
#ifdef USE_HATCH_WEB_TRAVEL
  this->travel_.forget();   // (the restart brings the Wi-Fi back up)
#endif
  this->say_("new", by_button);
  this->volume_back_at_ = 0;   // nothing of the volume it had is written again after the forgetting
  ESP_LOGW(TAG, "Forgetting everything kept on this Hatch and starting as new");
  this->display_->show_text_overlay("nEW", 0);
  this->start_over_at_ = (millis() + (this->voice_ ? 2500u : 1500u)) | 1u;
}
// Starting over also forgets what the original firmware kept in the settings store: a Hatch handed on carries
// nobody's network. Every namespace of the original's but NVSC is erased whole; in NVSC only the household's keys
// (stock_store.h: its networks, time zone, night light, display), so that who the Hatch is to its maker's service
// stays: nothing here can make that again. Nothing of the original's is touched at an ordinary start.
bool HatchWeb::stock_identity() {
  nvs_iterator_t it = nullptr;
  const bool there = nvs_entry_find(NVS_DEFAULT_PART_NAME, stock::NAMESPACE, NVS_TYPE_ANY, &it) == ESP_OK;
  nvs_release_iterator(it);
  return there;
}
namespace {
struct StockKeys {
  nvs_handle_t handle;
  bool erase(const char *key) { return nvs_erase_key(handle, key) == ESP_OK; }
};
}  // namespace
void HatchWeb::forget_stock_data_() {
  std::vector<std::string> names;
  nvs_iterator_t it = nullptr;
  esp_err_t err = nvs_entry_find(NVS_DEFAULT_PART_NAME, nullptr, NVS_TYPE_ANY, &it);
  while (err == ESP_OK) {
    nvs_entry_info_t info;
    nvs_entry_info(it, &info);
    const std::string ns = info.namespace_name;
    if (ns != "esphome" && ns != "phy" && ns != stock::NAMESPACE && std::find(names.begin(), names.end(), ns) == names.end()) names.push_back(ns);
    err = nvs_entry_next(&it);
  }
  nvs_release_iterator(it);
  for (const auto &ns : names) {
    nvs_handle_t handle;
    if (nvs_open(ns.c_str(), NVS_READWRITE, &handle) != ESP_OK) continue;
    nvs_erase_all(handle);
    nvs_commit(handle);
    nvs_close(handle);
    ESP_LOGW(TAG, "Erased what an earlier firmware kept under '%s'", ns.c_str());
  }
  // Only where the original's namespace is there: opening it for writing would make it.
  StockKeys keys{};
  if (this->stock_identity() && nvs_open(stock::NAMESPACE, NVS_READWRITE, &keys.handle) == ESP_OK) {
    const int gone = stock::forget_household(keys);
    nvs_commit(keys.handle);
    nvs_close(keys.handle);
    ESP_LOGW(TAG, "Erased %d of a household's settings the original firmware kept; the rest of '%s' stays", gone, stock::NAMESPACE);
  }
}
#ifdef HATCH_WEB_STOCK_SELFTEST
// A check for a test build only (-DHATCH_WEB_STOCK_SELFTEST), on a Hatch whose settings store has NOTHING of the
// original's: writes every key the original keeps under made-up values, runs the same forgetting as starting over,
// reads what is left, and erases all it wrote. It refuses on a Hatch that still has the original's namespace.
void HatchWeb::stock_selftest_() {
  std::string told;
  nvs_handle_t handle;
  if (this->stock_identity()) {
    told = "REFUSED: this Hatch has the original's namespace; nothing written";
  } else if (nvs_open(stock::NAMESPACE, NVS_READWRITE, &handle) != ESP_OK) {
    told = "FAILED: the namespace could not be opened";
  } else {
    const uint8_t blob[31] = {0x5e, 0x1f};
    size_t wrote = 0;
    for (const char *k : stock::HOUSEHOLD) wrote += nvs_set_str(handle, k, "self-test") == ESP_OK;
    for (const char *k : stock::KEPT) wrote += (k[0] == 'P' ? nvs_set_blob(handle, k, blob, sizeof(blob)) : nvs_set_u32(handle, k, 7)) == ESP_OK;
    nvs_set_str(handle, "LATER", "unknown");
    nvs_commit(handle);
    nvs_close(handle);
    this->forget_stock_data_();
    std::vector<std::string> left;
    nvs_iterator_t it = nullptr;
    esp_err_t err = nvs_entry_find(NVS_DEFAULT_PART_NAME, stock::NAMESPACE, NVS_TYPE_ANY, &it);
    while (err == ESP_OK) {
      nvs_entry_info_t info;
      nvs_entry_info(it, &info);
      left.emplace_back(info.key);
      err = nvs_entry_next(&it);
    }
    nvs_release_iterator(it);
    size_t right = 0, household_left = 0;
    for (const auto &k : left) household_left += stock::household(k.c_str());
    for (const char *k : stock::KEPT) right += std::find(left.begin(), left.end(), k) != left.end();
    const bool later = std::find(left.begin(), left.end(), "LATER") != left.end();
    uint32_t value = 0;
    size_t size = 0;
    bool whole = nvs_open(stock::NAMESPACE, NVS_READWRITE, &handle) == ESP_OK;
    whole = whole && nvs_get_u32(handle, "CERT_VALID", &value) == ESP_OK && value == 7 && nvs_get_blob(handle, "PRV", nullptr, &size) == ESP_OK && size == sizeof(blob);
    nvs_erase_all(handle);
    nvs_commit(handle);
    nvs_close(handle);
    const bool ok = wrote == std::size(stock::HOUSEHOLD) + std::size(stock::KEPT) && household_left == 0 && right == std::size(stock::KEPT) &&
                    later && whole && left.size() == std::size(stock::KEPT) + 1 && !this->stock_identity();
    char line[200];
    snprintf(line, sizeof(line), "%s: wrote %u, left %u (household's %u, the Hatch's %u of %u, unknown key %s, values %s), cleaned up %s", ok ? "OK" : "FAILED",
             static_cast<unsigned>(wrote), static_cast<unsigned>(left.size()), static_cast<unsigned>(household_left), static_cast<unsigned>(right),
             static_cast<unsigned>(std::size(stock::KEPT)), later ? "kept" : "GONE", whole ? "whole" : "CHANGED", this->stock_identity() ? "NO" : "yes");
    told = line;
  }
  this->set_interval("stock_selftest", 10000, [told]() { ESP_LOGW(TAG, "Stock store self-test %s", told.c_str()); });
}
#endif
}  // namespace esphome::hatch_web
#endif  // USE_ESP32
