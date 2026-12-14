"use strict";
const D = /*DATA*/{}/*END*/;
/* ---------- small things ---------- */
const $ = (s, r = document) => r.querySelector(s);
// The Hatch's network name is its name in small letters with dashes ("Hatch a1b2c3" is hatch-a1b2c3.local).
const hostName = () => String((S.s && S.s.name) || "hatch").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
// Text onto the clipboard, inside a tap. The page is served over plain http, where a browser does not offer its
// clipboard API: a field off the screen is selected and copied the old way. True: the browser says it is copied.
function copyText(text) {
  const el = document.createElement("textarea");
  el.value = text; el.readOnly = true; el.style.cssText = "position:fixed;top:0;left:0;width:1px;height:1px;opacity:0;font-size:16px";
  document.body.appendChild(el);
  el.focus(); el.select(); el.setSelectionRange(0, text.length);
  let done = false;
  try { done = !!document.execCommand("copy"); } catch (e) { done = false; }
  el.remove();
  return done;
}
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
// Where the Hatch gets its power: a cable, its charging base, or its battery (with the level). Null on a Hatch
// with no battery (a Rest) and until the reading is there.
const battSvg = (pct, bolt) => { const n = Math.round(pct), wide = n > 99, x = bolt ? (wide ? 11.4 : 11) : 14; return `<svg class="bat" viewBox="0 0 31 15" aria-hidden="true"><rect class="bo" width="28" height="15" rx="4.6"/><svg width="${((28 * Math.max(8, Math.min(100, pct))) / 100).toFixed(1)}" height="15"><rect class="lv" width="28" height="15" rx="4.6"/></svg><rect class="bn" x="29.2" y="4.6" width="1.8" height="5.8" rx=".9"/><text x="${x}" y="11.3"${bolt && wide ? ' class="s"' : ""}>${n}</text>${bolt ? `<path class="bz" d="M${wide ? 23.6 : 22.4} 2.6l-3.5 5.6h2.5l-.9 4.2 3.7-5.8h-2.6z"/>` : ""}</svg>`; };
// "about 40 min", "about 6 h 30 min": an estimate is not told to the minute.
const fmtAbout = (min) => { const m = min < 90 ? Math.max(5, Math.round(min / 5) * 5) : Math.round(min / 30) * 30; return m < 60 ? `${m} min` : `${Math.floor(m / 60)} h${m % 60 ? ` ${m % 60} min` : ""}`; };
// The header shows the level always, green and with a bolt while the Hatch has power (full or not, as a phone
// does); Settings says which, and while it charges how long a full charge is away (the Hatch's estimate).
function powerOf(s) {
  const p = s.power || {}, n = p.battery;
  if (n == null) return null;
  // A Hatch on its base reports "battery" for a few seconds now and then: the header does not blink with it.
  if (p.ext || p.wireless) S.powerAt = Date.now();
  const on = !!(p.ext || p.wireless) || Date.now() - (S.powerAt || 0) < 30000;
  const more = p.full_min > 0 ? `Full in about ${fmtAbout(p.full_min)}` : on && p.charging === false && n < 100 ? "Not charging" : "";
  return { icon: battSvg(n, on), text: `${p.ext ? "Plugged in" : p.wireless ? "On its base" : on ? "On power" : "On battery"} · ${n}%`, more, short: `${n}%`, low: !on && n <= 20, chg: on };
}
const GAMMA = 2.8;
const fromEsp = (c) => c.map((v) => Math.round(255 * Math.pow(Math.max(0, Math.min(255, v)) / 255, GAMMA)));
const toEsp = (c) => c.map((v) => Math.round(255 * Math.pow(Math.max(0, Math.min(255, v)) / 255, 1 / GAMMA)));
const RAINBOW_CSS = "linear-gradient(180deg,#8a3cff,#2f6bff,#22d37a,#ffd84a,#ff8a2a,#ff3b3b)";
const CANDLE_CSS = "radial-gradient(circle at 50% 70%,#ffe9a8,#ff9a2a 50%,#b93b0a)", OCEAN_CSS = "linear-gradient(180deg,#1436c9,#14a3ad,#46d69c)", BREATH_CSS = "radial-gradient(circle,var(--c) 30%,transparent 72%)", SOUND_CSS = "url(data:image/svg+xml,%3Csvg%20xmlns=%27http://www.w3.org/2000/svg%27%20viewBox=%270%200%2024%2024%27%20fill=%27none%27%20stroke-linecap=%27round%27%20stroke-linejoin=%27round%27%3E%3Cg%20stroke=%27%230008%27%20stroke-width=%273.6%27%3E%3Cpath%20d=%27M4%209.5h3l4.5-4v13l-4.5-4H4z%27/%3E%3Cpath%20d=%27M15%209a4.2%204.2%200%200%201%200%206M17.8%206.5a8%208%200%200%201%200%2011%27/%3E%3C/g%3E%3Cg%20stroke=%27%23fff%27%20stroke-width=%271.8%27%3E%3Cpath%20d=%27M4%209.5h3l4.5-4v13l-4.5-4H4z%27%20fill=%27%23fff%27/%3E%3Cpath%20d=%27M15%209a4.2%204.2%200%200%201%200%206M17.8%206.5a8%208%200%200%201%200%2011%27/%3E%3C/g%3E%3C/svg%3E) center/62% no-repeat,var(--c)";
// [name, its own colors as CSS ("" for an effect in the light's own color), how a dot in the light's color shows it].
const AURORA_CSS = "linear-gradient(180deg,#22d36a,#19b3c9,#8a3cff)", SUNSET_CSS = "linear-gradient(180deg,#ff8a2a,#ff3b7a,#8a3cd9)", TWINKLE_CSS = "radial-gradient(circle at 30% 32%,#fff 0 9%,transparent 10%),radial-gradient(circle at 68% 62%,#fff 0 7%,transparent 8%),var(--c)";
const FX = { rainbow: ["Rainbow", RAINBOW_CSS], candle: ["Candle", CANDLE_CSS], ocean: ["Ocean", OCEAN_CSS], aurora: ["Aurora", AURORA_CSS], sunset: ["Sunset", SUNSET_CSS],
  breathing: ["Breathing", "", BREATH_CSS], twinkle: ["Twinkle", "", TWINKLE_CSS], sound: ["With the sound", "", SOUND_CSS] };
