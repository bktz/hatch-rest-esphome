#include "hatch_plus.h"
#include <cassert>
#include <limits>
using namespace esphome;
using namespace esphome::hatch_plus;
// What the list's names stand for (stock_sounds.h): a preset holds the file.
static const std::string RAIN = stock::address_of("Rain");
static_assert(sizeof(LegacyFavorite)==288);
static_assert(sizeof(LegacyFavoriteStore)==2312);
struct Rig {
  light::LightState light, clock;
  media_player::MediaPlayer player;
  select::Select stock;
  switch_::Switch repeat, show_clock;
  text::Text text;
  hatch_display::HatchDisplay display;
  HatchPlus controller;
  // `follow`: the controller can read what the player plays, as on the Hatch (the sound list then says it).
  explicit Rig(bool follow = false) {
    if (follow) controller.set_resume_uri([this]() { return player.playing ? player.uri : std::string(); });
    controller.set_light(&light); controller.set_media_player(&player);
    controller.set_stock_sound(&stock); controller.set_loop_switch(&repeat);
    controller.set_clock_switch(&show_clock); controller.set_clock_light(&clock);
    controller.set_text(&text); controller.set_display(&display);
    repeat.on_control = [&](bool value) { player.make_call().set_command(value ? media_player::MEDIA_PLAYER_COMMAND_REPEAT_ONE : media_player::MEDIA_PLAYER_COMMAND_REPEAT_OFF).perform(); };
    show_clock.on_control = [&](bool) { display.underlying = "clock"; };
    text.on_control = [&](const std::string &value) { display.underlying = value; };
    controller.setup();
  }
  // A preset fades in: let time pass until the sound change and the final volume have arrived.
  void drain() { for(int i=0; i<250; ++i) { clock_ms+=20; if(!player.queue.empty()) { player.tick(); if(player.stopping)player.finish_stop(); } controller.loop(); } assert(player.queue.empty()); }
};
int main() {
  preferences = Preferences{};
  Rig r;
  assert(!r.controller.apply_preset(0));
  assert(!r.controller.store_preset(-1,"bad") && !r.controller.store_preset(10,"bad"));
  r.stock.state="Rain"; r.repeat.state=false; r.show_clock.state=false;
  r.text.state=std::string(128,'t'); r.player.volume=0.0f;
  r.light.remote_values={true,0.2f,0.3f,0.4f,0.5f,0.6f,0.7f};
  r.clock.remote_values.on=false; r.clock.remote_values.brightness=0.2f;
  assert(r.controller.store_preset(9,"Bedtime"));
  assert(r.display.overlays.back()=="SAV9");
  Rig restored;
  assert(restored.player.queue.empty() && restored.light.calls==0 && restored.clock.calls==0);
  assert(restored.display.overlays.empty());
  assert(restored.controller.apply_preset(9)); restored.drain();
  assert(restored.player.asked == RAIN && !restored.repeat.state && !restored.player.repeat);
  assert(restored.player.volume==0 && restored.player.uri==RAIN);
  // The clock's light is the Hatch's own setting: a favourite does not put back the one it was saved with.
  assert(restored.clock.calls==0 && restored.clock.remote_values.brightness==1.0f);
  assert(!restored.show_clock.state && restored.text.state==std::string(128,'t'));
  assert(restored.light.remote_values.on && restored.light.remote_values.brightness==0.6f);
  assert(restored.display.underlying==std::string(128,'t') && restored.display.overlays.back()=="Bedtime");
  // Existing play/next mappings can use shared named slots, with no new button routing.
  const auto overlays=restored.display.overlays.size();
  restored.text.state="new";
  assert(restored.controller.play(9)); restored.drain();
  assert(restored.text.state==std::string(128,'t') && restored.display.overlays.size()==overlays+1);
  assert(restored.controller.next()); restored.drain();
  assert(restored.player.uri==RAIN && restored.display.overlays.back()=="Bedtime");
  // A legacy capture on a named slot refreshes the complete snapshot and retains its name.
  restored.text.state="updated";
  restored.stock.state="Ocean";
  assert(restored.controller.capture(9));
  restored.text.state="changed again";
  assert(restored.controller.apply_preset(9)); restored.drain();
  assert(restored.text.state=="updated" && restored.display.overlays.back()=="Bedtime");
  // Boundary strings, fallback label, None/stop, and brightness/volume limits.
  r.stock.state="None"; r.repeat.state=true; r.show_clock.state=true;
  r.text.state=""; r.player.volume=1.0f;
  r.clock.remote_values.on=true; r.clock.remote_values.brightness=1;
  assert(r.controller.store_preset(8," \t"));
  assert(r.controller.apply_preset(8)); r.drain();
  assert(r.display.overlays.back()=="FAV8" && !r.player.playing && r.player.repeat);
  assert(r.player.volume==1 && r.clock.remote_values.brightness==1);
  assert(r.controller.store_preset(0,std::string(32,'n')));
  auto writes=preferences.saves;
  assert(!r.controller.store_preset(0,std::string(33,'n')) && preferences.saves==writes);
  r.text.state=std::string(129,'x');
  assert(!r.controller.store_preset(0,"bad") && preferences.saves==writes);
  r.text.state="ok";
  r.clock.remote_values.brightness=std::numeric_limits<float>::quiet_NaN();
  assert(!r.controller.store_preset(0,"bad") && preferences.saves==writes);
  r.clock.remote_values.brightness=0;
  const auto saved_overlays=r.display.overlays.size();
  preferences.save_ok=false;
  assert(!r.controller.store_preset(2,"failed") && r.display.overlays.size()==saved_overlays);
  preferences.save_ok=true; preferences.sync_ok=false;
  assert(!r.controller.store_preset(2,"retry") && r.display.overlays.size()==saved_overlays);
  // Applying works from memory even while the store cannot be saved, and the save is retried afterwards.
  assert(r.controller.apply_preset(2) && r.display.overlays.back()=="retry"); r.drain();
  { Rig unsaved; assert(!unsaved.controller.apply_preset(2)); }
  preferences.sync_ok=true;
  assert(r.controller.apply_preset(2)); r.drain();
  Rig retry; assert(retry.controller.apply_preset(2) && retry.display.overlays.back()=="retry");
  // Exact v1 records migrate without touching output or rewriting rollback data.
  preferences=Preferences{};
  LegacyFavoriteStore legacy{}; legacy.selected=7; legacy.favorites[7].used=1;
  legacy.favorites[7].volume=0.75f;
  std::strcpy(legacy.favorites[7].uri,"https://example.org/old.mp3");
  auto old=preferences.make_preference<LegacyFavoriteStore>(LEGACY_STORAGE_KEY);
  assert(old.save(&legacy) && preferences.sync());
  Rig migrated;
  assert(migrated.controller.current_favorite()==7 && migrated.player.queue.empty());
  assert(migrated.controller.play(7)); migrated.drain();
  assert(migrated.player.volume==0.75f && migrated.player.uri==legacy.favorites[7].uri);
  LegacyFavoriteStore rollback{}; assert(old.load(&rollback) && rollback.selected==7);
  Rig second_boot; assert(second_boot.controller.current_favorite()==7);
  // Malformed v2 is rejected; without valid legacy there are no playable records.
  preferences=Preferences{};
  FavoriteStore corrupt{}; corrupt.selected=9; corrupt.favorites[9].used=1;
  corrupt.favorites[9].snapshot=1; std::memset(corrupt.favorites[9].name,'x',PRESET_NAME_SIZE);
  auto current=preferences.make_preference<FavoriteStore>(STORAGE_KEY);
  assert(current.save(&corrupt) && preferences.sync());
  Rig invalid; assert(invalid.controller.current_favorite()==-1 && !invalid.controller.apply_preset(9));
  const std::string LIB="hatch-library://";
  { // A preset saved before the sound list became the table (stock_sounds.h) holds a name and no file. The name
    // keeps the file it meant then, under whatever name that file has now.
    preferences=Preferences{};
    FavoriteStore before{};
    const char *names[]={"Ocean","Pink Noise","Wind","None","Whale song"};
    for(int i=0;i<5;++i) { auto &f=before.favorites[i]; f.used=f.snapshot=1; f.repeat=1; f.volume=0.3f; std::strcpy(f.stock_sound,names[i]); assert(valid_favorite(f)); }
    assert(spec_of_favorite(before.favorites[0]).uri==LIB+"/Rest_Sounds/wav/005_oceanwaves16.wav");
    assert(spec_of_favorite(before.favorites[3]).uri.empty() && spec_of_favorite(before.favorites[4]).uri.empty());
    auto kept=preferences.make_preference<FavoriteStore>(STORAGE_KEY);
    assert(kept.save(&before) && preferences.sync());
    Rig old(true);
    assert(old.controller.apply_preset(0)); old.drain();
    assert(old.player.playing && old.player.uri==LIB+"/Rest_Sounds/wav/005_oceanwaves16.wav" && old.stock.state=="Ocean (older recording)");
    assert(old.controller.apply_preset(1)); old.drain();
    assert(old.player.uri==LIB+"/Rest_Sounds/wav/003_pinknoise16.wav" && old.stock.state=="White Noise");
    assert(old.controller.apply_preset(2)); old.drain();
    assert(old.player.uri==LIB+"/Rest_Sounds/wav/006_wind16.wav" && old.stock.state=="Wind");
    assert(old.controller.apply_preset(3)); old.drain();
    assert(!old.player.playing && old.stock.state=="None");
    assert(!old.controller.apply_preset(4));  // a name nobody knows: not started
    // One saved now holds the file: "Ocean" in the list is the newer recording, and stays that file.
    old.stock.state="Ocean";
    assert(old.controller.store_preset(5,"now"));
    Rig next(true);
    assert(next.controller.apply_preset(5)); next.drain();
    assert(next.player.uri==LIB+"/Sleep_Sounds/Crashing_Ocean_Waves_20210412.wav" && next.stock.state=="Ocean");
  }
  { // The sound list says what plays, whoever started it.
    preferences=Preferences{};
    Rig r(true);
    const auto pass=[&](int ms) { for(int t=0;t<ms;t+=20) { clock_ms+=20; r.player.tick(); if(r.player.stopping) r.player.finish_stop(); r.controller.loop(); } };
    const auto play=[&](const std::string &uri) { r.player.make_call().set_media_url(uri).perform(); };
    pass(500); assert(r.stock.state=="None");
    // Straight to the player (Home Assistant's own "play media"): a named sound is told as soon as it plays.
    play(RAIN); pass(600); assert(r.player.playing && r.stock.state=="Rain");
    // A card file with no name in the table: "None", once the player has shown it for three seconds.
    play(LIB+"/Stories/a.mp3"); pass(2000); assert(r.stock.state=="Rain");
    pass(1500); assert(r.stock.state=="None");
    // A choice made in the list stands while its sound starts...
    r.stock.state="Wind"; pass(1000); assert(r.stock.state=="Wind");
    play(LIB+"/Rest_Sounds/wav/006_wind16.wav"); pass(4000); assert(r.stock.state=="Wind");
    // ... and is taken back when nothing of it ever plays.
    r.stock.state="Dryer"; pass(2500); assert(r.stock.state=="Dryer");
    pass(1000); assert(r.stock.state=="Wind");
    // Stopped at the player: "None" after the wait, not in the gap before another sound.
    r.player.make_call().set_command(media_player::MEDIA_PLAYER_COMMAND_STOP).perform();
    pass(1000); assert(!r.player.playing && r.stock.state=="Wind");
    play(RAIN); pass(600); assert(r.stock.state=="Rain");
    r.player.make_call().set_command(media_player::MEDIA_PLAYER_COMMAND_STOP).perform();
    pass(3500); assert(r.stock.state=="None");
    // What the controller itself starts is told as it asks, before the player has taken it up.
    r.stock.state="Birds"; assert(r.controller.store_preset(6,"birds")); r.stock.state="None";
    assert(r.controller.apply_preset(6)); pass(3000);
    assert(r.stock.state=="Birds" && r.player.uri==LIB+"/Sleep_Sounds/Morning_Birds_20210412.wav");
  }
}
