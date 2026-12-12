#pragma once
// What the original firmware keeps in the settings store under its namespace NVSC, and which of it is a household's.
// From the owner's analysis of the original firmware 7.1.650 (2026-12-12): 54 keys. Starting over forgets the
// household's and touches nothing else there: the rest is the Hatch's own, and nothing here can make it again. The
// original starts with the household's keys absent (it scans, and waits to be given a network).
//
// Pure: the host tests run forget_household() against a pretend store.
#include <cstring>

namespace esphome::hatch_web::stock {

inline constexpr const char *NAMESPACE = "NVSC";

// A household's: its networks (three slots, plain and enterprise), its time zone, its night light and its display.
inline constexpr const char *const HOUSEHOLD[] = {
    "WFS",     "WFP",     "SSID2",   "PASS2",   "SSID3",   "PASS3",     // Wi-Fi names and passwords
    "CONN1",   "CONN2",   "CONN3",                                      // when each was last joined
    "IS_ENT1", "IS_ENT2", "IS_ENT3", "CERT_V1", "CERT_V2", "CERT_V3",   // enterprise Wi-Fi: flags
    "USER1",   "USER2",   "USER3",   "E_PASS1", "E_PASS2", "E_PASS3",   //   sign-in
    "IDENT1",  "IDENT2",  "IDENT3",  "E_PIN1",  "E_PIN2",  "E_PIN3",    //   identity and the pinned server
    "TZO",     "TZP",                                                   // time zone
    "NLR",     "NLG",     "NLB",     "NLW",     "NLI",                  // night light
    "DISP_FLAG", "STR_BRIGHT",                                          // display
};

// The Hatch's own: who it is to its maker's service, and the original's bookkeeping. Never touched.
inline constexpr const char *const KEPT[] = {
    "PEM",  "PRV",  "PUB",  "CERT_VALID", "OWN", "AUTH_KEY",            // who it is
    "SESSION_ID", "SESSION_ID_VER", "LOG_BITS", "SD_LOG_PTR", "NUL",    // its logs
    "WIFI_RST", "WIFI_RST_CNTR", "OTA", "FWPV", "FWRB", "BO", "TIME",   // resets, updates, time
};

inline bool household(const char *key) {
  for (const char *k : HOUSEHOLD)
    if (std::strcmp(k, key) == 0) return true;
  return false;
}

// Erases the household's keys from a store that answers erase(key) with whether the key was there. A key this list
// does not know stays.
template<typename Store> int forget_household(Store &store) {
  int gone = 0;
  for (const char *k : HOUSEHOLD)
    if (store.erase(k)) ++gone;
  return gone;
}

}  // namespace esphome::hatch_web::stock
