// Settings, Buttons (esphome/components/hatch_web/page/buttons.js) by itself. The file is also part of the Home
// Assistant card, so it must use nothing of the page: node runs it here as it is written, with a place made up for
// the test, and every screen is drawn and pressed.   node tests/page/buttons_test.mjs
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const PAGE = ROOT + '/esphome/components/hatch_web/page/';
const part = fs.readFileSync(PAGE + 'buttons.js', 'utf8');
// "use strict": a name the file does not define itself is an error, not a quiet global.
const BUTTONS = new Function('"use strict";\n' + part + '\nreturn BUTTONS;')();

// ---- a place: what the page or the card hands in ----
const place = (lit = false, a = 'data-press') => ({ a, lit, colors: [['Red', [255, 0, 0, 0]], ['Blue', [0, 0, 255, 0]], ['Warm white', [0, 0, 0, 255]]],
  css: (c) => `rgb(${c[0]},${c[1]},${c[2]})`, hue: (c) => (c[2] ? 240 : 0), fromHue: (h) => [h, 1, 2, 0], level: (b, k) => `<input type="range" data-k="${k}" value="${b}">` });
const hatch = () => ({ time: { valid: true, h: 12, m: 0, dow: 2 }, lock: false, lock_by: 0,
  local_controls: { clock_24h: false, manual_lock: false, clock: { mode: 0, days: 127, start: 0, end: 0 }, child_lock: { mode: 0, days: 127, start: 0, end: 0 } },
  buttons: Object.fromEntries(['touch', 'volume_up', 'volume_down', 'night_light', 'brightness_up', 'brightness_down'].map((n) => [n, { act: true, tell: true }])),
  night: { rgbw: [0, 0, 0, 255], b: 55 } });
const text = (html) => html.replace(/<svg[\s\S]*?<\/svg>/g, '').replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim();

// ---- the four screens and where "back" goes ----
assert.deepEqual(Object.keys(BUTTONS.TITLES), ['clockrule', 'lock', 'program', 'lockrule', 'night']);
assert.deepEqual(Object.values(BUTTONS.TITLES).map((t) => t[1]), ['clock', '', 'lock', 'lock', 'lock']);
{
  const m = hatch(), w = {}, x = place();
  for (const which of Object.keys(BUTTONS.TITLES)) {
    const html = BUTTONS.draw(which, m, w, x);
    assert.ok(html.length > 100, which);
    // Every press is named by the place's own attribute, never by the page's or the card's.
    assert.ok(html.includes('data-press="') && !/data-a=|data-act=/.test(html), which);
  }
  BUTTONS.fresh(w); assert.deepEqual(w, {});
  assert.equal(BUTTONS.draw('lock', null, w, x), '');
  assert.equal(BUTTONS.draw('nothing', m, w, x), '');
}

// ---- Buttons ----
{
  const m = hatch(), w = {}, x = place();
  let t = text(BUTTONS.draw('lock', m, w, x));
  assert.match(t, /Child Lock Buttons are Unlocked Locked Lock automatically Never Change While locked, presses are ignored\. Night light button still works\. Program buttons Hatch actions and Home Assistant events Night light button 55%/);
  assert.equal(BUTTONS.summary(m), 'Unlocked');
  // Locked by hand: asked of the Hatch, shown at once, seen when the Hatch says so.
  let r = BUTTONS.press('b-lock', '1', '', m, w, x);
  assert.deepEqual(r.ask, { op: 'lock', on: true });
  assert.equal(r.seen(m), false); r.guess(m); assert.equal(r.seen(m), true);
  assert.equal(m.lock, true); assert.equal(m.local_controls.manual_lock, true); assert.equal(BUTTONS.summary(m), 'Locked');
  assert.deepEqual(BUTTONS.press('b-lock', '1', '', m, w, x), {});              // already locked: nothing asked
  // The rule holds the lock: why, and until when. Unlocking lifts it.
  Object.assign(m, { lock: true, lock_by: 2 }); m.local_controls.manual_lock = false; m.local_controls.child_lock = { mode: 1, days: 62, start: 19 * 60, end: 6 * 60 + 30 };
  assert.deepEqual(BUTTONS.words(m), { rule: 'Mon to Fri · 7:00 PM – 6:30 AM', why: 'Automatic · until 6:30 AM' });
  r = BUTTONS.press('b-lock', '0', '', m, w, x); r.guess(m);
  assert.equal(m.lock, false); assert.equal(m.lock_by, 0);
  assert.equal(BUTTONS.words(m).why, 'Automatic · locks at 7:00 PM');
  m.local_controls.clock_24h = true; assert.equal(BUTTONS.words(m).rule, 'Mon to Fri · 19:00 – 06:30');
  m.time = { valid: true, h: 20, m: 0, dow: 6 };                                 // Friday evening, past the start: Monday next
  assert.equal(BUTTONS.words(m).why, 'Automatic · locks Mon 19:00');
  // A Hatch without a choice a button, and one that does not tell the night light: rows left out, not drawn empty.
  delete m.buttons; t = text(BUTTONS.draw('lock', m, w, x));
  assert.ok(!/Program buttons/.test(t) && /Night light button 55%/.test(t));
  delete m.night; assert.ok(!/Night light button \d/.test(text(BUTTONS.draw('lock', m, w, x))));
  assert.equal(BUTTONS.draw('night', m, w, x), ''); assert.equal(BUTTONS.draw('program', m, w, x), '');
}

