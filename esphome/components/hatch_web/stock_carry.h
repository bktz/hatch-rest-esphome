#pragma once
// A Hatch that has just been given this firmware joins the Wi-Fi it was on with the original firmware, by itself:
// before ESPHome's Wi-Fi starts, the network the original would try first is put where ESPHome keeps a network
// given while running, on trial for this start (hatch_web_setup.cpp decides: joined, or forgotten after a minute
// and a quarter and the next one tried at the next start). The rules: stock_wifi.h. Nothing of the original's is
// written or erased here.
#include "esphome/core/component.h"
#include "esphome/core/defines.h"
#ifdef USE_HATCH_WEB_STOCK_WIFI

namespace esphome::hatch_web {

class StockWifi : public Component {
 public:
  // Ahead of ESPHome's Wi-Fi, which reads the kept network when it starts.
  float get_setup_priority() const override { return setup_priority::WIFI + 10.0f; }
  void setup() override;
};

}  // namespace esphome::hatch_web
#endif
