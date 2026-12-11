// What a request to the Hatch's page is answered (hatch_web/http_route.h), over every combination of the facts the
// handler gathers: every possible request times the four outcomes of "who is asking".
#include "http_route.h"
#include <cassert>
#include <cstdio>
using namespace esphome::hatch_web::route;

int main() {
  int seen[10] = {};
  for (int bits = 0; bits < 256; bits++) {
    for (int w = 0; w < 4; w++) {
      Asked a;
      a.post = bits & 1; a.root = bits & 2; a.api = bits & 4; a.upload = bits & 8;
      a.own_network = bits & 16; a.has_page = bits & 32; a.says_json = bits & 64; a.too_long = bits & 128;
      a.who = static_cast<Who>(w);
      // (An address is the page, or under /api/, or neither; a recording's is under /api/.)
      if ((a.root && a.api) || (a.upload && !a.api)) continue;
      const Answer r = answer(a);
      seen[static_cast<int>(r)]++;
      const bool page = !a.post && a.root;
      // Nothing of the Hatch is given or changed for a request that did not name the Hatch and sign in.
      const bool served = r == Answer::PAGE || r == Answer::NOT_CHANGED || r == Answer::UPLOAD || r == Answer::PASS_ON;
      if (served) assert(a.who == Who::OK);
      if (a.who != Who::OK) assert(r == Answer::TO_THE_PAGE || r == Answer::WRONG_HOST || r == Answer::SET_UP_NETWORK_FIRST || r == Answer::ASK_SIGN_IN);
      // A change reaches the main loop only as JSON of a request's size.
      if (r == Answer::PASS_ON && a.post) assert(a.says_json && !a.too_long && !a.upload);
      if (a.post && a.who == Who::OK && !a.upload && !a.says_json) assert(r == Answer::NOT_JSON);
      if (a.post && a.who == Who::OK && !a.upload && a.says_json && a.too_long) assert(r == Answer::TOO_LONG);
      // "Send JSON" is said only to someone who would have been answered: never before the sign-in.
      if (r == Answer::NOT_JSON || r == Answer::TOO_LONG) assert(a.who == Who::OK && a.post);
      // A recording is answered as one only when posted by someone the page answers, whatever else the request says.
      assert((r == Answer::UPLOAD) == (a.post && a.upload && a.who == Who::OK));
      // A request is sent on to the page's address only over the Hatch's own network, never a change, never the api.
      if (r == Answer::TO_THE_PAGE) assert(a.own_network && !a.post && !a.api);
      if (a.post || a.api || !a.own_network) assert(r != Answer::TO_THE_PAGE);
      // The page under another site's name: refused at home, sent to its own address on the Hatch's network.
      if (page && a.who == Who::WRONG_HOST) assert(r == (a.own_network ? Answer::TO_THE_PAGE : Answer::WRONG_HOST));
      // The page itself: sent, or "you have it", and only for a GET of its own address.
      if (r == Answer::PAGE || r == Answer::NOT_CHANGED) assert(page && (r == Answer::NOT_CHANGED) == a.has_page);
      if (page && a.who == Who::OK) assert(r == Answer::PAGE || r == Answer::NOT_CHANGED);
      // The password is asked for exactly when that is what is missing (and the request is not one that is sent on).
      if (r == Answer::ASK_SIGN_IN) assert(a.who == Who::SIGN_IN);
      if (a.who == Who::SIGN_IN && r != Answer::TO_THE_PAGE) assert(r == Answer::ASK_SIGN_IN);
      if (a.who == Who::SET_UP_NETWORK_FIRST && r != Answer::TO_THE_PAGE) assert(r == Answer::SET_UP_NETWORK_FIRST);
      // A read (GET under /api/) by someone the page answers goes to the main loop as it is.
      if (!a.post && a.api && a.who == Who::OK && !page) assert(r == Answer::PASS_ON);
    }
  }
  for (int i = 0; i < 10; i++) assert(seen[i] > 0);   // every answer is reachable
  // The requests tools/gate_check.py sends to a unit, as the handler sees them.
  Asked form; form.post = true; form.api = true;
  assert(answer(form) == Answer::NOT_JSON);
  form.who = Who::SIGN_IN; assert(answer(form) == Answer::ASK_SIGN_IN);
  Asked other; other.api = true; other.who = Who::WRONG_HOST;
  assert(answer(other) == Answer::WRONG_HOST);
  other.post = true; other.says_json = true; assert(answer(other) == Answer::WRONG_HOST);
  // A recording's first piece: the kind of body is looked at before the sign-in, and both before the Hatch is asked.
  assert(take(false, Who::OK) == Take::NOT_A_FILE && take(false, Who::SIGN_IN) == Take::NOT_A_FILE);
  assert(take(true, Who::SIGN_IN) == Take::SIGN_IN_FIRST && take(true, Who::WRONG_HOST) == Take::SIGN_IN_FIRST && take(true, Who::SET_UP_NETWORK_FIRST) == Take::SIGN_IN_FIRST);
  assert(take(true, Who::OK) == Take::ASK_THE_HATCH);
  // Decided at compile time too: the handler's switch has an arm for each.
  static_assert(answer(Asked{}) == Answer::PASS_ON);
  std::printf("route ok\n");
  return 0;
}