// ---- Program buttons ----
{
  const m = hatch(), w = {}, x = place();
  let html = BUTTONS.draw('program', m, w, x);
  assert.equal((html.match(/role="switch"/g) || []).length, 8);
  assert.equal((html.match(/aria-checked="true"/g) || []).length, 8);
  assert.match(text(html), /Hatch action Send to Home Assistant Touch ring Tap for next favorite · Hold to turn off Volume Up · down Brightness Up · down Night light Light on · off/);
  let r = BUTTONS.press('b-btn', 'volume', 'tell', m, w, x);
  assert.deepEqual(r.ask, { op: 'button', name: 'volume', tell: false });
  r.guess(m); assert.equal(r.seen(m), true);
  assert.equal(m.buttons.volume_up.tell, false); assert.equal(m.buttons.volume_down.tell, false); assert.equal(m.buttons.volume_up.act, true);
  assert.deepEqual(BUTTONS.press('b-btn', 'volume', 'tell', m, w, x).ask, { op: 'button', name: 'volume', tell: true });
  assert.deepEqual(BUTTONS.press('b-btn', 'touch', 'act', m, w, x).ask, { op: 'button', name: 'touch', act: false });
  assert.deepEqual(BUTTONS.press('b-btn', 'nothing', 'act', m, w, x), {});
  BUTTONS.press('b-btn', 'touch', 'act', m, w, x).guess(m);
  assert.match(text(BUTTONS.draw('program', m, w, x)), /Touch ring Home Assistant only/);
  BUTTONS.press('b-btn', 'touch', 'tell', m, w, x).guess(m);
  assert.match(text(BUTTONS.draw('program', m, w, x)), /Touch ring No action/);
  m.lock = true; html = BUTTONS.draw('program', m, w, x);
  assert.equal((text(html).match(/Child Lock on/g) || []).length, 3);
  assert.match(text(html), /Night light Light on · off/);
}

// ---- Lock automatically: chosen on the screen, sent by Save alone ----
{
  const m = hatch(), w = {}, x = place();
  assert.match(text(BUTTONS.draw('lockrule', m, w, x)), /^Never At set times While light or sound is on Save$/);
  assert.deepEqual(BUTTONS.press('b-mode', '1', '', m, w, x), {});
  assert.deepEqual(w.rule, { mode: 1, days: 127, start: 1140, end: 420 });
  assert.equal(m.local_controls.child_lock.mode, 0);                              // the Hatch's own is not touched
  const html = BUTTONS.draw('lockrule', m, w, x);
  assert.ok(html.includes('data-k="b-start" value="19:00"') && html.includes('data-k="b-end" value="07:00"'));
  assert.equal((html.match(/class="day sel"/g) || []).length, 7);
  assert.equal(BUTTONS.change('b-start', '20:15', m, w, x), true); assert.equal(w.rule.start, 1215);
  assert.equal(BUTTONS.change('b-end', '', m, w, x), true); assert.equal(w.rule.end, 420);   // an emptied box changes nothing
  assert.equal(BUTTONS.change('zone', 'x', m, w, x), false);                      // not one of these screens'
  for (let d = 0; d < 7; d++) BUTTONS.press('b-day', String(d), '', m, w, x);
  assert.deepEqual(BUTTONS.press('b-rule-save', '', '', m, w, x), { say: 'Choose at least one day' });
  BUTTONS.press('b-day', '1', '', m, w, x); BUTTONS.change('b-end', '20:15', m, w, x);
  assert.deepEqual(BUTTONS.press('b-rule-save', '', '', m, w, x), { say: 'Choose two different times' });
  BUTTONS.change('b-end', '06:30', m, w, x);
  const r = BUTTONS.press('b-rule-save', '', '', m, w, x);
  assert.deepEqual(r.ask, { op: 'local_controls', clock_24h: false, clock: { mode: 0, days: 127, start: 0, end: 0 }, child_lock: { mode: 1, days: 2, start: 1215, end: 390 } });
  assert.equal(r.go, 'lock'); assert.equal(r.say, 'Saved');
  assert.equal(r.seen(m), false); r.guess(m); assert.equal(r.seen(m), true); r.done(); assert.equal(w.rule, undefined);
  // Left without Save: forgotten.
  BUTTONS.press('b-mode', '2', '', m, w, x); assert.equal(w.rule.mode, 2); BUTTONS.fresh(w);
  assert.ok(/class="opt on"[^>]*="b-mode" data-v="1"/.test(BUTTONS.draw('lockrule', m, {}, x)));
}

