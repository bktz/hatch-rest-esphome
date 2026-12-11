// The page's reader of the original firmware's favourites file (esphome/components/hatch_web/page/stock.js) by
// itself: it has nothing of the page in it, so node runs it as it is written.   node tests/page/stock_test.mjs
// The file here is made from the layout the reader documents; nothing of a real Hatch's card is in the repository.
// With a real file's path as its argument it also reads that one to its end and prints what it holds.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { make, u16, u32, ascii } from './stock_file.mjs';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const part = fs.readFileSync(ROOT + '/esphome/components/hatch_web/page/stock.js', 'utf8');
const { STOCK, stockRead, stockInRingOrder, stockFile, stockStep, stockItem, stockSchedule, stockWhen } =
  new Function(part + '\nreturn { STOCK, stockRead, stockInRingOrder, stockFile, stockStep, stockItem, stockSchedule, stockWhen };')();

// ---- a file as the original firmware writes it (tests/page/stock_file.mjs) ----
const CDN = 'https://assets.example.net/abc/def/';
const file = make({ ring: [0x12ef1497, 0x12ef1496], schedules: [
  { days: 0b0111110, routine: 0x12ef1497, start: '2024-09-02 06:00:00', interrupt: 1 },
  { days: 127, routine: 0x12ef1496, start: '2024-01-21 18:40:00', interrupt: 0, state: 0 },
  { days: 0, routine: 0x12ef1497, start: '2026-05-30 07:00:00', interrupt: 1 },          // a dated one-time one
  { days: 2, routine: 0x77777777, start: '2025-01-01 07:15:00', interrupt: 1 },          // its routine is gone
  { days: 1, routine: 0x12ef1497, start: '', packed: [21, 5], interrupt: 1 }], routines: [
  { id: 0x12ef1496, steps: [
    { tap: 0x0200, colorId: 233, brightness: 65535, colorSeconds: 1800, colorUntil: 1, series: [[0, 0, 0, 65535, 1800]],
      soundId: 10195, volume: 9830, url: CDN + 'Campfire_Lake_2_20210412.wav', soundSeconds: 1800, soundUntil: 1 },
    { tap: 0x0080, colorId: 234, brightness: 16383, series: [[65535, 0, 0, 0, 0]], soundId: 10192, volume: 29490, url: CDN + '011_brahms16.wav?x=1' }] },
  { id: 0x12ef1497, steps: [{ colorId: 234, brightness: 16383, series: [[65535, 0, 0, 0, 0]], soundId: 10200, volume: 29490, url: CDN + 'Brown_Noise_2_20210412.wav' }] }] });

// ---- reading it ----
const read = stockRead(file);
assert.equal(read.version, '7.1.650');
assert.deepEqual(read.routines.map((r) => [r.id, r.steps.length]), [['12ef1496', 2], ['12ef1497', 1]]);
assert.deepEqual(read.ring, ['12ef1497', '12ef1496'], 'the top ring\'s order comes after the schedules');
const first = read.routines[0].steps[0];
assert.deepEqual(first.color, { id: 233, brightness: 65535, seconds: 1800, until: 1, series: [{ r: 0, g: 0, b: 0, w: 65535, seconds: 1800 }] });
assert.deepEqual(first.sound, { id: '27d3', volume: 9830, url: CDN + 'Campfire_Lake_2_20210412.wav', seconds: 1800, until: 1 });
assert.equal(first.tap, 0x0200);
assert.deepEqual(stockInRingOrder(read).map((r) => r.id), ['12ef1497', '12ef1496'], 'in the order of the ring, not of the file');
assert.deepEqual(stockInRingOrder({ routines: read.routines, ring: ['12ef1497', 'gone'] }).map((r) => r.id), ['12ef1497', '12ef1496'], 'one that is not on the ring comes after; an id with no routine is passed over');
// a view into a larger buffer reads the same (the page's bytes may be such a view)
const padded = new Uint8Array(file.length + 7); padded.set(file, 7);
assert.deepEqual(stockRead(padded.subarray(7)).ring, read.ring);

