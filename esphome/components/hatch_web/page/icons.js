// The page's pictures: line drawings on a 24 by 24 grid, in the color of the text around them. SHARED word for word
// with the Home Assistant card (which carries this file between two marks; nothing of the page is used here).
//   svg(d, filled)   d: paths, with "|" between them; a part that starts with "c" is a circle ("ccx=12 cy=5 r=1.6").
const svg = (d, f) => `<svg viewBox="0 0 24 24" aria-hidden="true"${f ? ' class="f"' : ""}>${d.split("|").map((p) => (p[0] === "c" ? `<circle ${p.slice(1).replace(/(\w+)=([\d.]+)/g, '$1="$2"')}/>` : `<path d="${p}"/>`)).join("")}</svg>`;
const I = {
  copy: svg("M8 8h12v13H8z|M4 16V3h11"),
  mic: svg("M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3z|M5 11a7 7 0 0 0 14 0|M12 18v3"),
  back: svg("M15 5l-7 7 7 7"), plus: svg("M12 5v14M5 12h14"), dots: svg("ccx=12 cy=5 r=1.6|ccx=12 cy=12 r=1.6|ccx=12 cy=19 r=1.6", 1),
  play: svg("M8 5v14l11-7z", 1), pause: svg("M6 5h4v14H6zm8 0h4v14h-4z", 1), note: svg("M12 3v10.55A4 4 0 1 0 14 17V7h4V3h-6z", 1),
  vol: svg("M4 9v6h4l5 4V5L8 9H4z|M16.5 8.5a5 5 0 0 1 0 7|M19 6a8.5 8.5 0 0 1 0 12"), mute: svg("M4 9v6h4l5 4V5L8 9H4z|M17 9l5 6M22 9l-5 6"),
  timer: svg("ccx=12 cy=13.5 r=7.5|M12 9.5v4l2.5 2|M9.5 2.5h5"), pencil: svg("M4 20h4L19 9l-4-4L4 16v4z"), trash: svg("M5 7h14M9 7V4h6v3M7 7l1 13h8l1-13"),
  up: svg("M12 19V5M6 11l6-6 6 6"), down: svg("M12 5v14M6 13l6 6 6-6"), cal: svg("M5 6h14v14H5zM5 10h14M9 3v4M15 3v4"),
  ring: svg("ccx=12 cy=12 r=8.5|ccx=12 cy=12 r=3"), cog: svg("M4 7h9M17 7h3M4 12h3M11 12h9M4 17h11M19 17h1|ccx=15 cy=7 r=2|ccx=9 cy=12 r=2|ccx=17 cy=17 r=2"),
  bulb: svg("M9 18h6M10 21h4M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.3 1 2.1h5c0-.8.4-1.6 1-2.1A6 6 0 0 0 12 3z"), bulboff: svg("M9 18h6M10 21h4M8 13.2A6 6 0 0 1 8 6.5M10.5 3.2A6 6 0 0 1 15.5 13.9M4 4l16 16"),
  refresh: svg("M19 12a7 7 0 1 1-2.2-5.1M19 4v4h-4"), lock: svg("M6 11h12v9H6zM8.5 11V8a3.5 3.5 0 0 1 7 0v3"), clock: svg("ccx=12 cy=12 r=8.5|M12 7.5V12l3 2"),
  sun: svg("ccx=12 cy=12 r=3.5|M12 3v2M12 19v2M3 12h2M19 12h2M5.6 5.6L7 7M17 17l1.4 1.4M18.4 5.6L17 7M7 17l-1.4 1.4"), x: svg("M6 6l12 12M18 6L6 18"),
  music: svg("M9 18V6l10-2v12|ccx=6.5 cy=18 r=2.5|ccx=16.5 cy=16 r=2.5"), moon: svg("M20 14.5A8 8 0 0 1 9.5 4a7 7 0 1 0 10.5 10.5z"), power: svg("M12 4v8M7 6.5a7 7 0 1 0 10 0"),
  go: svg("M9 5l7 7-7 7"), wifi: svg("M4.5 10a11 11 0 0 1 15 0|M7.8 13.4a6.2 6.2 0 0 1 8.4 0|ccx=12 cy=17.3 r=1.1"), info: svg("ccx=12 cy=12 r=8.5|M12 11v5.5|M12 7.6v.4"),
  list: svg("M9 7h10M9 12h10M9 17h10M5 7h.5M5 12h.5M5 17h.5"), get: svg("M12 4v11M7 10.5l5 5 5-5M5 20h14"),
};
