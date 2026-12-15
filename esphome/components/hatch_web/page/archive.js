// Small inline icons for the long sound lists (hundreds of rows; lighter than an icon element per row).
const svgIcon = (d) => `<svg class="f" viewBox="0 0 24 24" aria-hidden="true"><path d="${d}"/></svg>`;   // a filled picture (the page's own are line drawings: svg.f)
const I_STAR = svgIcon("M12 17.27 18.18 21l-1.64-7.03L22 9.24l-7.19-.61L12 2 9.19 8.63 2 9.24l5.46 4.73L5.82 21z");
const I_STAR_O = svgIcon("M22 9.24l-7.19-.62L12 2 9.19 8.63 2 9.24l5.46 4.73L5.82 21 12 17.27 18.18 21l-1.63-7.03L22 9.24zM12 15.4l-3.76 2.27 1-4.28-3.32-2.88 4.38-.38L12 6.1l1.71 4.04 4.38.38-3.32 2.88 1 4.28L12 15.4z");
const I_PLAY = svgIcon("M8 5v14l11-7z");
const I_NOTE = svgIcon("M12 3v10.55A4 4 0 1 0 14 17V7h4V3h-6z");
const LIB_SKIP = /^(noSound\.wav|153_testcomplete16\.wav|Yin_for_Quiet_Mind_20200303\.mp3|2\.wav|Test1\.wav)$/i;
const STREAM_BASE = "https://images.hatchbaby.com/content/windDowns/";
// A stream is a single file under the configured source. The browser never fetches the audio.
function soundCatalog(j) {
  const row = (r) => [String(r[0] ?? ""), Number(r[1]) || 0, Math.min(KINDS.length - 1, Math.max(0, Math.round(Number(r[2]) || 0))), String(r[3] ?? "")];
  const catalog = Object.create(null);
  for (const [file, r] of Object.entries(j.catalog || {})) {
    if (Array.isArray(r) && r[0]) catalog[file] = row(r);
  }
  const streams = (Array.isArray(j.streams) ? j.streams : [])
    .filter((r) => Array.isArray(r) && typeof r[0] === "string" && /^[a-z0-9_-][a-z0-9_.-]*$/i.test(r[0]) && r[1])
    .map((r) => [r[0], ...row(r.slice(1))]);
  return { catalog, streams, noArt: new Set((Array.isArray(j.no_art) ? j.no_art : []).map(String)) };
}

