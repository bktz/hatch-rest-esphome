// Starting over and what the original firmware kept: the household's keys go, everything else stays.
#include "stock_store.h"

#include <cassert>
#include <cstdio>
#include <map>
#include <set>
#include <string>

using namespace esphome::hatch_web;

struct Pretend {
  std::map<std::string, std::string> kept;
  bool erase(const char *key) { return kept.erase(key) == 1; }
};

int main() {
  std::set<std::string> household(std::begin(stock::HOUSEHOLD), std::end(stock::HOUSEHOLD));
  std::set<std::string> own(std::begin(stock::KEPT), std::end(stock::KEPT));
  // The analysis counts 54 keys; no key twice, none in both lists, none longer than the store allows.
  assert(household.size() == std::size(stock::HOUSEHOLD) && own.size() == std::size(stock::KEPT));
  assert(household.size() + own.size() == 54);
  for (const auto &k : household) assert(!own.count(k) && k.size() <= 15 && stock::household(k.c_str()));
  for (const auto &k : own) assert(k.size() <= 15 && !stock::household(k.c_str()));
  // Who the Hatch is to its maker's service is never the household's.
  for (const char *k : {"PEM", "PRV", "PUB", "CERT_VALID", "OWN", "AUTH_KEY"}) assert(own.count(k) && !stock::household(k));
  // Every network slot and its password is.
  for (const char *k : {"WFS", "WFP", "SSID2", "PASS2", "SSID3", "PASS3", "E_PASS1", "E_PASS2", "E_PASS3", "USER1", "TZO"}) assert(stock::household(k));

  // A store as the original left it, with one key no list knows.
  Pretend store;
  for (const auto &k : household) store.kept[k] = "a household's";
  for (const auto &k : own) store.kept[k] = "the Hatch's";
  store.kept["LATER"] = "unknown";
  assert(stock::forget_household(store) == static_cast<int>(household.size()));
  assert(store.kept.size() == own.size() + 1 && store.kept.count("LATER"));
  for (const auto &k : own) assert(store.kept.at(k) == "the Hatch's");
  for (const auto &k : household) assert(!store.kept.count(k));
  // Again: nothing left to forget, nothing else goes.
  assert(stock::forget_household(store) == 0 && store.kept.size() == own.size() + 1);

  // A Hatch that only ever had a home Wi-Fi: two keys go.
  Pretend plain;
  plain.kept = {{"WFS", "home"}, {"WFP", "secret"}, {"PEM", "cert"}, {"PRV", "key"}, {"PUB", "pub"}, {"CERT_VALID", "1"}};
  assert(stock::forget_household(plain) == 2 && plain.kept.size() == 4 && plain.kept.count("PRV"));
  // An empty store.
  Pretend none;
  assert(stock::forget_household(none) == 0);
  std::puts("stock store ok");
  return 0;
}
