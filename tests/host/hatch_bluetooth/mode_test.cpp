// Which mode the Hatch starts in (components/hatch_bluetooth/mode.h): Bluetooth only when it was asked for just
// before a restart, and only for that one start.
#include "mode.h"
#include "pcm.h"
#include "roaming.h"
#include <algorithm>
#include <cassert>
#include <cstring>
#include <initializer_list>
#include <string>
using namespace esphome::hatch_bluetooth;
int main() {
  {  // Postpone only optional roaming checks. Leave an in-progress scan and other holders alone.
    struct Station {
      bool connected{false};
      int holds{1};  // a different component already holds its own request
      bool scanning{true};
      bool is_connected() const { return connected; }
      void request_roaming_suppression() { ++holds; }
      void release_roaming_suppression() { --holds; }
    } station;
    PlaybackRoamingGuard guard;
    guard.update(station, true, 0);
    assert(!guard.held() && station.holds == 1);
    station.connected = true;
    guard.update(station, false, 1);
    assert(station.holds == 1);
    guard.update(station, true, 2);
    assert(station.scanning && guard.held() && station.holds == 2);
    station.scanning = false;
    for (uint32_t t = 3; t <= 400000; ++t) guard.update(station, true, t);
    assert(station.holds == 2);
    guard.update(station, false, 401999);
    assert(guard.held());
    guard.update(station, true, 402000);
    guard.update(station, false, 403000);
    assert(station.holds == 2);
    guard.update(station, false, 404000);
    assert(!guard.held() && station.holds == 1);
    guard.update(station, true, 405000);
    station.connected = false;
    guard.update(station, true, 405001);
    guard.update(station, true, 405002);
    assert(!guard.held() && station.holds == 1);
    station.connected = true;
    guard.update(station, true, 0xfffffff0u);
    guard.update(station, false, 1983);
    assert(guard.held() && station.holds == 2);
    guard.update(station, false, 1984);
    assert(!guard.held() && station.holds == 1);
  }
  {  // FreeRTOS keeps one byte free. A full queue must still end on a stereo frame.
    static_assert(pcm_storage_bytes(65536) == 65537);
    static_assert(pcm_storage_bytes(65535) == 65533);
    static_assert(pcm_bytes(3) == 0 && pcm_bytes(7) == 4);
    for (size_t requested : {8192u, 8193u, 65535u, 65536u, 131072u, 1048576u}) {
      const size_t capacity = pcm_storage_bytes(requested) - 1;
      assert(capacity <= requested && requested - capacity < 4);
      // Fill to the limit, repeatedly read chunks and discard the excess on overrun.
      size_t queued = capacity - 4;
      for (size_t input : {512u, 4096u, 1024u, 2048u, 4096u}) {
        const size_t accepted = std::min(pcm_bytes(input), capacity - queued);
        assert(accepted % 4 == 0);
        queued += accepted;
        assert(queued % 4 == 0);
        queued -= std::min(queued, size_t{2048});
      }
    }
  }
  {  // Nothing asked: normal, after a restart and after a power-on.
    ModeNote n{0, 0};
    assert(take(n, false) == Mode::NORMAL && take(n, true) == Mode::NORMAL);
  }
  {  // Asked, then a restart: Bluetooth, once. The start after that is normal again, whatever ended the first.
    ModeNote n{0, 0};
    ask_for_bluetooth(n);
    assert(take(n, false) == Mode::BLUETOOTH);
    assert(n.magic == 0 && n.check == 0);
    assert(take(n, false) == Mode::NORMAL);
  }
  {  // Asked, then the power went: normal (the memory means nothing after a power-on), and the note is gone.
    ModeNote n{0, 0};
    ask_for_bluetooth(n);
    assert(take(n, true) == Mode::NORMAL && n.magic == 0);
    assert(take(n, false) == Mode::NORMAL);
  }
  {  // Whatever happens to be in that memory is not a request: both words must be right.
    for (ModeNote n : {ModeNote{MODE_MAGIC, 0}, ModeNote{0, ~MODE_MAGIC}, ModeNote{0xffffffff, 0xffffffff}, ModeNote{MODE_MAGIC, MODE_MAGIC},
                       ModeNote{0x12345678, ~0x12345678u}, ModeNote{~MODE_MAGIC, MODE_MAGIC}}) {
      assert(take(n, false) == Mode::NORMAL);
      assert(n.magic == 0 && n.check == 0);  // and it is wiped either way
    }
  }
  {  // Asked and then taken back (the button pressed in Bluetooth mode): normal.
    ModeNote n{0, 0};
    ask_for_bluetooth(n); forget(n);
    assert(take(n, false) == Mode::NORMAL);
    // Asked for with the Hatch's own button: Bluetooth mode, and the start knows it was the button. Asked for any
    // other way, after a power cut, or with the note damaged: not the button.
    bool button = true;
    ask_for_bluetooth(n);
    assert(take(n, false, &button) == Mode::BLUETOOTH && !button);
    ask_for_bluetooth(n, true);
    assert(take(n, false, &button) == Mode::BLUETOOTH && button && n.magic == 0);
    assert(take(n, false, &button) == Mode::NORMAL && !button);
    ask_for_bluetooth(n, true);
    assert(take(n, true, &button) == Mode::NORMAL && !button);
    ask_for_bluetooth(n, true); n.check ^= 1;
    assert(take(n, false, &button) == Mode::NORMAL && !button);
    n.magic = 0x12345678; n.check = ~n.magic;
    assert(take(n, false, &button) == Mode::NORMAL && !button);
  }
  // The sample rate a phone picked, from the codec's 4-bit field.
  assert(sbc_sample_rate(0x1) == 48000 && sbc_sample_rate(0x2) == 44100 && sbc_sample_rate(0x4) == 32000 && sbc_sample_rate(0x8) == 16000);
  assert(sbc_sample_rate(0) == 0 && sbc_sample_rate(0x3) == 48000);
  // Volume in step with the phone: its 0-127 and the Hatch's 0-1, there and back.
  assert(volume_for_phone(0.0f) == 0 && volume_for_phone(1.0f) == 127 && volume_for_phone(2.0f) == 127 && volume_for_phone(-1.0f) == 0);
  assert(volume_from_phone(0) == 0.0f && volume_from_phone(127) == 1.0f && volume_from_phone(200) == 1.0f);
  for (int steps = 0; steps <= 127; steps++) assert(volume_for_phone(volume_from_phone(static_cast<uint8_t>(steps))) == steps);
  for (int pct = 0; pct <= 100; pct++) {  // a Hatch volume in whole percent comes back within half a phone step
    const float v = pct / 100.0f, back = volume_from_phone(volume_for_phone(v));
    assert(back > v - 0.004f && back < v + 0.004f);
  }
  // Going back to the last phone: at 2 s, then every 10 s, six tries, then no more.
  assert(!reconnect_due(1999, 0) && reconnect_due(2000, 0) && !reconnect_due(2000, 1) && !reconnect_due(11999, 1) && reconnect_due(12000, 1));
  assert(reconnect_due(52000, 5) && !reconnect_due(3600000, 6) && !reconnect_due(3600000, 200));
  {
    const uint8_t none[6] = {0, 0, 0, 0, 0, 0}, blank[6] = {0xff, 0xff, 0xff, 0xff, 0xff, 0xff}, phone[6] = {0x3c, 0x22, 0xfb, 0x01, 0x02, 0x03};
    assert(!known_phone(none) && !known_phone(blank) && known_phone(phone));
  }
  // A title for the clock: printable characters only, spaces squeezed and trimmed, cut at the limit.
  {
    char out[49];
    const auto title = [&out](const char *text, int limit = 48) {
      const int n = title_for_clock(reinterpret_cast<const uint8_t *>(text), static_cast<int>(std::strlen(text)), out, limit);
      assert(n == static_cast<int>(std::strlen(out)));
      return std::string(out);
    };
    assert(title("Twinkle Twinkle") == "Twinkle Twinkle");
    assert(title("  Row,   row  your boat  ") == "Row, row your boat");
    assert(title("Caf\xc3\xa9 \xf0\x9f\x8e\xb5 song") == "Caf song");          // accents and emoji are left out
    assert(title("\xe6\x97\xa5\xe6\x9c\xac") == "");                          // nothing printable: nothing shown
    assert(title("abcdefghij", 4) == "abcd" && title("ab  cd", 3) == "ab" && title("") == "");
    const uint8_t raw[] = {'O', 'k', 0, 'x'};                                       // stops at a terminator inside the length
    assert(title_for_clock(raw, 4, out, 48) == 2 && std::string(out) == "Ok");
  }
  // Bluetooth mode's own time limit: none at 0, otherwise after that long, across the millisecond counter's wrap.
  assert(!time_is_up(5000000, 0, 0));
  assert(!time_is_up(1000 + 1799999, 1000, 1800000) && time_is_up(1000 + 1800000, 1000, 1800000));
  assert(!time_is_up(100, 0xfffffff0u, 1000) && time_is_up(1000, 0xfffffff0u, 1000));
  // The limit counts time without sound: 40 minutes of music, then quiet, ends 30 minutes after the music did.
  {
    const uint32_t limit = 1800000;
    uint32_t since = 5000;   // the mode's start
    bool ended_while_playing = false;
    uint32_t now = 5000;
    for (; now < 5000 + 2400000; now += 1000) {   // a phone plays for 40 minutes
      since = quiet_since(now, true, since);
      ended_while_playing = ended_while_playing || time_is_up(now, since, limit);
    }
    assert(!ended_while_playing);
    const uint32_t stopped = now - 1000;
    for (; !time_is_up(now, since, limit); now += 1000) since = quiet_since(now, false, since);
    assert(now - stopped == limit);
    // Nobody ever plays: it ends that long after the start. A pause shorter than the limit does not end it.
    assert(quiet_since(900000, false, 5000) == 5000 && time_is_up(5000 + limit, quiet_since(5000 + limit, false, 5000), limit));
    assert(!time_is_up(since + limit - 1, since, limit) && !time_is_up(since + limit + 5, quiet_since(since + limit + 5, true, since), limit));
  }
  return 0;
}