// Near-duplicates kept out of the lists: [archived, kept instead, why]. An id is a path on the card, "stock:<name>" for one
// of the twelve built-in sounds, or the file name of a streamed track. A sound is only archived on a Hatch that has the
// one kept instead, so nothing disappears from a Hatch whose card holds less.
const ARCHIVE = [
  ["/Restore_Sounds/Amber_20201201.mp3", "/RestMini_Sounds/Amber_20201201.mp3", "copy"],
  ["/Restore_Sounds/Pinchon_20201201.mp3", "/RestMini_Sounds/Pinchon_20201201.mp3", "copy"],
  ["/Restore_Sounds/SameMoon_20201201.mp3", "/RestMini_Sounds/SameMoon_20201201.mp3", "copy"],
  ["/Restore_Sounds/LightHailVirginia_20200228.mp3", "/RestMini_Sounds/LightHailVirginia_20200228.mp3", "copy"],
  ["/Restore_Sounds/DimondSandBeach_20200228.mp3", "/RestMini_Sounds/DimondSandBeach_20200228.mp3", "copy"],
  ["/Restore_Sounds/WoodlandSavannaAustralia_20201201.mp3", "/RestMini_Sounds/WoodlandSavannaAustralia_20201201.mp3", "copy"],
  ["/Restore_Sounds/RiverRainforestThailand_20201201.mp3", "/RestMini_Sounds/RiverRainforestThailand_20201201.mp3", "copy"],
  ["/Restore_Sounds/PortlandCityscape_20201201.mp3", "/RestMini_Sounds/PortlandCityscape_20201201.mp3", "copy"],
  ["/Restore_Sounds/Aperture_20201201.mp3", "/RestMini_Sounds/Aperture_20210211.mp3", "older"],
  ["/Restore_Sounds/ByTheAshTree_20201201.mp3", "/RestMini_Sounds/ByTheAshTree_20210211.mp3", "older"],
  ["/Restore_Sounds/Body_Scan_For_Ease_20200106.mp3", "/Restore_Sounds/Body_Scan_For_Ease_20200229.mp3", "older"],
  ["/Sleep_Sounds/Big_Singing_Bowl_20200115.wav", "/Sleep_Sounds/Big_Singing_Bowl_20191220.wav", "noart"],
  ["/Sleep_Sounds/Fireplace_20200303.wav", "/Sleep_Sounds/Fireplace_20191220.wav", "noart"],
  ["/Sleep_Sounds/Brown_Noise_2_20210412.wav", "/Sleep_Sounds/Brown_Noise_20191220.wav", "noart"],
  ["/Downloaded/RIOT_BrownNoise_CGV3_20240115.wav", "/Sleep_Sounds/Brown_Noise_20191220.wav", "noart"],
  ["/Sleep_Sounds/Hair_Dryer_2_20210412.wav", "/Sleep_Sounds/Hair_Dryer_20191220.wav", "noart"],
  ["/Sleep_Sounds/Pink_Noise_2_20210412.wav", "/Sleep_Sounds/Pink_Noise_20121220.wav", "noart"],
  ["/Sleep_Sounds/Vacuum_20210412.wav", "/Sleep_Sounds/Vacuum_Cleaner_20191220.wav", "noart"],
  ["/RestMini_Sounds/KindnessForAllEvenYou_20210324.mp3", "/Restore_Sounds/KindnessforEveryoneEvenYourself_20201201.mp3", "noart"],
  ["/RestMini_Sounds/RestWellLittleOne_20210324.mp3", "/Restore_Sounds/RestWellLittleOne_20201201.mp3", "noart"],
  ["/RestMini_Sounds/TwoMinutesForYou_20210324.mp3", "/Restore_Sounds/TwoMinutesforYou_20201201.mp3", "noart"],
  ["stock:Ocean", "/Sleep_Sounds/Crashing_Ocean_Waves_20210412.wav", "basic"],
  ["stock:Rain", "/Sleep_Sounds/Steady_Rain_20210412.wav", "basic"],
  ["stock:Birds", "/Sleep_Sounds/Morning_Birds_20210412.wav", "basic"],
  ["/Sleep_Sounds/Water_Seawaves_20191223.wav", "/Sleep_Sounds/Crashing_Ocean_Waves_20210412.wav", "name"],
  ["/Sleep_Sounds/White_Noise_20191220.wav", "stock:Pink Noise", "name"],
  ["Amber_60m_20210801.mp3", "/RestMini_Sounds/Amber_20201201.mp3", "loop"],
  ["Aperture_60m_20210801.mp3", "/RestMini_Sounds/Aperture_20210211.mp3", "loop"],
  ["AwakenTheWorld_60m_20210801.mp3", "/Restore_Sounds/AwakeTheWorld_20201201.mp3", "loop"],
  ["ByTheAshTree_60m_20210801.mp3", "/RestMini_Sounds/ByTheAshTree_20210211.mp3", "loop"],
  ["Pinchon_60m_20210801.mp3", "/RestMini_Sounds/Pinchon_20201201.mp3", "loop"],
  ["SameMoon_60m_20210801.mp3", "/RestMini_Sounds/SameMoon_20201201.mp3", "loop"],
];
const WHY = { copy: "The same file is on the card twice", older: "An older version of the same track", noart: "A second recording, without artwork",
  basic: "The older recording of a Basics sound", name: "Shares its name with a Basics sound", loop: "An hour-long loop of a track on the card, which repeats anyway" };

