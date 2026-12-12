#pragma once
// A spoken line over a sound from the card: the sound gives way to the line and goes on afterwards from where it
// was. The line itself is played by whoever speaks (hatch_web's say); this keeps what gave way and says when it is
// to come back. Pure: tests/host/hatch_plus/interlude_test.cpp runs it inside the controller.
#include <cstdint>
#include <string>

namespace esphome::hatch_plus {
inline constexpr const char *LINE_SCHEME = "hatch-voice://";
inline bool line_uri(const std::string &uri) { return uri.compare(0, 14, LINE_SCHEME) == 0; }

class Interlude {
 public:
  enum class Do : uint8_t { NOTHING, BRING_BACK, SEEK };
  static constexpr uint32_t START_MS = 4000;     // a line that has not begun by then is not coming
  static constexpr uint32_t LONGEST_MS = 12000;  // no line is longer than this
  static constexpr uint32_t GAP_MS = 200;        // the player between two sounds is not yet the line's end
  static constexpr uint32_t RETURN_MS = 8000;    // the sound has this long to be heard again and taken to its place

  bool on() const { return stage_ != Stage::OFF; }
  const std::string &uri() const { return uri_; }
  float volume() const { return volume_; }
  bool repeat() const { return repeat_; }
  uint32_t position_ms() const { return position_ms_; }
  // The count of sound changes the controller had made when the line began: one more by the time the sound is to
  // come back means someone chose or stopped a sound meanwhile, and theirs stands.
  uint32_t changes() const { return changes_; }

  void begin(const std::string &uri, float volume, bool repeat, int32_t position_ms, uint32_t changes, uint32_t now) {
    uri_ = uri;
    volume_ = volume;
    repeat_ = repeat;
    position_ms_ = position_ms > 0 ? static_cast<uint32_t>(position_ms) : 0;
    changes_ = changes;
    stage_ = Stage::LINE;
    heard_ = quiet_ = false;
    begun_ = now;
  }
  void end() { stage_ = Stage::OFF; }
  // The sound was taken to its place (or cannot be).
  void sought() { position_ms_ = 0; }
  // `line`: the player plays a spoken line now. `back`: it plays the sound that gave way.
  Do tick(bool line, bool back, uint32_t now) {
    if (stage_ == Stage::LINE) {
      if (line) {
        heard_ = true;
        quiet_ = false;
      } else if (!quiet_) {
        quiet_ = true;
        quiet_since_ = now;
      }
      const bool over = heard_ && !line && now - quiet_since_ >= GAP_MS;
      if (!over && !(!heard_ && now - begun_ >= START_MS) && now - begun_ < LONGEST_MS) return Do::NOTHING;
      stage_ = Stage::RETURNING;
      begun_ = now;
      return Do::BRING_BACK;
    }
    if (stage_ == Stage::RETURNING) {
      if (now - begun_ >= RETURN_MS) {
        stage_ = Stage::OFF;
      } else if (back) {
        if (position_ms_ != 0) return Do::SEEK;
        stage_ = Stage::OFF;
      }
    }
    return Do::NOTHING;
  }

 private:
  enum class Stage : uint8_t { OFF, LINE, RETURNING };
  Stage stage_{Stage::OFF};
  std::string uri_;
  float volume_{0};
  bool repeat_{false}, heard_{false}, quiet_{false};
  uint32_t position_ms_{0}, changes_{0}, begun_{0}, quiet_since_{0};
};
}  // namespace esphome::hatch_plus
