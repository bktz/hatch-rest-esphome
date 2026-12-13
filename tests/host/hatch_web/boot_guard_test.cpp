// The web page's way out after starts that do not last (boot_guard.h).
#include "boot_guard.h"
#include <cassert>
#include <cstdio>
#include <cstring>
using namespace esphome::hatch_web;

int main() {
  BootGuard g;
  std::memset(&g, 0xA5, sizeof(g));              // whatever the memory held after a power cut
  assert(!guard_valid(g));
  assert(guard_begin(g, true) && guard_valid(g) && g.count == 1);   // plugged in: the page starts
  guard_survived(g);
  assert(g.count == 0 && guard_valid(g));
  // an update, the Restart button: each start lasts, so it never counts up
  for (int i = 0; i < 20; i++) { assert(guard_begin(g, false) && g.count == 1); guard_survived(g); }
  // three starts in a row that end early: the fourth leaves the page off, and so does every one after it
  assert(guard_begin(g, false) && g.count == 1);
  assert(guard_begin(g, false) && g.count == 2);
  assert(guard_begin(g, false) && g.count == 3);
  assert(!guard_begin(g, false) && g.count == 4);
  assert(!guard_begin(g, false) && !guard_begin(g, false));
  // with the page off the Hatch stays up: the count is cleared, and the start after that tries the page again
  guard_survived(g);
  assert(guard_begin(g, false) && g.count == 1);
  // restarts that were asked for, each within the minute (into Bluetooth mode, out of it, out of travel mode, ...):
  // none of them counts, and the page starts every time
  guard_restart_asked(g);
  for (int i = 0; i < 8; i++) { assert(guard_begin(g, false) && g.count == 1); guard_restart_asked(g); }
  // ... and they do not hide starts that end by themselves: three of those in a row after them still leave it off
  assert(guard_begin(g, false) && guard_begin(g, false) && guard_begin(g, false) && !guard_begin(g, false));
  guard_survived(g);
  // unplugging it and plugging it in again always gives the page another chance
  guard_set(g, 9);
  assert(guard_begin(g, true) && g.count == 1);
  // a note that is noise (wrong check) counts as none, also after a restart that was not a power cut
  guard_set(g, 5); g.check ^= 1;
  assert(!guard_valid(g) && guard_begin(g, false) && g.count == 1);
  guard_set(g, 5); g.magic = 0;
  assert(guard_begin(g, false) && g.count == 1);
  std::memset(&g, 0, sizeof(g));
  assert(!guard_valid(g) && guard_begin(g, false) && g.count == 1);
  std::puts("boot guard ok");
  return 0;
}
