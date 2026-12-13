// The Wi-Fi the original firmware kept: which networks are tried and in what order, and when a Hatch tries them at
// all. (Its time zone: zone_test.cpp.)
#include "stock_wifi.h"

#include <cassert>
#include <cstdio>
#include <map>
#include <string>

using namespace esphome::hatch_web;

struct Pretend {
  std::map<std::string, std::string> texts;
  std::map<std::string, uint64_t> numbers;
  bool text(const char *key, std::string &out) {
    const auto it = texts.find(key);
    if (it == texts.end()) return false;
    out = it->second;
    return true;
  }
  bool number(const char *key, uint64_t &out) {
    const auto it = numbers.find(key);
    if (it == numbers.end()) return false;
    out = it->second;
    return true;
  }
};

static void the_networks() {
  // A Hatch that only ever had one home Wi-Fi: the other two slots hold the unused letter.
  Pretend one;
  one.texts = {{"WFS", "home"}, {"WFP", "a password"}, {"SSID2", "A"}, {"PASS2", "A"}, {"SSID3", "A"}, {"PASS3", "A"}};
  one.numbers = {{"CONN1", 1796000000}, {"CONN2", 0}, {"CONN3", 0}};
  auto found = stock::networks(one);
  assert(found.size() == 1 && found[0].ssid == "home" && found[0].password == "a password" && found[0].slot == 1);

  // Three in use: the one that got the time last is first, whatever its slot.
  Pretend three;
  three.texts = {{"WFS", "old house"}, {"WFP", "password1"}, {"SSID2", "new house"}, {"PASS2", "password2"}, {"SSID3", "cabin"}, {"PASS3", "password3"}};
  three.numbers = {{"CONN1", 1700000000}, {"CONN2", 1796000000}, {"CONN3", 1750000000}};
  found = stock::networks(three);
  assert(found.size() == 3 && found[0].ssid == "new house" && found[1].ssid == "cabin" && found[2].ssid == "old house");
  // Equal times (none got the time, a blocked install): the lower slot first.
  three.numbers = {{"CONN1", 0}, {"CONN2", 0}, {"CONN3", 0}};
  found = stock::networks(three);
  assert(found.size() == 3 && found[0].slot == 1 && found[1].slot == 2 && found[2].slot == 3);
  three.numbers = {{"CONN1", 5}, {"CONN2", 9}, {"CONN3", 9}};
  found = stock::networks(three);
  assert(found[0].slot == 2 && found[1].slot == 3 && found[2].slot == 1);
  // No times kept at all reads as never.
  three.numbers.clear();
  assert(stock::networks(three).size() == 3 && stock::networks(three)[0].slot == 1);

  // An open network: a name with an empty password, or with no password key, is tried. An empty name never is.
  Pretend open;
  open.texts = {{"WFS", "cafe"}, {"WFP", ""}, {"SSID2", "library"}, {"SSID3", ""}, {"PASS3", "password3"}};
  found = stock::networks(open);
  assert(found.size() == 2 && found[0].ssid == "cafe" && found[0].password.empty() && found[1].ssid == "library" && found[1].password.empty());

  // What cannot be joined is left out: the unused letter as a password under a real name, a password too short or
  // too long, a name too long, a workplace network that signs in with a user name.
  Pretend odd;
  odd.texts = {{"WFS", "home"}, {"WFP", "A"}, {"SSID2", std::string(33, 'n')}, {"PASS2", "password2"}, {"SSID3", "work"}, {"PASS3", "password3"}};
  odd.numbers = {{"IS_ENT3", 1}};
  assert(stock::networks(odd).empty());
  odd.texts["WFP"] = std::string(65, 'p');
  assert(stock::networks(odd).empty());
  odd.texts["WFP"] = std::string(64, 'f');
  odd.texts["SSID2"] = std::string(32, 'n');
  odd.numbers["IS_ENT3"] = 0;
  assert(stock::networks(odd).size() == 3);
  assert(!stock::usable_name("") && !stock::usable_name("A") && stock::usable_name("AA") && stock::usable_name("a"));
  assert(stock::usable_password("") && !stock::usable_password("1234567") && stock::usable_password("12345678"));

  // The same network in two slots is one network, with its later time.
  Pretend twice;
  twice.texts = {{"WFS", "home"}, {"WFP", "password1"}, {"SSID2", "other"}, {"PASS2", "password2"}, {"SSID3", "home"}, {"PASS3", "password1"}};
  twice.numbers = {{"CONN1", 10}, {"CONN2", 20}, {"CONN3", 30}};
  found = stock::networks(twice);
  assert(found.size() == 2 && found[0].ssid == "home" && found[0].joined == 30 && found[1].ssid == "other");
  // The same name with another password is another try.
  twice.texts["PASS3"] = "password3";
  assert(stock::networks(twice).size() == 3);

  // Nothing of the original's there (every Hatch that ran a build before 2026.12.47, or was started over).
  Pretend none;
  assert(stock::networks(none).empty());
}

static void when_to_try() {
  using stock::Carry;
  using stock::CarryFacts;
  // A Hatch just given this firmware, two networks found: the first, and after a start that did not join it, the
  // second; then it is over.
  assert(stock::carry(CarryFacts{0, 2, false, stock::JOIN_NONE, false}) == Carry::TRY);
  assert(stock::carry(CarryFacts{1, 2, false, stock::JOIN_NONE, false}) == Carry::TRY);
  assert(stock::carry(CarryFacts{2, 2, false, stock::JOIN_NONE, false}) == Carry::DONE);
  assert(stock::carry(CarryFacts{0, 0, false, stock::JOIN_NONE, false}) == Carry::DONE);
  // Over is over, whatever else: a Hatch never goes back to the original's networks.
  for (const bool kept : {false, true})
    for (const uint8_t join : {stock::JOIN_NONE, stock::JOIN_GIVEN, stock::JOIN_FAILED, stock::JOIN_ORIGINAL})
      for (const bool travel : {false, true}) assert(stock::carry(CarryFacts{stock::DONE, 3, kept, join, travel}) == Carry::NOT_NOW);
  // A Hatch that has a network under this firmware (every Hatch that is updated to this build), or was given one
  // on the set-up page that is on trial or could not be joined: the original's are never tried.
  assert(stock::carry(CarryFacts{0, 3, true, stock::JOIN_NONE, false}) == Carry::DONE);
  assert(stock::carry(CarryFacts{0, 3, true, stock::JOIN_GIVEN, false}) == Carry::DONE);
  assert(stock::carry(CarryFacts{0, 3, false, stock::JOIN_FAILED, false}) == Carry::DONE);
  assert(stock::carry(CarryFacts{1, 3, false, stock::JOIN_GIVEN, false}) == Carry::DONE);
  // One of the original's on trial and the power went before it was decided: that try goes on, no other is begun.
  assert(stock::carry(CarryFacts{1, 3, true, stock::JOIN_ORIGINAL, false}) == Carry::NOT_NOW);
  // Its record left behind without the network (the try was given up and the start cut short): the next one.
  assert(stock::carry(CarryFacts{1, 3, false, stock::JOIN_ORIGINAL, false}) == Carry::TRY);
  // Travel mode: the Wi-Fi stays off, and the try waits for the first start without it.
  assert(stock::carry(CarryFacts{0, 3, false, stock::JOIN_NONE, true}) == Carry::NOT_NOW);
}

int main() {
  the_networks();
  when_to_try();
  std::puts("stock wifi ok");
  return 0;
}