const fx = (l) => (l.effect && l.effect !== "none" && FX[l.effect] ? l.effect : l.rainbow ? "rainbow" : "");
const setFx = (l, k) => { l.effect = k || "none"; l.rainbow = k === "rainbow"; };
// The effects this Hatch has besides the rainbow, in the order they are offered: those with colors of their own, then
// those in the light's own color.
const fxMore = () => { const has = (S.s && S.s.light.effects) || []; return Object.keys(FX).filter((k) => k !== "rainbow" && has.includes(k)); };
const lampCss = (l) => (FX[fx(l)] && FX[fx(l)][1] ? `background:${FX[fx(l)][1]}` : `--c:${cssColor(l.rgbw)}`);
// Effects in the light's own color: a new color keeps them going.
const ownFx = (k) => !!FX[k] && !FX[k][1] && k !== "rainbow";
const fxBody = (l) => (ownFx(fx(l)) ? { effect: fx(l) } : { effect: "none", rainbow: false });
const cssColor = (c) => {
  if (!c) return "#ffe1b0";
  const named = D.colors.find(([, k]) => k.every((v, i) => Math.abs(v - (c[i] || 0)) <= 3));
  if (named) return named[2];
  const [r, g, b, w = 0] = fromEsp(c);
  if (!r && !g && !b) return w ? "#ffffff" : "#2b3460";
  const mix = (x) => Math.round(x + (255 - x) * (w / 255) * 0.75);
  return `rgb(${mix(r)},${mix(g)},${mix(b)})`;
};
const hueToRgbw = (h) => { const f = (n) => { const k = (n + h / 60) % 6; return Math.round(255 * (1 - Math.max(0, Math.min(k, 4 - k, 1)))); }; return toEsp([f(5), f(3), f(1), 0]); };
const rgbwToHue = (c) => {
  if (!c) return 30;
  const [r, g, b] = fromEsp(c), mx = Math.max(r, g, b), mn = Math.min(r, g, b), d = mx - mn;
  if (!d) return 30;
  const h = mx === r ? ((g - b) / d) % 6 : mx === g ? (b - r) / d + 2 : (r - g) / d + 4;
  return Math.round((h * 60 + 360) % 360);
};
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const fmtTime = (h, m) => `${((h + 11) % 12) + 1}:${String(m).padStart(2, "0")} ${h < 12 ? "AM" : "PM"}`;
const fmtClock = (sec) => { const t = Math.max(0, Math.round(sec)), h = Math.floor(t / 3600), m = Math.floor((t % 3600) / 60), x = String(t % 60).padStart(2, "0"); return h ? `${h}:${String(m).padStart(2, "0")}:${x}` : `${m}:${x}`; };
const FADES = [5, 10, 15, 20, 30, 45, 60], SOUND_INS = [1, 2, 3, 5, 10, 15, 20, 30];
const slowOpts = (now, list) => `<option value="0" ${!now ? "selected" : ""}>At once</option>${list.map((m) => `<option value="${m}" ${now === m ? "selected" : ""}>${fmtMin(m)}</option>`).join("")}`;
const fmtMin = (n) => (n >= 60 ? `${Math.floor(n / 60)} hr${n % 60 ? ` ${n % 60} min` : ""}` : `${n} min`);
const fmtLen = (sec) => (sec >= 3600 ? `${Math.floor(sec / 3600)} hr${Math.round((sec % 3600) / 60) ? ` ${Math.round((sec % 3600) / 60)} min` : ""}` : sec >= 60 ? `${Math.round(sec / 60)} min` : "");
const DAYS = ["S", "M", "T", "W", "T", "F", "S"], DAY_NAMES = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
const DURATIONS = [5, 10, 15, 20, 30, 45, 60, 90, 120, 180], TIMERS = [15, 30, 60, 90, 120];
