// When the Hatch speaks: the set-up's lines whatever the switch says but never over something that plays; every
// other line only for a button on the Hatch and with "Spoken messages" on, and then whatever plays.
#include "voice.h"

#include <cassert>
#include <cstdio>
#include <initializer_list>

using namespace esphome::hatch_web;

int main() {
  const char *const OTHERS[] = {"new", "travel_on", "travel_off", "bluetooth_on", "bluetooth_off", "changes_on"};
  for (const char *line : voice::SETUP_LINES) {
    assert(voice::setup_line(line));
    for (const bool by_button : {false, true}) for (const bool on : {false, true}) {
      assert(voice::may_say(line, by_button, on, false));    // set-up: whatever the switch says
      assert(!voice::may_say(line, by_button, on, true));    // but never over a sound
    }
  }
  for (const char *line : OTHERS) {
    assert(!voice::setup_line(line));
    assert(voice::may_say(line, true, true, false));         // a button, the switch on, nothing playing
    assert(!voice::may_say(line, false, true, false));       // asked from the page, Home Assistant, or by itself
    assert(!voice::may_say(line, true, false, false));       // "Spoken messages" off
    assert(voice::may_say(line, true, true, true));          // over whatever plays: it was asked for at the Hatch
    assert(!voice::may_say(line, false, true, true) && !voice::may_say(line, true, false, true));
    assert(!voice::may_say(line, false, false, false) && !voice::may_say(line, false, false, true));
  }
  assert(!voice::setup_line("") && !voice::setup_line("ready2") && !voice::may_say("no such line", false, true, false));
  // The Hatch's own volume serves between the two bounds, both included.
  assert(voice::own_volume_suits(0.3f) && voice::own_volume_suits(0.45f) && voice::own_volume_suits(0.6f));
  assert(!voice::own_volume_suits(0.29f) && !voice::own_volume_suits(0.61f) && !voice::own_volume_suits(0.0f) && !voice::own_volume_suits(1.0f));
  assert(voice::own_volume_suits(voice::MIDDLING));
  std::puts("voice ok");
  return 0;
}
