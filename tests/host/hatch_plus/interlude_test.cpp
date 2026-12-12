// A spoken line over a sound from the card (a button on the Hatch, hatch_web's say): the sound gives way to the
// line and goes on afterwards from where it was, at the volume and with the repeat it had. Run inside the controller
// with the stand-in player.
#include "hatch_plus.h"
#include <cassert>
#include <cmath>
#include <cstdio>
#include <cstring>
using namespace esphome;
using namespace esphome::hatch_plus;
static bool near(float a, float b) { return std::fabs(a - b) < 0.005f; }
static ResumeRecord note;
struct Rig {
  light::LightState light, clock;
  media_player::MediaPlayer player;
  select::Select stock;
  switch_::Switch repeat, show_clock;
  text::Text text;
  hatch_display::HatchDisplay display;
  HatchPlus controller;
  int32_t position{-1};            // where the card's player says it is
  std::vector<uint32_t> seeks;     // every place it was taken to
  bool seekable{true};
  Rig() {
    std::memset(&note, 0, sizeof(note));   // (each case starts with nothing to go back to)
    controller.set_light(&light); controller.set_media_player(&player);
    controller.set_stock_sound(&stock); controller.set_loop_switch(&repeat);
    controller.set_clock_switch(&show_clock); controller.set_clock_light(&clock);
    controller.set_text(&text); controller.set_display(&display);
    repeat.state = true;
    repeat.on_control = [&](bool value) { player.make_call().set_command(value ? media_player::MEDIA_PLAYER_COMMAND_REPEAT_ONE : media_player::MEDIA_PLAYER_COMMAND_REPEAT_OFF).perform(); };
    controller.set_resume_store(&note);
    controller.set_resume_uri([this]() { return player.playing ? player.uri : std::string(); });
    controller.set_resume_position([this]() { return player.playing ? position : -1; });
    controller.set_resume_seek([this](uint32_t to) { if (!seekable) return false; seeks.push_back(to); return true; });
    controller.set_orderly_restart(true);
    controller.add_button("touch", "next", "stop");
    controller.setup();
  }
  void run(uint32_t ms) { for (uint32_t t = 0; t < ms; t += 20) { clock_ms += 20; if (!player.queue.empty()) { player.tick(); if (player.stopping) player.finish_stop(); } controller.loop(); } }
  void sound(const std::string &uri, float volume) { player.volume = volume; player.make_call().set_media_url(uri).perform(); run(100); assert(player.playing && player.uri == uri); }
  // What hatch_web's say does: the controller is asked to keep what plays, then the line goes to the player.
  bool say(const char *name, float at_volume = -1) {
    const bool comes_back = controller.give_way_to_line();
    player.make_call().set_command(media_player::MEDIA_PLAYER_COMMAND_REPEAT_OFF).perform();
    if (at_volume >= 0) player.make_call().set_volume(at_volume).perform();
    player.make_call().set_media_url(std::string("hatch-voice://") + name).perform();
    return comes_back;
  }
  // The line ends by itself, as a sound that does not repeat does.
  void line_ends() { assert(player.playing && line_uri(player.uri)); player.playing = false; player.uri.clear(); player.state = media_player::MEDIA_PLAYER_STATE_IDLE; }
};
int main() {
  const std::string noise = "hatch-library:///Rest_Sounds/wav/003_pinknoise16.wav", story = "hatch-library:///Stories/Yuki.mp3";
  preferences = Preferences{}; clock_ms = 5000; std::memset(&note, 0, sizeof(note));
  {  // White noise at 20 %, looping. A line at the Hatch's middling volume; then the noise again, 20 %, looping.
    Rig r;
    r.run(7000);
    r.sound(noise, 0.2f); r.run(1500);
    assert(valid_resume(note) && note.playing == 1 && std::string(note.uri) == noise && near(note.volume, 0.2f));
    const int starts = r.player.starts;
    assert(r.say("travel_on", 0.45f) && r.controller.line_over_sound());
    r.run(300);
    assert(r.player.playing && r.player.uri == "hatch-voice://travel_on" && !r.player.repeat && near(r.player.volume, 0.45f));
    r.run(900);
    // A restart inside the line would bring the noise back, not the line: the note is still the one from before.
    assert(valid_resume(note) && note.playing == 1 && std::string(note.uri) == noise && near(note.volume, 0.2f));
    r.line_ends();
    r.run(6000);
    assert(r.player.playing && r.player.uri == noise && r.player.repeat && near(r.player.volume, 0.2f));
    assert(r.player.starts == starts + 2 && !r.controller.line_over_sound());   // the line and the noise, once each
    assert(r.seeks.empty());                                                     // its place was not known
    r.run(1500);
    assert(note.playing == 1 && std::string(note.uri) == noise);
    std::printf("a line over a looping sound: ok\n");
  }
  {  // A story four minutes in: it goes on from there.
    Rig r;
    r.run(7000);
    r.repeat.state = false;
    r.sound(story, 0.35f); r.position = 240000; r.run(1200);
    assert(r.say("changes_on"));
    r.run(400); r.line_ends(); r.run(6000);
    assert(r.player.playing && r.player.uri == story && !r.player.repeat && near(r.player.volume, 0.35f));
    assert(r.seeks.size() == 1 && r.seeks[0] == 240000);
    std::printf("a line over a story: ok\n");
  }
  {  // The card's player cannot be moved yet (the file is still opening): tried again until it can.
    Rig r;
    r.run(7000);
    r.sound(story, 0.35f); r.position = 90000; r.run(1200);
    r.seekable = false;
    assert(r.say("changes_on"));
    r.run(400); r.line_ends(); r.run(3000);
    assert(r.player.playing && r.player.uri == story && r.seeks.empty() && r.controller.line_over_sound());
    r.seekable = true; r.run(200);
    assert(r.seeks.size() == 1 && r.seeks[0] == 90000 && !r.controller.line_over_sound());
    std::printf("its place, once the player can be moved: ok\n");
  }
  {  // Everything turned off during the line: nothing comes back.
    Rig r;
    r.run(7000);
    r.sound(noise, 0.3f); r.run(1200);
    assert(r.say("travel_on"));
    r.run(300);
    r.controller.stop_sound();
    r.run(8000);
    assert(!r.player.playing && !r.controller.line_over_sound());
    std::printf("turned off during the line: ok\n");
  }
  {  // Another sound chosen during the line: that one stays.
    Rig r;
    r.run(7000);
    r.sound(noise, 0.3f); r.run(1200);
    assert(r.say("travel_on"));
    r.run(300);
    assert(r.controller.play_sound(story, 0.4f, false));
    r.run(8000);
    assert(r.player.playing && r.player.uri == story && !r.controller.line_over_sound());
    std::printf("another sound chosen during the line: ok\n");
  }
  {  // Nothing from the card plays (nothing at all, or music from elsewhere): nothing is kept, nothing comes back.
    Rig r;
    r.run(7000);
    assert(!r.say("bluetooth_off") && !r.controller.line_over_sound());
    r.run(300); r.line_ends(); r.run(6000);
    assert(!r.player.playing);
    r.sound("http://music.example/stream", 0.3f); r.run(1200);
    assert(!r.say("travel_on") && !r.controller.line_over_sound());
    r.run(300); r.line_ends(); r.run(6000);
    assert(!r.player.playing);
    std::printf("nothing of the card's playing: ok\n");
  }
  {  // A line that never starts (the player refused it): the sound that gave way is started again all the same.
    Rig r;
    r.run(7000);
    r.sound(noise, 0.25f); r.run(1200);
    r.player.broken = "hatch-voice://travel_on";
    assert(r.say("travel_on"));
    r.player.playing = false; r.player.uri.clear(); r.player.state = media_player::MEDIA_PLAYER_STATE_IDLE;   // (it had stopped for the line)
    r.run(Interlude::START_MS + 6000);
    assert(r.player.playing && r.player.uri == noise && near(r.player.volume, 0.25f));
    std::printf("a line that never starts: ok\n");
  }
  std::printf("interlude ok\n");
  return 0;
}
