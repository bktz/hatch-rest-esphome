#pragma once
// What the Hatch's own web page keeps through restarts: the records and the keys they are kept under. A record's
// size and meaning stay as they are (a Hatch that is updated must still read what it kept).
#include "api_types.h"
#include <cstdint>

namespace esphome::hatch_web {

// What the page's people set on it, kept through restarts.
constexpr uint32_t SAVED_KEY = 0x48574231;  // HWB1
struct Saved {
  uint32_t version{1};
  char label[33]{};
  Zone zone{};
};
constexpr uint32_t BROWSER_PASSWORD_KEY = 0x48425031;  // HBP1
// The set-up Wi-Fi's password this unit made for itself (see setup_ap_password: generated).
constexpr uint32_t AP_PASSWORD_KEY = 0x48415031;  // HAP1
constexpr uint32_t OTA_PASSWORD_KEY = 0x484F5031;  // HOP1
// A network on trial for one start. pending: 0 none; 1 given on the set-up screen; 2 that one could not be joined
// (the set-up screen says which); 3 one the original firmware kept, tried by itself (stock_wifi.h).
constexpr uint32_t JOIN_KEY = 0x484A4E31;  // HJN1
struct JoinTry {
  uint8_t version;
  uint8_t pending;
  char ssid[33];
};
// How far a Hatch is with the networks the original firmware kept (stock_wifi.h): how many were tried, or DONE.
constexpr uint32_t STOCK_WIFI_KEY = 0x48535731;  // HSW1
struct StockWifiTry {
  uint8_t version{1};
  uint8_t next{0};
  uint8_t spare[2]{};
};
constexpr uint32_t STARTER_KEY = 0x48535231;  // HSR1
// Where ESPHome's Wi-Fi keeps a network given while running, when the firmware has none of its own (its fixed key
// for that case). Read for the home network's name; written over with something of another size to forget it.
constexpr uint32_t ESPHOME_WIFI_KEY = 88491487UL;
// Travel mode (travel.h): on or off, and whether leaving it by itself is armed.
constexpr uint32_t TRAVEL_KEY = 0x48545631;  // HTV1
struct TravelKept {
  uint8_t version{1};
  uint8_t on{0};
  uint8_t armed{0};
  uint8_t spare{0};
};
struct OtaPassword {
  uint32_t version{1};
  char value[17]{};  // 16 letters and digits
};
struct ApPassword {
  uint32_t version{1};
  char value[9]{};  // 8 digits
};
struct BrowserPassword {
  uint32_t version{1};
  char value[64]{};
};

}  // namespace esphome::hatch_web
