#pragma once
// The sounds that have a name of their own: the one table. A sound is its file on the card; the name is what
// people read. Home Assistant's sound list (the "Stock Sound" select in hatch-plus-example.yaml), the Hatch's page
// (`basics` and `classics` in hatch_web/catalog.json) and the Home Assistant card give these files these names, in
// this order, and tests/test_configs_validated.py holds the three together.
//
// No ESPHome in here: the tests on a computer use it as it is.
#include <cstring>
#include <string>

namespace esphome {
namespace hatch_plus {
namespace stock {

struct Sound {
  const char *name;
  const char *file;  // from the card's top folder
};

// What the list offers after "None". The first fourteen are the ones Hatch's own app offers on these models, under
// its names; then the three recordings that the newer Ocean, Rain and Birds replaced.
inline constexpr Sound SOUNDS[] = {
    {"White Noise", "/Rest_Sounds/wav/003_pinknoise16.wav"},
    {"Ocean", "/Sleep_Sounds/Crashing_Ocean_Waves_20210412.wav"},
    {"Rain", "/Sleep_Sounds/Steady_Rain_20210412.wav"},
    {"Birds", "/Sleep_Sounds/Morning_Birds_20210412.wav"},
    {"Wind", "/Rest_Sounds/wav/006_wind16.wav"},
    {"Water", "/Rest_Sounds/wav/002_waterstreamsmallclose16.wav"},
    {"Dryer", "/Rest_Sounds/wav/004_dryerclothes16.wav"},
    {"Heartbeat", "/Rest_Sounds/wav/001_heartbeat.wav"},
    {"Fan", "/Sleep_Sounds/FanNoise_20191122.wav"},
    {"Thunderstorm", "/Sleep_Sounds/Thunderstorm_20210412.wav"},
    {"Brahms Lullaby", "/Rest_Sounds/wav/011_brahms16.wav"},
    {"Twinkle", "/Rest_Sounds/wav/013_twinkle16.wav"},
    {"Rockabye", "/Rest_Sounds/wav/014_rockabye16.wav"},
    {"Crickets", "/Rest_Sounds/wav/010_crickets16.wav"},
    {"Ocean (older recording)", "/Rest_Sounds/wav/005_oceanwaves16.wav"},
    {"Rain (older recording)", "/Rest_Sounds/wav/007_rain16.wav"},
    {"Birds (older recording)", "/Rest_Sounds/wav/009_birdschorus16.wav"},
};

// Up to 2026.12.54 the list had twelve names. Six of them named what this table calls something else. A preset
// saved then holds the name alone, so the name keeps meaning the file it meant: this part never changes.
inline constexpr Sound EARLIER[] = {
    {"Pink Noise", "/Rest_Sounds/wav/003_pinknoise16.wav"},
    {"Stream", "/Rest_Sounds/wav/002_waterstreamsmallclose16.wav"},
    {"Brahms", "/Rest_Sounds/wav/011_brahms16.wav"},
    {"Ocean", "/Rest_Sounds/wav/005_oceanwaves16.wav"},
    {"Rain", "/Rest_Sounds/wav/007_rain16.wav"},
    {"Birds", "/Rest_Sounds/wav/009_birdschorus16.wav"},
};

inline constexpr char NONE[] = "None";
inline constexpr char LIBRARY[] = "hatch-library://";  // a card file's address is this and the file

// The file a name of the list stands for; nullptr for "None" and for a name that is not in it.
inline const char *file_of(const char *name) {
  for (const auto &s : SOUNDS)
    if (std::strcmp(s.name, name) == 0) return s.file;
  return nullptr;
}
// The file a name stood for when a preset from before this table was saved.
inline const char *earlier_file_of(const char *name) {
  for (const auto &s : EARLIER)
    if (std::strcmp(s.name, name) == 0) return s.file;
  return file_of(name);
}
inline std::string address(const char *file) { return file == nullptr ? std::string() : std::string(LIBRARY) + file; }
// The address the player is given for a name of the list; "" for "None" and for a name that is not in it.
inline std::string address_of(const std::string &name) { return address(file_of(name.c_str())); }
// The list's name for what plays at this address; "None" for nothing, for a file with no name here, for music.
inline const char *name_of_address(const std::string &uri) {
  const size_t lead = sizeof(LIBRARY) - 1;
  if (uri.compare(0, lead, LIBRARY) != 0) return NONE;
  for (const auto &s : SOUNDS)
    if (uri.compare(lead, std::string::npos, s.file) == 0) return s.name;
  return NONE;
}

}  // namespace stock
}  // namespace hatch_plus
}  // namespace esphome
