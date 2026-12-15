/* ---------- Settings, Buttons: Child Lock, Lock automatically, Program buttons, Night light button ---------- */
// ONE FILE FOR TWO PLACES. The Hatch's own page is built from this file (build_page.py), and the Home Assistant card
// carries it word for word between its PAGE-PART marks (the card's tools/page_parts.mjs puts it there; a test of the
// card fails when the two differ). What these screens show, say and ask of the Hatch is written here and nowhere else;
// how they look is buttons.css, shared the same way. Nothing of the page or of the card is used in here. What a place
// has of its own comes in as `x`.
//
//   m  what the Hatch says: the page's state, or its answer to {"op":"controls"}. Read here: time, lock, lock_by,
//      local_controls, buttons (absent: this Hatch has no such choice), night ({ rgbw, b }: what the night light
//      button turns on; absent on a firmware before 2026.12.68). The Night light button screen needs only `night`.
//   w  what is being chosen and is not saved yet: an object the place keeps for as long as one Hatch is open, {} at
//      first. w.rule (Lock automatically), w.night (Night light button). fresh(w) forgets both: a place calls it
//      whenever someone goes to another screen.
//   x  the place: x.a (the attribute a press is named by), x.lit (the Hatch's light is on now), x.colors (the named
//      colors, [name, rgbw] each), x.css(rgbw) (a color for the screen), x.hue(rgbw) and x.fromHue(0..359) (the
//      any-color slider), x.level(per cent, key) (the place's brightness slider, with data-k="key").
//
// draw(which, m, w, x) gives a screen's content. press(...) and change(...) take what was pressed or changed.
// press() answers null (not one of these screens' presses) or what follows from it:
//   ask    a request for the Hatch ({ op, ... }); without one, nothing is asked and the screen is only drawn again
//   guess  (m) => changes m to what the Hatch will say, to show until it has answered; seen(m): it now says so
//   done   called once the Hatch has said yes;  go: the screen to show then;  say: a line to show then (or at once,
//          when nothing is asked)
const BUTTONS = (() => {
  // The screens: title, and the screen "back" goes to ("": the Settings list).
  const CLOCK = ["Always", "In a time window", "While light or sound is on", "While light and sound are off"];
  const TITLES = { clockrule: ["When it shows", "clock"], lock: ["Buttons", ""], program: ["Program buttons", "lock"], lockrule: ["Lock automatically", "lock"], night: ["Night light button", "lock"] };
  // The rows of Program buttons: what the Hatch calls the button (or the pair, without _up and _down), its name, its job.
  const ROWS = [["touch", "Touch ring", "Tap for next favorite · Hold to turn off"], ["volume", "Volume", "Up · down"], ["brightness", "Brightness", "Up · down"], ["night_light", "Night light", "Light on · off"]];
  const DAY = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"], LETTER = ["S", "M", "T", "W", "T", "F", "S"];
  const pic = (d) => `<svg class="bp" viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${d}"/></svg>`;
  const LOCK = pic("M6 11h12v9H6zM8.5 11V8a3.5 3.5 0 0 1 7 0v3"), GO = pic("M9 5l7 7-7 7");
  const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
  const hhmm = (minute) => `${String(Math.floor(minute / 60)).padStart(2, "0")}:${String(minute % 60).padStart(2, "0")}`;
  const clock = (minute, h24) => (h24 ? hhmm(minute) : `${((Math.floor(minute / 60) + 11) % 12) + 1}:${String(minute % 60).padStart(2, "0")} ${minute < 720 ? "AM" : "PM"}`);
  // One row's buttons as the Hatch tells them (a pair has two).
  const of = (m, k) => [k, k + "_up", k + "_down"].map((n) => (m.buttons || {})[n]).filter(Boolean);
  const ruleOf = (m, w) => w.rule || (w.rule = { ...m.local_controls[w.clock ? "clock" : "child_lock"] });
  const nightOf = (m, w) => w.night || m.night || { rgbw: [0, 0, 0, 255], b: 50 };
  const hasNight = (m) => !!m.night && (!m.buttons || !!m.buttons.night_light);
  const colorOf = (v) => String(v).replace(/[^\d,]/g, "").split(",").map(Number);
  // Child Lock's own rule in words, and the line under "Buttons are": why it is locked now, or when it locks next.
  function words(m) {
    const c = m.local_controls, r = c.child_lock, t = m.time || {}, at = (minute) => clock(minute, c.clock_24h);
    const days = r.days === 127 ? "Every day" : r.days === 62 ? "Mon to Fri" : r.days === 65 ? "Sat, Sun" : DAY.filter((n, d) => r.days & (1 << d)).map((n) => n.slice(0, 3)).join(", ");
    const rule = r.mode === 1 ? `${days} · ${at(r.start)} – ${at(r.end)}` : r.mode === 2 ? "While light or sound is on" : "Never";
    let why = "";
    if (m.lock) why = c.manual_lock ? "" : m.lock_by & 2 ? `Automatic · until ${at(r.end)}` : m.lock_by & 4 ? "Automatic · while light or sound is on" : m.lock_by & 1 ? "Automatic · while this plays" : "";
    else if (r.mode === 2) why = "Automatic · locks when light or sound is on";
    else if (r.mode === 1) {
      // The next start: today if it is still ahead, else the next day the rule names (a day's name when that is not within a day).
      const now = t.h * 60 + t.m, d0 = (t.dow + 6) % 7;
      let k = 0;
      while (k < 8 && !(r.days & (1 << ((d0 + k) % 7)) && (k > 0 || now < r.start))) k++;
      why = `Automatic · locks ${!t.valid || k === 0 || (k === 1 && now >= r.start) ? "at" : DAY[(d0 + k) % 7].slice(0, 3)} ${at(r.start)}`;
    }
    return { rule, why };
  }
  // The line beside "Buttons" in the Settings list.
  const summary = (m) => (m.lock ? "Locked" : "Unlocked");
  function draw(which, m, w, x) {
    if (!m || (which !== "night" && !m.local_controls)) return "";
    const a = (name, v) => `${x.a}="${name}"${v == null ? "" : ` data-v="${v}"`}`;
    const nav = (to, title, small) => `<button class="navrow plain" ${a("set", to)}><span class="two">${title}<small>${small}</small></span>${GO}</button>`;
    if (which === "lock") {
      const t = words(m), on = !!m.lock, n = m.night;
      const rows = (m.buttons ? nav("program", TITLES.program[0], "Hatch actions and Home Assistant events") : "")
        + (hasNight(m) ? nav("night", TITLES.night[0], `<i class="nd" style="--c:${x.css(n.rgbw)}"></i>${n.b}%`) : "");
      return `<h3 class="sec">Child Lock</h3><section><div class="line bl wrap"><span>Buttons are</span><div class="seg mini st" role="group" aria-label="Child Lock">${[[0, "Unlocked"], [1, "Locked"]].map(([v, l]) => `<button class="${on === !!v ? "on" : ""}" ${a("b-lock", v)} aria-pressed="${on === !!v}">${l}</button>`).join("")}</div>${t.why ? `<small class="why${on ? " on" : ""}">${on ? LOCK : ""}${t.why}</small>` : ""}</div>
      <div class="line bl"><span class="two">${TITLES.lockrule[0]}<small>${t.rule}</small></span><button class="small" ${a("set", "lockrule")}>Change</button></div>
      <p class="inl">While locked, presses are ignored.${!m.buttons || m.buttons.night_light ? "<br>Night light button still works." : ""}</p></section>
      ${rows ? `<section class="navs">${rows}</section>` : ""}`;
    }
    if (which === "program") {
      if (!m.buttons) return "";
      const row = ([k, name, job]) => {
        const b = of(m, k), held = m.lock && k !== "night_light";
        if (!b.length) return "";
        const sw = (f, l) => { const on = b.every((one) => one[f]); return `<span class="c"><button class="sw-t ${on ? "on" : ""}" role="switch" aria-checked="${on}" aria-label="${name} ${l}" ${a("b-btn", k)} data-f="${f}"><i></i></button></span>`; };
        const local = b.some((one) => one.act), report = b.some((one) => one.tell);
        const state = local ? job : (report ? "Home Assistant only" : "No action");
        return `<span class="n">${name}<small class="${held ? "on" : ""}">${held ? `${LOCK}Child Lock on` : state}</small></span>${sw("act", "controls the Hatch")}${sw("tell", "is sent to Home Assistant")}`;
      };
      return `<section><div class="bt"><span></span><span class="h">Hatch<br>action</span><span class="h">Send to Home<br>Assistant</span>${ROWS.map(row).join("")}</div>
      <p class="inl">Home Assistant gestures<br>Tap · Double tap · Triple tap · Hold</p></section>`;
    }
    if (which === "lockrule" || which === "clockrule") {
      w.clock = which === "clockrule";
      const r = ruleOf(m, w), opt = (mode, l) => `<button class="opt ${r.mode === mode ? "on" : ""}" ${a("b-mode", mode)} role="radio" aria-checked="${r.mode === mode}"><i class="rd"></i>${l}</button>`;
      return `<section role="radiogroup" aria-label="${TITLES[which][0]}">${opt(0, w.clock ? CLOCK[0] : "Never")}${opt(1, w.clock ? CLOCK[1] : "At set times")}
      ${r.mode === 1 ? `<div class="times"><input type="time" data-k="b-start" value="${hhmm(r.start)}" aria-label="From"><span>to</span><input type="time" data-k="b-end" value="${hhmm(r.end)}" aria-label="Until"></div>
      <div class="days in">${LETTER.map((l, d) => `<button class="day ${r.days & (1 << d) ? "sel" : ""}" ${a("b-day", d)} aria-label="${DAY[d]}" aria-pressed="${!!(r.days & (1 << d))}">${l}</button>`).join("")}</div>` : ""}
      ${opt(2, CLOCK[2])}${w.clock ? opt(3, CLOCK[3]) : ""}</section>
      ${!w.clock && r.mode ? `<p class="hint">${r.mode === 1 ? "Unlocks by itself when the time is over." : "Unlocks by itself when light and sound are off."}</p>` : ""}
      <button class="primary bgo" ${a("b-rule-save")}>Save</button>`;
    }
    if (which === "night") {
      if (!m.night) return "";
      const n = nightOf(m, w), kept = same(n, m.night), named = x.colors.some(([, c]) => same(c, n.rgbw)), h = x.hue(n.rgbw);
      return `<section><div class="swatches">${x.colors.map(([name, c]) => `<button class="sw ${same(c, n.rgbw) ? "sel" : ""}" title="${name}" aria-label="${name}" aria-pressed="${same(c, n.rgbw)}" style="--c:${x.css(c)}" ${a("b-night-color", c.join(","))}></button>`).join("")}</div>
      <input class="hue ${named ? "" : "sel"}" type="range" min="0" max="359" value="${h}" style="--h:hsl(${h} 100% 55%)" data-k="b-hue" aria-label="Any color">
      ${x.level(n.b, "b-level")}</section>
      <button class="primary bgo" ${a("b-night-save")} ${kept ? "disabled" : ""}>${kept ? "Saved" : "Save"}</button>
      <button class="ghost bgo" ${a("b-night-cap")}>Use the light as it is now</button>`;
    }
    return "";
  }
  // A press: `a` its name, `v` its data-v, `f` its data-f.
  function press(a, v, f, m, w, x) {
    if (!/^b-/.test(a) || !m) return null;
    if (!/^b-night-/.test(a) && !m.local_controls) return {};
    if (a === "b-lock") {
      const on = v === "1" || v === 1;
      if (on === !!m.lock) return {};
      return { ask: { op: "lock", on }, guess: (s) => { s.lock = on; s.local_controls.manual_lock = on; if (!on) s.lock_by = 0; }, seen: (s) => !!s.lock === on };
    }
    if (a === "b-btn") {
      const b = of(m, v), field = f === "tell" ? "tell" : "act";
      if (!b.length) return {};
      const on = !b.every((one) => one[field]);
      return { ask: { op: "button", name: v, [field]: on }, guess: (s) => of(s, v).forEach((one) => { one[field] = on; }), seen: (s) => of(s, v).every((one) => one[field] === on) };
    }
    if (a === "b-mode") { const r = ruleOf(m, w); r.mode = Number(v); if (r.mode === 1 && r.start === r.end) { r.start = 19 * 60; r.end = 7 * 60; } if (r.mode === 1 && !r.days) r.days = 127; return {}; }
    if (a === "b-day") { ruleOf(m, w).days ^= 1 << Number(v); return {}; }
    if (a === "b-rule-save") {
      const r = ruleOf(m, w), c = m.local_controls;
      if (r.mode === 1 && (!r.days || r.start === r.end)) return { say: !r.days ? "Choose at least one day" : "Choose two different times" };
      const key = w.clock ? "clock" : "child_lock", saved = { ...r };
      return { ask: { op: "local_controls", clock_24h: c.clock_24h, clock: c.clock, child_lock: c.child_lock, [key]: saved },
        guess: (s) => { s.local_controls[key] = saved; }, seen: (s) => same(s.local_controls[key], saved),
        done: () => fresh(w), go: w.clock ? "clock" : "lock", say: "Saved" };
    }
    if (a === "b-night-color") { const c = colorOf(v); if (c.length === 4 && c.every(Number.isFinite)) w.night = { rgbw: c, b: nightOf(m, w).b }; return {}; }
    if (a === "b-night-save") {
      const n = nightOf(m, w), want = { rgbw: n.rgbw.slice(), b: n.b };
      return { ask: { op: "night", ...want }, guess: (s) => { s.night = want; }, seen: (s) => same(s.night, want), done: () => { delete w.night; }, say: "Saved" };
    }
    if (a === "b-night-cap") {
      if (!x.lit) return { say: "Turn the light on first, the way the button should have it" };
      return { ask: { op: "night" }, done: () => { delete w.night; }, say: "The night light button now turns on this light" };
    }
    return {};
  }
  // A box or slider changed: `k` its data-k, `value` what it holds. True when it was one of these screens'.
  function change(k, value, m, w, x) {
    if (!/^b-/.test(k) || !m) return false;
    if (k === "b-start" || k === "b-end") {
      if (!m.local_controls) return true;
      const [h, min] = String(value).split(":").map(Number);
      if (Number.isFinite(h) && Number.isFinite(min)) ruleOf(m, w)[k === "b-start" ? "start" : "end"] = h * 60 + min;
    } else if (k === "b-hue") w.night = { rgbw: x.fromHue(Number(value)), b: nightOf(m, w).b };
    else if (k === "b-level") w.night = { rgbw: nightOf(m, w).rgbw.slice(), b: Math.max(1, Math.min(100, Math.round(Number(value)) || 1)) };
    return true;
  }
  const fresh = (w) => { delete w.rule; delete w.clock; delete w.night; };
  return { CLOCK, TITLES, ROWS, words, summary, draw, press, change, fresh };
})();
