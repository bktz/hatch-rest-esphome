// Exercise the page's actual polling and sound-library code with a fresh or cached browser.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const part = name => fs.readFileSync(new URL('../../esphome/components/hatch_web/page/' + name + '.js', import.meta.url), 'utf8');
const code = part('state') + '\n' + part('library') + '\n({poll, openSounds, S})';

async function setup(bluetooth, cached) {
  const reads = [];
  const cache = new Map();
  if (cached) cache.set('hatch-files:unit', JSON.stringify({v: 2, files: [['cached', 1]]}));
  const context = {
    localStorage: {getItem: key => cache.get(key), setItem: (key, value) => cache.set(key, value)},
    document: {addEventListener() {}}, window: {addEventListener() {}}, render() {}, D: {dirs: [['/music', 1]]}, REC_DIR: '/recordings', LIB_SKIP: /^\./,
    fetch: async path => {
      let value = {rev: 1};
      if (path === '/api/state') {
        Object.assign(value, {name: 'unit', ha: true, bluetooth, sound: {state: 'playing'}});
      } else if (path.startsWith('/api/library?')) {
        const dir = new URL(path, 'http://localhost').searchParams.get('dir');
        reads.push(dir);
        value = {entries: [{n: 'example', u: 'sound', s: 250}], more: false};
      }
      return {ok: true, json: async () => value};
    },
  };
  const page = vm.runInNewContext(code, context);
  await page.poll();
  await page.poll();
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(page.S.offline, false);
  return {page, reads};
}
const normal = await setup(false, false);
assert.deepEqual(normal.reads, ['/music']);
const warm = await setup(true, true);
assert.deepEqual(warm.reads, []);
assert.equal(warm.page.S.files[0][0], 'cached');
const cold = await setup(true, false);
assert.deepEqual(cold.reads, []);
cold.page.openSounds();
await new Promise(resolve => setImmediate(resolve));
assert.deepEqual(cold.reads, ['/music', '/recordings']);
assert.equal(cold.page.S.files[0][0], 'sound');
