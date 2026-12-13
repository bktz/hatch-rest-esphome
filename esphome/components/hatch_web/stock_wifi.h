#pragma once
// The Wi-Fi and the time zone the original firmware kept (stock_store.h), read so that a Hatch that has just been
// given this firmware joins the network it was on by itself, with nobody opening its set-up page.
// From the owner's analysis of the original firmware 7.1.650 (2026-12-12): three slots of a name and a password,
// plain text as they were typed, each with the time it last got the time of day on that network; a slot that is
// not in use holds the one letter "A"; the original tries the slot with the latest time first, the lower slot
// where two are equal. (Its time zone is carried over too: zone_book.h, from_posix.)
//
// Pure: the host tests run all of it against a pretend store (tests/host/hatch_web/stock_wifi_test.cpp).
#include <algorithm>
#include <cstdint>
#include <string>
#include <vector>

namespace esphome::hatch_web::stock {

struct Network {
  std::string ssid, password;
  uint64_t joined{0};  // when the original last got the time on it (0: never, or not known)
  uint8_t slot{0};     // 1 to 3
};
struct Slot {
  const char *ssid, *password, *joined, *enterprise;
};
inline constexpr Slot SLOTS[] = {
    {"WFS", "WFP", "CONN1", "IS_ENT1"},
    {"SSID2", "PASS2", "CONN2", "IS_ENT2"},
    {"SSID3", "PASS3", "CONN3", "IS_ENT3"},
};
inline constexpr const char *UNUSED = "A";

// A name this firmware can join with a password alone: not the unused slot's letter, 1 to 32 bytes.
inline bool usable_name(const std::string &ssid) { return !ssid.empty() && ssid.size() <= 32 && ssid != UNUSED; }
// No password (an open network) or what WPA takes: 8 to 63 letters, or 64 hex digits.
inline bool usable_password(const std::string &password) {
  return password.empty() || (password.size() >= 8 && password.size() <= 64);
}

// The networks worth trying, in the order the original would try them. A store answers
//   bool text(const char *key, std::string &out)   and   bool number(const char *key, uint64_t &out)
// with whether the key was there. Left out: a slot not in use, one whose password could not be a password, and a
// workplace network that signs in with a user name (this firmware has no such sign-in).
template<typename Store> std::vector<Network> networks(Store &store) {
  std::vector<Network> found;
  uint8_t slot = 0;
  for (const Slot &s : SLOTS) {
    ++slot;
    Network n;
    n.slot = slot;
    if (!store.text(s.ssid, n.ssid) || !usable_name(n.ssid)) continue;
    if (!store.text(s.password, n.password)) n.password.clear();
    if (!usable_password(n.password)) continue;
    uint64_t enterprise = 0;
    if (store.number(s.enterprise, enterprise) && enterprise != 0) continue;
    if (!store.number(s.joined, n.joined)) n.joined = 0;
    // The same network kept in two slots is tried once, as its later entry.
    bool twice = false;
    for (Network &other : found) {
      if (other.ssid != n.ssid || other.password != n.password) continue;
      twice = true;
      if (n.joined > other.joined) other.joined = n.joined;
    }
    if (!twice) found.push_back(std::move(n));
  }
  std::stable_sort(found.begin(), found.end(), [](const Network &a, const Network &b) { return a.joined > b.joined; });
  return found;
}

// ---- when to try one ----
// A Hatch tries the original's networks only until it has had a network of its own under this firmware: one after
// the other, each for one start, and never again once one was joined, all were tried, or its people gave it a
// network on the set-up page.
constexpr uint8_t DONE = 0xFF;
enum class Carry : uint8_t { NOT_NOW, DONE, TRY };
struct CarryFacts {
  uint8_t next{0};            // how many of them were tried already (DONE: this is over)
  size_t found{0};            // how many there are
  bool network_kept{false};   // this firmware keeps a network to join
  uint8_t join{0};            // the join on trial (hatch_web_kept.h, JoinTry::pending)
  bool travel{false};         // travel mode is on: the Wi-Fi stays off
};
constexpr uint8_t JOIN_NONE = 0, JOIN_GIVEN = 1, JOIN_FAILED = 2, JOIN_ORIGINAL = 3;
constexpr Carry carry(const CarryFacts &f) {
  if (f.next == DONE) return Carry::NOT_NOW;
  // One of the original's is being tried and this start was cut short before it was decided: it goes on.
  if (f.join == JOIN_ORIGINAL && f.network_kept) return Carry::NOT_NOW;
  if (f.network_kept || f.join == JOIN_GIVEN || f.join == JOIN_FAILED) return Carry::DONE;
  if (f.travel) return Carry::NOT_NOW;
  return f.next < f.found ? Carry::TRY : Carry::DONE;
}

}  // namespace esphome::hatch_web::stock
