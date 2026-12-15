#pragma once

#include <cstdint>

namespace esphome::hatch_bluetooth {

// Only postpone optional searches for a better access point while audio uses the
// radio. Leave an in-progress scan, association and link recovery to Wi-Fi.
class PlaybackRoamingGuard {
 public:
  template<typename Wifi> void update(Wifi &wifi, bool sending, uint32_t now) {
    if (!wifi.is_connected()) {
      this->release(wifi);
    } else if (sending) {
      this->last_audio_ms_ = now;
      if (!this->held_) {
        wifi.request_roaming_suppression();
        this->held_ = true;
      }
    } else if (this->held_ && now - this->last_audio_ms_ >= 2000) {
      // Avoid starting a scan in the short pause between tracks.
      this->release(wifi);
    }
  }

  template<typename Wifi> void release(Wifi &wifi) {
    if (this->held_) {
      wifi.release_roaming_suppression();
      this->held_ = false;
    }
  }

  bool held() const { return this->held_; }

 private:
  uint32_t last_audio_ms_{0};
  bool held_{false};
};

}  // namespace esphome::hatch_bluetooth