function soundArchive(map, keyOf) {
  const gone = new Map();
  for (const [id, keep, why] of ARCHIVE) {
    const x = map.get(keyOf(id)), k = map.get(keyOf(keep));
    if (x && k) gone.set(keyOf(id), { name: x.name, why: WHY[why], kept: k.name === x.name ? "" : k.name });
  }
  const rows = [...gone.values()].sort((a, b) => a.name.localeCompare(b.name, undefined, { sensitivity: "base" }));
  return { gone, rows };
}

function archiveLine(arch, open, action, esc) {
  return `${arch.length ? `<div class="line"><span class="two">Archive<small>${arch.length} near-duplicate${arch.length === 1 ? "" : "s"} kept out of the lists</small></span><button class="small" ${action}="archui" aria-expanded="${!!open}">${open ? "Hide" : "Show"}</button></div>
        ${open ? `<ul class="arch">${arch.map((x) => `<li><b>${esc(x.name)}</b><small>${esc(x.why)}${x.kept ? ` · kept: ${esc(x.kept)}` : ""}</small></li>`).join("")}</ul>
        ` : ""}` : ""}`;
}

function filterSounds(all, kind, query, stars) {
  const q = query.trim().toLowerCase();
  const byName = (x, y) => x.name.localeCompare(y.name, undefined, { sensitivity: "base" });
  if (q) return all.filter((x) => `${x.name} ${x.who} ${KINDS[x.kind]}`.toLowerCase().includes(q)).sort(byName);
  if (kind === "star") return all.filter((x) => stars.has(x.key || x.uri)).sort(byName);
  return all.filter((x) => x.kind === Number(kind));
}

function soundRows(list, { action, choose, query, kind, stars, mark, picture, recordingMenu, menu }) {
  const letters = !query && list.length > 40, mixed = query || kind === "star";
  let out = `<p class="count">${list.length} ${list.length === 1 ? "sound" : "sounds"}</p>`, letter = "";
  for (const x of list) {
    if (letters) {
      const initial = (x.name[0] || "").normalize("NFD")[0] || "";
      const next = /[a-z]/i.test(initial) ? initial.toUpperCase() : "#";
      if (next !== letter) { letter = next; out += `<div class="letter">${letter}</div>`; }
    }
    const key = x.key || x.uri, star = stars.has(key);
    const sub = [fmtLen(x.sec), x.who, x.stream ? "streams" : "", mixed ? KINDS[x.kind] : ""].filter(Boolean).join(" · ");
    const showMenu = recordingMenu && x.rec;
    const expanded = menu === "c" + key;
    out += `<div class="prow ${x.rec ? "rec" : ""} ${mark === key ? "sel" : ""}">
      <button class="pmain" ${action}="${action === "data-a" ? "sound" : "pick"}" data-v="${esc(key)}"><span class="pth">${choose ? I_NOTE : I_PLAY}${picture(x)}</span>
      <span class="ptxt"><span class="pt">${esc(x.name)}</span>${sub ? `<span class="ps">${esc(sub)}</span>` : ""}</span></button>
      ${choose ? `<button class="iconbtn" ${action}="preview" data-v="${esc(key)}" aria-label="Play ${esc(x.name)} on the Hatch">${I_PLAY}</button>` : ""}
      <button class="iconbtn star ${star ? "on" : ""}" ${action}="star" data-v="${esc(key)}" aria-label="${star ? "Remove the star from" : "Star"} ${esc(x.name)}" aria-pressed="${star}">${star ? I_STAR : I_STAR_O}</button>
      ${showMenu ? `<button class="iconbtn" ${action}="menu" data-v="c${esc(key)}" aria-label="More for ${esc(x.name)}" aria-expanded="${expanded}">${I.dots}</button>
        ${expanded ? `<div class="menu"><button ${action}="recname" data-v="${esc(key)}">${I.pencil}Rename</button>
        <button class="danger" ${action}="recdel" data-v="${esc(key)}">${I.trash}Delete</button></div>` : ""}` : ""}</div>`;
  }
  return out;
}
