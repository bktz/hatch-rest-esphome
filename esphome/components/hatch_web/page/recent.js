function recentList(r, stemTitle) {
  if (!r) return "";
  if (!r.recent.length) return '<p class="hint flat">Nothing yet since the Hatch started.</p>';
  const when = (x) => x.at ? new Date(x.at * 1000).toLocaleString([], { weekday: "short", hour: "numeric", minute: "2-digit" })
    : `${Math.max(0, Math.round((r.up - x.up) / 60))} min ago`;
  return `<ul class="recent">${r.recent.map((x) => `<li><b>${esc(x.what.replace(/^Played (.+)$/, (m, f) => `Played ${stemTitle(f)}`))}</b><small>${esc(x.who)} · ${esc(when(x))}</small></li>`).join("")}</ul>`;
}
function recentSection(r, stemTitle, attr) {
  return `<section>${recentList(r, stemTitle)}<button class="ghost wide" ${attr}="recent">${r ? "Refresh" : "Show what happened lately"}</button></section>`;
}
