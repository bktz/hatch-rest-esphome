#pragma once
// When the Hatch speaks one of its lines (hatch-voice://<name>). Pure: tests/host/hatch_web/voice_test.cpp.
//
// A Hatch stands in a bedroom, so it never speaks by itself: not for a schedule, an update, a time limit, a lost
// network, nor for anything asked from its page or from Home Assistant. It speaks
//   - while it is being set up (a Hatch with no network of its people's has no settings of theirs either): these
//     lines come at the Hatch's own moment, so never over something that is playing; and
//   - in answer to a button on the Hatch itself, when "Spoken messages" is on: whatever plays. A sound from the
//     card gives way to the line and goes on afterwards from where it was (hatch_plus/interlude.h).
#include <cstring>

namespace esphome::hatch_web::voice {

inline constexpr const char *const SETUP_LINES[] = {"ready", "saved", "joined", "joined_address", "failed"};

inline bool setup_line(const char *name) {
  for (const char *line : SETUP_LINES)
    if (std::strcmp(line, name) == 0) return true;
  return false;
}

inline bool may_say(const char *name, bool by_button, bool spoken_on, bool playing) {
  if (setup_line(name)) return !playing;
  return by_button && spoken_on;
}

// The volume a line is spoken at: the Hatch's own when that is heard without startling, else a middling one
// (and the Hatch's own is put back afterwards).
inline constexpr float QUIETEST = 0.3f, LOUDEST = 0.6f, MIDDLING = 0.45f;
inline bool own_volume_suits(float volume) { return volume >= QUIETEST && volume <= LOUDEST; }

}  // namespace esphome::hatch_web::voice
