function health(s) {
  const h = s.health || {}, bad = [];
  if (h.card) bad.push("The card with the sounds isn't working: sounds from it won't play.");
  if (h.amp) bad.push("The speaker's amplifier didn't switch on: sound may be silent.");
  if (h.stuck) bad.push("The sound player is stuck: new sounds are refused until a restart.");
  if (h.reconnecting) bad.push("A stream broke off and the Hatch is asking for the rest.");
  return `${bad.length ? bad.map((b) => `<div class="warn bad">${esc(b)}</div>`).join("") : '<p class="hint flat">No problems reported.</p>'}
    <dl class="kv">${h.restart ? `<dt>Last start</dt><dd>${esc(h.restart)}</dd>` : ""}${h.starts != null ? `<dt>Times started</dt><dd>${h.starts}</dd>` : ""}</dl>`;
}
async function loadRecent() { try { S.recent = await get("/api/recent"); } catch (e) { say("Can't reach the Hatch"); } render(); }
function recentList() {
  const r = S.recent; if (!r) return "";
  if (!r.recent.length) return '<p class="hint flat">Nothing yet since the Hatch started.</p>';
  const when = (x) => x.at ? new Date(x.at * 1000).toLocaleString([], { weekday: "short", hour: "numeric", minute: "2-digit" })
    : `${Math.max(0, Math.round((r.up - x.up) / 60))} min ago`;
  return `<ul class="recent">${r.recent.map((x) => `<li><b>${esc(x.what.replace(/^Played (.+)$/, (m, f) => `Played ${stemTitle(f)}`))}</b><small>${esc(x.who)} · ${esc(when(x))}</small></li>`).join("")}</ul>`;
}
// Settings: a short list, each line with what it is set to now; a tap opens that group on a screen of its own.
const SETS = { clock: "Clock", lock: "Buttons", sound: "Sound", updates: "Updates", wifi: "Wi-Fi", about: "About", recent: "Recent" };
// A screen under one of the groups: its title and the group it goes back to.
const SUBS = { program: ["Program buttons", "lock"] };
// The rows of Program buttons: what the Hatch calls the button (or the pair, without _up and _down), its name, its job.
const BUTTON_ROWS = [["touch", "Top ring", "Next favorite · hold: all off"], ["volume", "Volume", "Up · down"], ["brightness", "Brightness", "Up · down"], ["night_light", "Night light", "Light on · off"]];
const buttonsOf = (s, k) => [k, k + "_up", k + "_down"].map((n) => (s.buttons || {})[n]).filter(Boolean);
// Child Lock's own rule in words, and the line under "Buttons are": why it is locked now, or when it locks next.
function lockWords(s) {
  const c = s.local_controls, r = c.child_lock, t = s.time, at = (m) => c.clock_24h ? minuteText(m) : fmtTime(Math.floor(m / 60), m % 60);
  const days = r.days === 127 ? "Every day" : r.days === 62 ? "Mon to Fri" : r.days === 65 ? "Sat, Sun" : DAY_NAMES.filter((n, d) => r.days & (1 << d)).map((n) => n.slice(0, 3)).join(", ");
  const rule = r.mode === 1 ? `${days} · ${at(r.start)} – ${at(r.end)}` : r.mode === 2 ? "While light or sound is on" : "Never";
  let why = "";
  if (s.lock) why = c.manual_lock ? "" : s.lock_by & 2 ? `Automatic · until ${at(r.end)}` : s.lock_by & 4 ? "Automatic · while light or sound is on" : s.lock_by & 1 ? "Automatic · while this plays" : "";
  else if (r.mode === 2) why = "Automatic · locks when light or sound is on";
  else if (r.mode === 1) {
    // The next start: today if it is still ahead, else the next day the rule names (a day's name when that is not within a day).
    const now = t.h * 60 + t.m, d0 = (t.dow + 6) % 7;
    let k = 0;
    while (k < 8 && !(r.days & (1 << ((d0 + k) % 7)) && (k > 0 || now < r.start))) k++;
    why = `Automatic · locks ${!t.valid || k === 0 || (k === 1 && now >= r.start) ? "at" : DAY_NAMES[(d0 + k) % 7].slice(0, 3)} ${at(r.start)}`;
  }
  return { rule, why };
}
function more() {
  const s = S.s, t = s.time, z = zoneName(t), mine = browserZone(), c = s.local_controls, u = s.update;
  const pw = powerOf(s), power = pw ? pw.text : "Plugged in";
  const RULE = { clock: ["Always", "In a time window", "While light or sound is on", "While light and sound are off"] };
  if (S.set === "clock") return `<section><div class="line"><span class="two">Show the time</span>${toggle("showclock", s.clock.show, "Show the clock")}</div>
      ${s.clock.show || s.clock.text === undefined ? "" : `<label class="field">Text instead of the time<input type="text" maxlength="128" data-k="clocktext" value="${esc(s.clock.text)}" placeholder="e.g. SLEEP"></label>`}
      <div class="line"><span class="two">24-hour</span>${toggle("clock24", c.clock_24h, "24-hour time")}</div>
      <div class="line"><span class="two">When it shows<small>${RULE.clock[c.clock.mode] || ""}</small></span><button class="small" data-a="controls" data-v="clock">Change</button></div>
      <label class="field">Timezone<select data-k="zone"><option value="">${esc(z)}</option>${t.zone_from === "page" ? `<option value="@auto">Automatic${t.ha ? ` (Home Assistant: ${esc(zoneNamed(t.ha))})` : s.ha ? " (Home Assistant)" : ""}</option>` : ""}${ZONES.filter((x) => x[0] !== z).map((x, i) => `<option value="${esc(x[0])}">${esc(x[0])}</option>`).join("")}</select></label>
      <p class="hint flat" id="zone-from">${ZONE_FROM[t.zone_from] || ""}${t.zone_from === "page" && t.ha ? ` · Home Assistant: ${esc(zoneNamed(t.ha))}` : ""}</p>
      ${mine && mine[0] !== z ? `<button class="ghost wide" data-a="zonehere">Use this phone's: ${esc(mine[0])}</button>` : ""}
      <p class="hint flat">${s.time.valid ? `The Hatch's clock says ${c.clock_24h ? minuteText(s.time.h * 60 + s.time.m) : fmtTime(s.time.h, s.time.m)}, ${DAY_NAMES[(s.time.dow + 6) % 7]}.` : "The Hatch doesn't know the time yet."}</p>
      ${s.time.valid ? "" : '<button class="ghost wide" data-a="timehere">Set time from this phone</button>'}</section>`;
  if (S.set === "lock") {
    const w = lockWords(s);
    return `<h3 class="sec">Child Lock</h3><section><div class="line wrap"><span>Buttons are</span><div class="seg mini st" role="group" aria-label="Child Lock">${[[0, "Unlocked"], [1, "Locked"]].map(([v, l]) => `<button class="${!!s.lock == !!v ? "on" : ""}" data-a="lock" data-v="${v}" aria-pressed="${!!s.lock == !!v}">${l}</button>`).join("")}</div>${w.why ? `<small class="why${s.lock ? " on" : ""}">${s.lock ? I.lock : ""}${w.why}</small>` : ""}</div>
      <div class="line"><span class="two">Lock automatically<small>${w.rule}</small></span><button class="small" data-a="controls" data-v="child_lock">Change</button></div>
      <p class="inl">While locked, presses are ignored.${!s.buttons || s.buttons.night_light ? "<br>Night light button still works." : ""}</p></section>
      <section class="navs"><button class="navrow plain" data-a="set" data-v="program"><span class="two">Program buttons<small>What each button controls and sends</small></span>${I.go}</button></section>`;
  }
  if (S.set === "program") {
    const row = ([k, name, job]) => {
      const b = buttonsOf(s, k), held = s.lock && k !== "night_light";
      if (!b.length) return "";
      const sw = (f, l) => `<span class="c">${toggle("button", b.every((x) => x[f]), `${name} ${l}`, `data-v="${k}" data-f="${f}"`)}</span>`;
      return `<span class="n">${name}<small class="${held ? "on" : ""}">${held ? `${I.lock}Child Lock on` : job}</small></span>${sw("act", "controls the Hatch")}${sw("tell", "is sent to Home Assistant")}`;
    };
    return `${s.buttons ? `<section><div class="bt"><span></span><span class="h">Control<br>Hatch</span><span class="h">Sent to Home<br>Assistant</span>${BUTTON_ROWS.map(row).join("")}</div>
      <p class="inl">Home Assistant can use a single, double or triple tap, or a hold.<br>With Control Hatch off, that button doesn't change the Hatch.</p></section>` : ""}
      <section><div class="line"><span class="two">Night light button<small>Saves the light as it is now</small></span><button class="small" data-a="night">Save</button></div></section>`;
  }
  if (S.set === "sound") return `<section><div class="lbl">Loudest volume</div><div class="row">${I.vol}<input type="range" min="10" max="100" step="5" value="${held("loudest", s.loudest)}" style="--p:${held("loudest", s.loudest)}%" data-k="loudest" aria-label="Loudest volume"><span class="val">${held("loudest", s.loudest)}%</span></div>
      <div class="line"><span class="two">Wake-up alarms<small>${c.alarms_enabled ? "On" : "Paused"}</small></span>${toggle("alarms", c.alarms_enabled, "Wake-up alarms")}</div>
      ${s.spoken !== undefined ? `<div class="line"><span class="two">Spoken messages<small>${s.spoken ? "On" : "Off"}</small></span>${toggle("spoken", s.spoken, "Spoken messages")}</div>` : ""}
      <div class="line"><span class="two">Sounds on the card<small>${S.files ? `${S.files.length} read` : "Not read yet"}</small></span><button class="small" data-a="readfiles" data-v="1">${S.reading ? "Reading…" : "Refresh"}</button></div>
      ${stockLines()}</section>`;
  if (S.set === "updates" && u) return `<section><div class="line"><span class="two">Firmware<small>${esc(s.update.current)}${s.update.state === 2 ? ` · ${esc(s.update.latest)} is ${s.update.older ? "older" : "ready"}` : s.update.state === 1 ? " · up to date" : s.update.state === 3 ? " · installing" : s.update.state === 4 ? " · couldn't check" : ""}${s.update.refused ? `<br>${esc(s.update.refused)}` : ""}${s.update.unchecked ? "<br>Updates are not signature-checked" : ""}</small></span>${s.update.state === 3 ? `<span class="val">${s.update.progress != null ? s.update.progress + "%" : "…"}</span>` : s.update.state === 2 ? (s.update.older ? '<button class="small" data-a="fw-older">Install this older version</button>' : '<button class="small on" data-a="fw-install">Update</button>') : '<button class="small" data-a="fw-check">Check</button>'}</div>${s.update.auto != null ? `<div class="line"><span class="two">Update automatically<small>2 AM</small></span>${toggle("fw-auto", s.update.auto, "Update automatically")}</div>` : ""}${s.update.early != null ? `<div class="line"><span class="two">New versions early</span>${toggle("fw-early", s.update.early, "New versions early")}</div>` : ""}${s.update.address != null ? `<label class="field">Update address<input type="url" maxlength="200" data-k="fw-address" value="${esc(s.update.address)}" placeholder="Built in" autocomplete="off" autocapitalize="off" spellcheck="false"></label>` : ""}</section>`;
  if (S.set === "wifi") return `<section><dl class="kv"><dt>Network</dt><dd>${esc(s.wifi.ssid)} (${s.wifi.rssi} dBm)</dd><dt>Address</dt><dd>${esc(s.wifi.ip)}</dd><dt>Home Assistant</dt><dd>${s.ha ? "Connected" : "Not connected"}</dd></dl>
      ${s.travel ? `<div class="line"><span class="two">Travel mode<small>Wi-Fi off</small></span>${toggle("travel", s.travel.on, "Travel mode")}</div>` : ""}
      <div class="line"><span class="two">Address on the Hatch's clock</span><button class="small" data-a="address">Show</button></div>
      ${s.browser_password ? `<div class="line"><span class="two">Page password<small>${s.has_password ? "Sign in as hatch" : "None"}</small></span><button class="small" data-a="password-open">${s.has_password ? "Change" : "Set"}</button>${s.has_password && !s.first_login ? '<button class="small" data-a="password-clear">Remove</button>' : ""}</div>` : ""}</section>`;
  if (S.set === "about") return `<section>${health(s)}<dl class="kv"><dt>Power</dt><dd>${power}</dd>${pw && pw.more ? `<dt>Charging</dt><dd>${pw.more}</dd>` : ""}
      <dt>Running for</dt><dd>${s.up >= 86400 ? `${Math.floor(s.up / 86400)} d ` : ""}${Math.floor((s.up % 86400) / 3600)} h ${Math.floor((s.up % 3600) / 60)} min</dd><dt>Firmware</dt><dd>${esc(s.fw)}</dd>
      ${S.about?.update_password_in_ha ? "<dt>Update password</dt><dd>Shown in Home Assistant</dd>" : ""}</dl></section>`;
  if (S.set === "recent") return `<section>${recentList()}<button class="ghost wide" data-a="recent">${S.recent ? "Refresh" : "Show what happened lately"}</button></section>`;
  const h = s.health || {}, bad = ["card", "amp", "stuck", "reconnecting"].filter((k) => h[k]).length;
  const now = { clock: [s.clock.show ? (c.clock_24h ? "24-hour" : "12-hour") : "Off", z].join(" · "), lock: s.lock ? "Locked" : "Unlocked",
    sound: `Loudest ${s.loudest}%${c.alarms_enabled ? "" : " · alarms paused"}`,
    updates: u ? `${u.current}${u.state === 2 ? ` · ${u.latest} is ${u.older ? "older" : "ready"}` : u.state === 1 ? " · up to date" : u.state === 3 ? " · installing" : u.state === 4 ? " · couldn't check" : ""}` : "",
    wifi: s.travel && s.travel.on ? "Travel mode" : s.wifi.ssid, about: bad ? `${bad} ${bad === 1 ? "problem" : "problems"}` : power, recent: "" };
  const ICON = { clock: I.clock, lock: I.lock, sound: I.vol, updates: I.get, wifi: I.wifi, about: I.info, recent: I.list };
  return `<div class="title"><h2>Settings</h2></div>
    ${s.setup ? `<section><label class="field">Home Wi-Fi name<input type="text" id="setup-ssid" maxlength="32" autocomplete="off"></label>
      <label class="field">Home Wi-Fi password<input type="password" id="setup-password" maxlength="63" autocomplete="new-password"></label>
      <button class="primary" data-a="wifi-setup">Join home Wi-Fi</button></section>` : ""}
    <section class="navs"><label class="navrow name"><span class="ni">${I.pencil}</span><span>Name</span><input class="bare" type="text" ${labelMax()} data-k="label" value="${esc(s.label)}" placeholder="${esc(s.name)}" aria-label="This Hatch's name"></label>
      ${Object.keys(SETS).filter((k) => k !== "updates" || u).map((k) => `<button class="navrow${k === "about" && bad ? " bad" : ""}" data-a="set" data-v="${k}"><span class="ni">${ICON[k]}</span><span class="two">${SETS[k]}${now[k] ? `<small>${esc(now[k])}</small>` : ""}</span>${I.go}</button>`).join("")}</section>
    <section><div class="line"><span class="two">Restart the Hatch</span><button class="small" data-a="restart">Restart</button></div>
      ${s.browser_password && !s.first_login && !s.ha ? '<div class="line"><span class="two">Start over<small>Forget everything and set up again</small></span><button class="small" data-a="startover">Start over</button></div>' : ""}</section>`;
}
const minuteText = (minute) => `${String(Math.floor(minute / 60)).padStart(2, "0")}:${String(minute % 60).padStart(2, "0")}`;
function controlsEditor() {
  const c = S.controls;
  const rule = (key, title, modes) => {
    const r = c[key];
    return `<section><label class="field">${title}<select data-k="${key}-mode">${modes.map((label, i) => `<option value="${i}" ${i === r.mode ? "selected" : ""}>${label}</option>`).join("")}</select></label>
      ${r.mode === 1 ? `<div class="field">Days the window starts<div class="days">${DAYS.map((label, d) => `<button class="day ${r.days & (1 << d) ? "sel" : ""}" data-a="rule-day" data-rule="${key}" data-v="${d}" aria-label="${DAY_NAMES[d]}" aria-pressed="${!!(r.days & (1 << d))}">${label}</button>`).join("")}</div></div>
      <label class="field">From<input type="time" data-k="${key}-start" value="${minuteText(r.start)}"></label>
      <label class="field">Until<input type="time" data-k="${key}-end" value="${minuteText(r.end)}"></label>` : ""}</section>`;
  };
  if (c.only !== "child_lock") return rule("clock", "When the clock shows", ["Always show when enabled", "During a scheduled window", "While light or sound is active", "While light and sound are off"]);
  // "Lock automatically": three choices, the times and days under the one they belong to.
  const r = c.child_lock, opt = (m, label) => `<button class="opt ${r.mode === m ? "on" : ""}" data-a="rule-mode" data-v="${m}" role="radio" aria-checked="${r.mode === m}"><i class="rd"></i>${label}</button>`;
  return `<section role="radiogroup" aria-label="Lock automatically">${opt(0, "Never")}${opt(1, "At set times")}
      ${r.mode === 1 ? `<div class="times"><input type="time" data-k="child_lock-start" value="${minuteText(r.start)}" aria-label="From"><span>to</span><input type="time" data-k="child_lock-end" value="${minuteText(r.end)}" aria-label="Until"></div>
      <div class="days in">${DAYS.map((label, d) => `<button class="day ${r.days & (1 << d) ? "sel" : ""}" data-a="rule-day" data-rule="child_lock" data-v="${d}" aria-label="${DAY_NAMES[d]}" aria-pressed="${!!(r.days & (1 << d))}">${label}</button>`).join("")}</div>` : ""}
      ${opt(2, "While light or sound is on")}</section>${r.mode ? `<p class="hint">${r.mode === 1 ? "Unlocks by itself when the time is over." : "Unlocks by itself when light and sound are off."}</p>` : ""}`;
}
