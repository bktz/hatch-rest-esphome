// A file as the original firmware writes its routines, schedules and ring order (RDL_data.ini), made from the layout
// the page's reader documents (esphome/components/hatch_web/page/stock.js). For the reader's own test and for the
// browser test, which hands it to the page as the Hatch would. Nothing of a real Hatch's card is in it.
const STOCK = { ROUTINE: 23, STEP: 0xba0, TRIGGER: 88 };
export const u16 = (b, at, v) => { b[at] = v & 255; b[at + 1] = (v >> 8) & 255; };
export const u32 = (b, at, v) => { u16(b, at, v & 0xffff); u16(b, at + 2, (v >>> 16) & 0xffff); };
export const ascii = (b, at, s) => { for (let i = 0; i < s.length; i++) b[at + i] = s.charCodeAt(i); };
// schedules: [{ days, routine, start ('2024-09-02 06:00:00'), packed ([hour, minute], or null for ff ff), interrupt }]
export function make({ version = '7.1.650', routines, schedules = [], ring, tail = 8 }) {
  const steps = routines.reduce((n, r) => n + r.steps.length, 0), vlen = version.length + 1, triggers = schedules.length;
  const size = 4 + vlen + 4 + routines.length * STOCK.ROUTINE + steps * STOCK.STEP + 4 + triggers * STOCK.TRIGGER + 4 + ring.length * 16 + 8 + tail;
  const b = new Uint8Array(size);
  let at = 0;
  u32(b, at, vlen); ascii(b, at + 4, version); at += 4 + vlen;
  u32(b, at, routines.length); at += 4;
  for (const r of routines) {
    u32(b, at, r.id); u16(b, at + 0x0c, r.count ?? r.steps.length); at += STOCK.ROUTINE;
    for (const s of r.steps) {
      u16(b, at + 0x06, s.tap ?? 0x0080);
      u32(b, at + 0x2c, s.colorId ?? 234); u16(b, at + 0x30, (s.series || []).length); u16(b, at + 0x3a, s.brightness ?? 0);
      u32(b, at + 0x3c, s.colorSeconds ?? 0); u32(b, at + 0x44, s.colorUntil ?? 0);
      (s.series || []).forEach(([r1, g, bl, w, sec], k) => { const c = at + 0x48 + 12 * k; u16(b, c, r1); u16(b, c + 2, g); u16(b, c + 4, bl); u16(b, c + 6, w); u32(b, c + 8, sec || 0); });
      u32(b, at + 0x240, s.soundId ?? 0); u32(b, at + 0x248, s.soundId ?? 0); u16(b, at + 0x250, s.volume ?? 0);
      ascii(b, at + 0x253, s.url || ''); u32(b, at + 0x354, s.soundSeconds ?? 0); u32(b, at + 0x464, s.soundUntil ?? 0);
      at += STOCK.STEP;
    }
  }
  u32(b, at, triggers); at += 4;
  for (const t of schedules) {   // as the original writes one: its state, days, routine, start as text and as two bytes, flags
    u32(b, at, t.state ?? 1); b[at + 0x04] = t.days; u32(b, at + 0x08, t.routine); ascii(b, at + 0x10, t.start || '');
    const [hh, mm] = t.packed === null ? [0xff, 0xff] : t.packed || (t.start || '').split(' ')[1].split(':').map(Number);
    b[at + 0x4c] = hh; b[at + 0x4d] = mm; b[at + 0x4e] = b[at + 0x4f] = b[at + 0x50] = b[at + 0x51] = 0xff; b[at + 0x55] = t.interrupt ? 1 : 0;
    at += STOCK.TRIGGER;
  }
  u32(b, at, ring.length); at += 4;
  for (const id of ring) { u32(b, at, id); u32(b, at + 8, 0x3fa7a208); at += 16; }   // (an address the firmware saved beside each: of no use)
  return b;
}