// ---- Night light button ----
{
  const m = hatch(), w = {}, x = place(false);
  let html = BUTTONS.draw('night', m, w, x);
  assert.ok(/="b-night-save" disabled>Saved</.test(html) && html.includes('data-k="b-hue"') && html.includes('data-k="b-level" value="55"'));
  assert.ok(/class="sw sel" title="Warm white"/.test(html) && html.includes('="b-night-color" data-v="255,0,0,0"') && html.includes('--c:rgb(0,0,255)'));
  assert.deepEqual(BUTTONS.press('b-night-color', '255,0,0,0', '', m, w, x), {});
  assert.equal(BUTTONS.change('b-level', '17', m, w, x), true);
  assert.deepEqual(w.night, { rgbw: [255, 0, 0, 0], b: 17 });
  assert.deepEqual(m.night, { rgbw: [0, 0, 0, 255], b: 55 });                     // nothing of the Hatch's changed yet
  html = BUTTONS.draw('night', m, w, x);
  assert.ok(/="b-night-save" >Save</.test(html) && /class="sw sel" title="Red"/.test(html) && html.includes('value="17"'));
  BUTTONS.press('b-night-color', 'not a color', '', m, w, x); assert.deepEqual(w.night.rgbw, [255, 0, 0, 0]);
  BUTTONS.change('b-level', '900', m, w, x); assert.equal(w.night.b, 100);
  BUTTONS.change('b-level', '0', m, w, x); assert.equal(w.night.b, 1);
  BUTTONS.change('b-hue', '123', m, w, x); assert.deepEqual(w.night, { rgbw: [123, 1, 2, 0], b: 1 });
  assert.ok(/class="hue sel"/.test(BUTTONS.draw('night', m, w, x)));              // not one of the named colors: the slider is lit
  let r = BUTTONS.press('b-night-save', '', '', m, w, x);
  assert.deepEqual(r.ask, { op: 'night', rgbw: [123, 1, 2, 0], b: 1 }); assert.equal(r.say, 'Saved');
  assert.equal(r.seen(m), false); r.guess(m); assert.equal(r.seen(m), true); r.done(); assert.equal(w.night, undefined);
  assert.ok(/="b-night-save" disabled>Saved</.test(BUTTONS.draw('night', m, w, x)));
  // "Use the light as it is now": only with the light on, and then asked without a color.
  assert.deepEqual(BUTTONS.press('b-night-cap', '', '', m, w, x), { say: 'Turn the light on first, the way the button should have it' });
  r = BUTTONS.press('b-night-cap', '', '', m, w, place(true));
  assert.deepEqual(r.ask, { op: 'night' }); assert.equal(r.say, 'The night light button now turns on this light');
  // A press that is not these screens' is not answered at all.
  assert.equal(BUTTONS.press('set', 'night', '', m, w, x), null);
  // A Hatch that tells only its night light (an earlier firmware, through the card): the screen is still drawn.
  assert.ok(BUTTONS.draw('night', { night: { rgbw: [0, 0, 255, 0], b: 9 } }, {}, x).includes('class="sw sel" title="Blue"'));
  assert.deepEqual(BUTTONS.press('b-lock', '1', '', { night: m.night }, {}, x), {});
}

// ---- the looks: only what both places have ----
{
  const css = fs.readFileSync(PAGE + 'buttons.css', 'utf8');
  const used = [...new Set([...css.matchAll(/var\((--[\w-]+)/g)].map((v) => v[1]))].sort();
  const both = ['--accent', '--accent-ink', '--mute', '--raise'], own = ['--c', '--hair'];
  assert.deepEqual(used.filter((v) => !both.includes(v) && !own.includes(v)), []);
  assert.ok(used.includes('--raise') && used.includes('--mute') && used.includes('--accent'));
  // --hair is the page's alone: always with what to use where it is not there.
  assert.equal((css.match(/var\(--hair/g) || []).length, (css.match(/var\(--hair,var\(--raise\)\)/g) || []).length);
  // Every class the screens are drawn with and the sheet has a rule for is the sheet's own or one both places have.
  assert.ok(!/#[\w-]+\s*\{|\bbody\b|:root/.test(css));
}
console.log('buttons ok');
