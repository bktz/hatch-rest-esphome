#pragma once
// What a request to the Hatch's page is answered, decided from plain facts about it. Nothing of the Hatch or of the
// web server is touched here: the handler (hatch_web_http.cpp) gathers the facts, asks, and does what it is told.
// Tried on a host over every combination of the facts (tests/host/hatch_web/route_test.cpp), and on a unit by
// sending it the requests it must refuse (tools/gate_check.py).
//
// The order is the point. Before anything of a request is looked at, it must have named the Hatch itself and given
// the page's password where one is asked for. A request that changes something must say it is JSON: a page on some
// other site can make a browser send a plain form or text here, but not that content type without the Hatch agreeing
// first, which it never does. A recording's bytes are a file, said to be one, for the same reason.
#include <cstdint>

namespace esphome::hatch_web::route {

// Whether the request is answered at all (HatchWeb::auth_: the name it asked for, and the sign-in).
enum class Who : uint8_t { OK, WRONG_HOST, SET_UP_NETWORK_FIRST, SIGN_IN };

struct Asked {
  bool post{false};         // POST; everything else that is handled is GET
  bool root{false};         // the page itself: "/" or "/index.html"
  bool api{false};          // an address under /api/
  bool upload{false};       // /api/upload
  bool own_network{false};  // it came over the Hatch's own Wi-Fi
  Who who{Who::OK};
  bool has_page{false};     // the browser says it holds the page as it is now (If-None-Match)
  bool says_json{false};    // its content type is JSON
  bool too_long{false};     // its body is longer than a request may be
};

enum class Answer : uint8_t {
  TO_THE_PAGE,           // sent to the page's own address (a phone that joined the Hatch's Wi-Fi and asked for another)
  WRONG_HOST,            // refused: it asked for the Hatch under a name that is not the Hatch's
  SET_UP_NETWORK_FIRST,  // refused: the page's first password is chosen on the Hatch's own network
  ASK_SIGN_IN,           // asked for the page's password
  NOT_CHANGED,           // the page, to a browser that has it: nothing sent
  PAGE,                  // the page
  UPLOAD,                // a recording: answered by what became of its bytes
  NOT_JSON,              // refused: a change that does not say it is JSON
  TOO_LONG,              // refused: longer than a request may be
  PASS_ON,               // handed to the main loop, which answers it
};

constexpr Answer answer(const Asked &a) {
  const bool page = !a.post && a.root;
  // On the Hatch's own network every address but the page's own leads to the page: a phone that joins asks for some
  // address of its maker's to see whether this is the internet, and opens what it is sent to.
  if (a.own_network && !a.post && !a.api && (!page || a.who == Who::WRONG_HOST)) return Answer::TO_THE_PAGE;
  switch (a.who) {
    case Who::OK: break;
    case Who::WRONG_HOST: return Answer::WRONG_HOST;
    case Who::SET_UP_NETWORK_FIRST: return Answer::SET_UP_NETWORK_FIRST;
    case Who::SIGN_IN: return Answer::ASK_SIGN_IN;
  }
  if (page) return a.has_page ? Answer::NOT_CHANGED : Answer::PAGE;
  if (a.post && a.upload) return Answer::UPLOAD;
  if (a.post) {
    if (!a.says_json) return Answer::NOT_JSON;
    if (a.too_long) return Answer::TOO_LONG;
  }
  return Answer::PASS_ON;
}

// A recording's first piece: what is settled before a byte of it is taken.
enum class Take : uint8_t {
  NOT_A_FILE,     // refused: not sent as a file (a form, or another site's page)
  SIGN_IN_FIRST,  // refused: not from someone the page answers
  ASK_THE_HATCH,  // the main loop is asked whether it can be taken, and under which name
};
constexpr Take take(bool says_file, Who who) {
  if (!says_file) return Take::NOT_A_FILE;
  if (who != Who::OK) return Take::SIGN_IN_FIRST;
  return Take::ASK_THE_HATCH;
}

}  // namespace esphome::hatch_web::route