// ---- what is not such a file ----
assert.throws(() => stockRead(new Uint8Array([8])), /cut short/, 'the one byte that 2026.12.42 to .48 handed over');
assert.throws(() => stockRead(new TextEncoder().encode('{"favorites":[2,5]}')), /not the original firmware's favorites file/);
assert.throws(() => stockRead(file.subarray(0, 4000)), /cut short/, 'a file that ends inside a step');
assert.throws(() => stockRead(file.subarray(0, file.length - 30)), /cut short/, 'a file that ends inside the ring\'s order');
{ const bad = file.slice(); u16(bad, 4 + 8 + 4 + 0x0c, 11); assert.throws(() => stockRead(bad), /not readable/, 'more steps than the firmware writes'); }

// ---- a step of theirs as a step of ours ----
const card = { 'campfire_lake_2_20210412.wav': 'hatch-library:///Sleep_Sounds/Campfire_Lake_2_20210412.wav', '011_brahms16.wav': 'hatch-library:///Rest_Sounds/wav/011_brahms16.wav' };
const find = (f) => card[f.toLowerCase()] || '';
assert.equal(stockFile(CDN + '011_brahms16.wav?x=1#y'), '011_brahms16.wav');
assert.equal(stockFile(CDN + 'A%20Story.mp3'), 'A Story.mp3');
assert.equal(stockFile(''), '');
const one = stockStep(first, find);
assert.deepEqual(one, { missing: '', step: { on: true, rgbw: [0, 0, 0, 255], b: 100, rainbow: false, effect: 'none', uri: card['campfire_lake_2_20210412.wav'], vol: 15, clock: 0, loop: true,
  timing: { end: 1, seconds: 1800, tap: 1, fade_seconds: 1 } } }, 'white at full, the sound at 15 %, half an hour, a tap goes to the next step');
const two = stockStep(read.routines[0].steps[1], find);
assert.deepEqual([two.step.rgbw, two.step.b, two.step.vol, two.step.timing], [[255, 0, 0, 0], 25, 45, { end: 0, seconds: 0, tap: 0, fade_seconds: 1 }], 'red at a quarter, until it is turned off');
const lost = stockStep(read.routines[1].steps[0], find);
assert.deepEqual([lost.missing, lost.step.uri, lost.step.on], ['Brown_Noise_2_20210412.wav', '', true], 'a sound the card does not have: the light alone, and the file\'s name said');
const step = (over) => ({ tap: 0x0080, color: { id: 234, brightness: 0, seconds: 0, until: 0, series: [], ...(over.color || {}) }, sound: { id: '0', volume: 0, url: '', seconds: 0, until: 0, ...(over.sound || {}) } });
assert.deepEqual(stockStep(step({ color: { id: STOCK.RAINBOW, brightness: 32768 } }), find).step, { on: true, rgbw: [0, 0, 0, 255], b: 50, rainbow: true, effect: 'rainbow', uri: '', vol: 0, clock: 0, loop: true,
  timing: { end: 0, seconds: 0, tap: 0, fade_seconds: 1 } }, 'the built-in rainbow');
assert.equal(stockStep(step({ color: { brightness: 65535, series: [{ r: 0, g: 0, b: 0, w: 0, seconds: 0 }] } }), find).step.on, false, 'a colour of nothing is no light');
assert.equal(stockStep(step({ color: { brightness: 0, series: [{ r: 65535, g: 0, b: 0, w: 0, seconds: 0 }] } }), find).step.on, false, 'no brightness is no light');
const untilEnd = stockStep(step({ sound: { id: '27d0', volume: 65535, url: CDN + '011_brahms16.wav', until: 2 } }), find).step;
assert.deepEqual([untilEnd.timing.end, untilEnd.loop, untilEnd.vol], [2, false, 100], 'until the track ends: once through, not on repeat');
assert.equal(stockStep(step({ sound: { id: '27d0', url: CDN + 'nowhere.wav', until: 2 }, color: { brightness: 65535, series: [{ r: 65535, g: 0, b: 0, w: 0, seconds: 0 }] } }), find).step.timing.end, 0,
  'until the end of a track the card does not have: until turned off');
assert.equal(stockStep(step({ color: { brightness: 65535, until: 1, seconds: 200000, series: [{ r: 65535, g: 0, b: 0, w: 0, seconds: 0 }] } }), find).step.timing.seconds, 86400, 'no longer than a day');

// ---- a routine as an item of the touch ring ----
const item = stockItem(read.routines[0], find, (s) => (s.uri ? 'Campfire' : 'Light'));
assert.equal(item.name, 'Campfire');
assert.deepEqual([item.step.timing.tap, item.plan.extra.length, item.plan.extra[0].timing.tap, item.missing, item.more], [1, 1, 0, [], 0]);
assert.deepEqual(item.plan.timing, item.step.timing);
assert.deepEqual([item.plan.child_lock, item.plan.wake_alarm, item.plan.wait_if_playing, item.plan.snooze_minutes], [false, false, false, 0]);
assert.equal(stockItem({ id: '1', steps: [step({})] }, find, () => 'x'), null, 'a routine of neither light nor sound is none');
const red = { color: { brightness: 65535, series: [{ r: 65535, g: 0, b: 0, w: 0, seconds: 0 }] } };
const long = stockItem({ id: '2', steps: [1, 2, 3, 4, 5].map(() => ({ ...step(red), tap: 0x0200 })) }, find, () => 'Long');
assert.deepEqual([long.plan.extra.length, long.more, long.step.timing.tap, long.plan.extra[1].timing.tap], [2, 2, 1, 0], 'three steps at most here: the rest are counted, and the last kept one ends the item');
const gap = stockItem({ id: '3', steps: [step({}), step(red)] }, find, () => 'Gap');
assert.deepEqual([gap.plan.extra.length, gap.step.on], [0, true], 'a step of nothing is left out');

// ---- the schedules ----
assert.deepEqual(read.schedules.map((x) => [x.days, x.routine, x.hour, x.minute, x.interrupt]),
  [[62, '12ef1497', 6, 0, true], [127, '12ef1496', 18, 40, false], [0, '12ef1497', 7, 0, true], [2, '77777777', 7, 15, true], [1, '12ef1497', 21, 5, true]],
  'days, routine, the time of day from its start (or, with none written, from the two bytes) and the interrupt flag');
const wake = stockSchedule(read.schedules[0], read, find, () => 'Wake');
assert.deepEqual([wake.h, wake.m, wake.days, wake.minutes, wake.name], [6, 0, 62, 0, 'Wake'], 'a schedule keeps its time and its days; a routine that stays on gives it no length');
assert.equal(wake.plan.wait_if_playing, false, 'one that interrupts does not wait for what is playing');
assert.deepEqual([wake.step.uri, wake.step.on, wake.missing], ['', true, ['Brown_Noise_2_20210412.wav']], 'a sound the card does not have is named, and the schedule keeps its light');
const bed = stockSchedule(read.schedules[1], read, find, () => 'Bed');
assert.deepEqual([bed.h, bed.m, bed.days, bed.minutes, bed.plan.extra.length, bed.plan.wait_if_playing], [18, 40, 127, 0, 1, true],
  'a routine of two steps keeps each step\'s own end: the schedule itself has no length');
assert.deepEqual(bed.step.timing, { end: 1, seconds: 1800, tap: 1, fade_seconds: 1 });
assert.equal(stockSchedule(read.schedules[2], read, find, () => 'x'), null, 'a dated one-time schedule (no day) is not kept');
assert.equal(stockSchedule(read.schedules[3], read, find, () => 'x'), null, 'nor one whose routine is gone');
assert.equal(stockSchedule({ days: 2, routine: '12ef1497', hour: 24, minute: 0 }, read, find, () => 'x'), null, 'nor one without a time of day');
// A routine of one timed step: the schedule takes its length, and the step itself stays on until the schedule ends it.
const hour = make({ ring: [], schedules: [{ days: 62, routine: 5, start: '2024-09-02 06:00:00', interrupt: 1 }], routines: [
  { id: 5, steps: [{ colorId: 234, brightness: 16383, colorSeconds: 3600, colorUntil: 1, series: [[0, 65535, 0, 0, 3600]], soundId: 9, volume: 7000, url: CDN + '011_brahms16.wav', soundSeconds: 3600, soundUntil: 1 }] }] });
const timed = stockRead(hour), morning = stockSchedule(timed.schedules[0], timed, find, () => 'Morning');
assert.deepEqual([morning.minutes, morning.step.timing.end, morning.step.timing.seconds, morning.plan.timing.end], [60, 0, 0, 0], 'an hour-long routine: a schedule of 60 minutes');
assert.equal(stockWhen(morning), '6:00 AM · Mon to Fri · 60 min');
assert.equal(stockWhen(bed), '6:40 PM · Every day');
assert.equal(stockWhen({ h: 0, m: 5, days: 65, minutes: 0 }), '12:05 AM · Sat, Sun');
assert.equal(stockWhen({ h: 12, m: 0, days: 0b0101010, minutes: 5 }), '12:00 PM · Mon, Wed, Fri · 5 min');
assert.throws(() => stockRead(file.subarray(0, file.length - 120)), /cut short/, 'a file that ends inside its schedules is refused');

// ---- a real file, when one is named ----
if (process.argv[2]) {
  const real = new Uint8Array(fs.readFileSync(process.argv[2])), got = stockRead(real);
  console.log(`real file: ${real.length} bytes, version ${got.version}, ${got.routines.length} routines (${got.routines.map((r) => r.steps.length).join(' + ')} steps), ring ${got.ring.join(', ')}`);
  for (const r of stockInRingOrder(got)) for (const s of r.steps) {
    const m = stockStep(s, () => '');
    console.log(`  ${r.id}: light ${m.step.on ? `${m.step.rgbw} ${m.step.b}%` : 'off'} | sound ${stockFile(s.sound.url) || 'none'} ${m.step.vol}% | end ${m.step.timing.end} ${m.step.timing.seconds} s | tap ${m.step.timing.tap}`);
  }
  for (const s of got.schedules) {
    const made = stockSchedule(s, got, (file) => 'hatch-library:///x/' + file, (step) => stockFile(step.uri) || 'light');
    console.log(`  schedule: routine ${s.routine}, start "${s.start}", days ${s.days.toString(2).padStart(7, '0')}, interrupt ${s.interrupt} -> ${made ? `${stockWhen(made)} | ${made.name}` : 'not kept'}`);
  }
}
console.log('stock ok');
