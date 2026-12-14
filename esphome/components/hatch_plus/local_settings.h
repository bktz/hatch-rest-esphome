#pragma once

#include <cstdint>

namespace esphome::hatch_plus {

enum class LocalMode : uint8_t { MANUAL, WINDOW, ACTIVE, IDLE };

struct LocalRule {
  LocalMode mode{LocalMode::MANUAL};
  uint8_t days{127};
  uint16_t start{0};
  uint16_t end{0};
};

constexpr uint32_t LOCAL_SETTINGS_VERSION = 1;
constexpr uint32_t LOCAL_SETTINGS_KEY = 0x484c4331;  // HLC1

struct LocalSettings {
  uint32_t version{LOCAL_SETTINGS_VERSION};
  LocalRule clock{};
  LocalRule lock{};
  uint8_t clock_24h{0};
  uint8_t alarms_enabled{1};
};

// What each button is set to (input.h): two bits a button, in the order of BUTTON_JOB_NAMES. `no_act`: the button
// does not change the Hatch ("Control Hatch" off); `no_tell`: its taps and holds are not sent on ("Sent to Home
// Assistant" off). A record of its own, so that a Hatch that has the settings above from an earlier version reads
// them as they are.
constexpr uint32_t BUTTON_JOBS_VERSION = 2;
constexpr uint32_t BUTTON_JOBS_KEY = 0x48424a32;  // HBJ2
constexpr const char *BUTTON_JOB_NAMES[] = {"touch", "volume_up", "volume_down", "night_light", "brightness_up", "brightness_down"};
constexpr int BUTTON_JOB_COUNT = sizeof(BUTTON_JOB_NAMES) / sizeof(BUTTON_JOB_NAMES[0]);
struct ButtonJobs {
  uint32_t version{BUTTON_JOBS_VERSION};
  uint32_t no_act{0};
  uint32_t no_tell{0};
};
inline bool valid_button_jobs(const ButtonJobs &jobs) {
  return jobs.version == BUTTON_JOBS_VERSION && jobs.no_act < (1u << BUTTON_JOB_COUNT) && jobs.no_tell < (1u << BUTTON_JOB_COUNT);
}

inline bool valid_local_rule(const LocalRule &rule) {
  return rule.mode <= LocalMode::IDLE && rule.days > 0 && rule.days <= 127 &&
         rule.start < 1440 && rule.end < 1440 &&
         (rule.mode != LocalMode::WINDOW || rule.start != rule.end);
}

inline bool assign_local_rule(LocalRule &rule, int mode, int days, int start, int end) {
  if (mode < 0 || mode > static_cast<int>(LocalMode::IDLE) || days < 1 || days > 127 ||
      start < 0 || start >= 1440 || end < 0 || end >= 1440) return false;
  const LocalRule candidate{static_cast<LocalMode>(mode), static_cast<uint8_t>(days),
                            static_cast<uint16_t>(start), static_cast<uint16_t>(end)};
  if (!valid_local_rule(candidate)) return false;
  rule = candidate;
  return true;
}

inline bool valid_local_settings(const LocalSettings &settings) {
  return settings.version == LOCAL_SETTINGS_VERSION && settings.clock_24h <= 1 && settings.alarms_enabled <= 1 &&
         valid_local_rule(settings.clock) && valid_local_rule(settings.lock) && settings.lock.mode != LocalMode::IDLE;
}

inline bool local_window_active(const LocalRule &rule, int day, int minute) {
  if (day < 1 || day > 7 || minute < 0 || minute >= 1440) return false;
  const bool today = (rule.days & (1u << (day - 1))) != 0;
  if (rule.start < rule.end) return today && minute >= rule.start && minute < rule.end;
  const bool yesterday = (rule.days & (1u << ((day + 5) % 7))) != 0;
  return (today && minute >= rule.start) || (yesterday && minute < rule.end);
}

inline bool show_local_clock(const LocalRule &rule, int day, int minute, bool active) {
  switch (rule.mode) {
    case LocalMode::WINDOW:
      // Show the missing-time indication until a time source is available.
      return day == 0 || local_window_active(rule, day, minute);
    case LocalMode::ACTIVE: return active;
    case LocalMode::IDLE: return !active;
    default: return true;
  }
}

// What locks the buttons by itself: a routine that asks for it, the rule's time window, the rule's "while light or
// sound is on".
constexpr uint8_t LOCK_BY_ROUTINE = 1, LOCK_BY_WINDOW = 2, LOCK_BY_ACTIVE = 4;
inline uint8_t local_lock_causes(const LocalRule &rule, int day, int minute, bool active, bool routine_lock) {
  return (routine_lock ? LOCK_BY_ROUTINE : 0) |
         (rule.mode == LocalMode::WINDOW && local_window_active(rule, day, minute) ? LOCK_BY_WINDOW : 0) |
         (rule.mode == LocalMode::ACTIVE && active ? LOCK_BY_ACTIVE : 0);
}
inline bool local_child_lock(const LocalRule &rule, int day, int minute, bool active, bool manual) {
  return manual || local_lock_causes(rule, day, minute, active, false) != 0;
}

// Child Lock: on by hand, or by one of the causes above. Someone who unlocks while a cause holds lifts that cause
// until it is over: the window's lock is off until the next window begins, a routine's until the routine ends.
struct ChildLock {
  bool manual{false};
  uint8_t lifted{0};
  // Someone asks for locked or unlocked. `on`: the lock is on at that moment (an "unlocked" that changes nothing,
  // such as a switch put back to off at a start, lifts nothing).
  void ask(bool locked, uint8_t causes, bool on) {
    manual = locked;
    if (locked) lifted = 0;
    else if (on) lifted = causes;
  }
  // The lock by hand alone (Home Assistant's switch, which is also put back to what it was at every start): taking
  // it off lifts nothing of what the Hatch locks by itself.
  void hand(bool locked) {
    manual = locked;
    if (locked) lifted = 0;
  }
  // Whether the lock is on while `causes` hold. A lifted cause that is over is forgotten here, so call it at every
  // change.
  bool on(uint8_t causes) {
    lifted &= causes;
    return manual || (causes & ~lifted) != 0;
  }
};

}  // namespace esphome::hatch_plus
