// Only called with the two isolated, local test servers in match.mjs sim --actions.
import assert from 'node:assert/strict';

export async function checkActions(sides, out) {
  const results = await Promise.all(sides.map(async ({ p, scope, attr, name }) => {
    p.setDefaultTimeout(2500);
    const root = scope ? p.locator(scope.trim()) : p;
    const find = (action, value, field) => root.locator(`[${attr}="${action}"]` +
      (value == null ? '' : `[data-v="${value}"]`) + (field ? `[data-f="${field}"]` : '')).first();
    const state = () => p.evaluate(() => fetch('/api/state').then(r => r.json()));
    const check = async (action, value, field, expected) => {
      const path = name === 'page' ? '/api/do' : '/__ha/hatch_request';
      const reply = p.waitForResponse(r => new URL(r.url()).pathname === path && r.request().method() === 'POST'
        && JSON.parse(r.request().postData()).op === expected.op);
      const [response] = await Promise.all([reply, find(action, value, field).click()]);
      assert.deepEqual(JSON.parse(response.request().postData()), expected, name);
      assert.equal(response.status(), 200);
      if (name === 'card') assert.equal((await response.json()).status, 200);
      const s = await state();
      return { lock: s.lock, buttons: s.buttons, on: s.light.on, sound: s.sound.state };
    };
    const initial = await state();
    assert.equal(initial.light.on, false);
    assert.equal(initial.sound.state, 'idle');
    await find('lib', 'ring').click();
    await root.getByText('Nothing on the touch ring yet.', { exact: true }).waitFor();
    await find('tab', 'more').click();
    await find('set', 'lock').click();
    const locked = await check('b-lock', '1', null, { op: 'lock', on: true });
    assert.equal(locked.lock, true);
    await find('set', 'program').click();
    await root.locator('.bt small.on').first().waitFor();
    assert.equal(await root.locator('.bt small.on').count(), 3);
    await root.locator('.bt').screenshot({ path: `${out}/locked-${name}.png` });
    const remote = await check('b-btn', 'touch', 'act', { op: 'button', name: 'touch', act: false });
    assert.deepEqual(remote.buttons.touch, { act: false, tell: true });
    const silent = await check('b-btn', 'touch', 'tell', { op: 'button', name: 'touch', tell: false });
    assert.deepEqual(silent.buttons.touch, { act: false, tell: false });
    assert.equal(silent.on, false);
    assert.equal(silent.sound, 'idle');
    return [locked, remote, silent];
  }));
  assert.deepEqual(results[0], results[1]);
  console.log('Actions match on page and card: off, empty ring, Child Lock, independent ring switches');
}
