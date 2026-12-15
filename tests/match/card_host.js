// A pretend Home Assistant for the Home Assistant card, fed by the pretend Hatch (tests/hatch_web_sim.py): it runs
// in the browser page the card is loaded into. Its entities are a Hatch's as Home Assistant shows them
// (entities.json), with everything that follows the Hatch's state taken from /api/state every second; the card's
// two requests to the Hatch (hatch_request, hatch_items) go to the pretend Hatch's own code for them. Only the
// optional action test forwards lock and button changes to its isolated simulator. The normal walk only reads.
window.matchHost = async function (FIX, STOCK, actions = false) {
  const P = 'hatch_a1b2c3', DEV = 'dev_' + P, H = (window.H = { states: {}, entities: {}, devices: {}, calls: [] });
  const get = (path) => fetch(path, { cache: 'no-store' }).then((r) => r.json());
  const post = (path, body) => fetch(path, { method: 'POST', body }).then((r) => r.json());
  const EFFECT = { none: 'None', rainbow: 'Rainbow', candle: 'Candle', ocean: 'Ocean', breathing: 'Breathing', sound: 'With the sound', aurora: 'Aurora', sunset: 'Sunset', twinkle: 'Twinkle' };
  const on = (x) => (x ? 'on' : 'off');
  // What the firmware tells Home Assistant, from what it tells its own page.
  const follow = (s) => {
    const l = s.light, sn = s.sound, k = s.clock, c = s.local_controls || {}, pw = s.power || {}, u = s.update || {}, playing = sn.state !== 'idle';
    const fx = l.rainbow ? 'Rainbow' : EFFECT[l.effect] || 'None';
    return {
      'light.night_light': [on(l.on), l.on ? { brightness: Math.round(l.b * 2.55), rgbw_color: l.rgbw, effect: fx } : { rgbw_color: l.rgbw, effect: fx }],
      'select.light_effect': [fx], 'switch.rainbow': [on(l.rainbow)], 'number.pulse_strength': [String(l.depth == null ? 75 : l.depth)],
      'media_player.speaker': [sn.state, { volume_level: sn.vol / 100, is_volume_muted: !!sn.muted, repeat: sn.loop ? 'one' : 'off' }],
      'switch.loop_sound': [on(sn.loop)], 'sensor.now_playing': [playing ? sn.uri || '' : ''],
      'sensor.media_position': [playing && sn.pos != null ? String(sn.pos) : 'unknown'], 'sensor.media_duration': [String(playing ? sn.dur || 0 : 0)],
      'select.stock_sound': [playing && STOCK[sn.uri] ? STOCK[sn.uri] : 'None'],
      'sensor.current_favorite': [String(s.fav)], 'sensor.routine_step': [String(s.step)], 'sensor.alarm_snooze': [String(s.snooze_minutes || 0)], 'sensor.alarm_snoozed_for': [String(s.snoozed_minutes || 0)],
      'light.clock_display': [on(k.on ?? k.show), { brightness: Math.round(k.b * 2.55) }], 'switch.show_clock': [on(k.show)], 'switch.clock_follows_light': [on(k.follow)],
      'binary_sensor.clock_held': [on(k.held)], 'text.display_text': [k.text || 'unknown'], 'switch.24_hour_clock': [on(c.clock_24h)],
      'switch.toddler_lock': [on(c.manual_lock)], 'binary_sensor.buttons_locked': [on(s.lock)], 'switch.spoken_messages': [on(s.spoken)],
      'number.loudest_volume': [String(s.loudest)], 'sensor.night_light_button_light': [s.night ? `${s.night.rgbw.join(',')},${s.night.b}` : 'unknown'],
      'sensor.battery': [String(pw.battery)], 'binary_sensor.external_power_present': [on(pw.ext)], 'binary_sensor.wireless_voltage_present': [on(pw.wireless)], 'binary_sensor.charger_reports_charging': [on(pw.charging)],
      'sensor.ip_address': [(s.wifi || {}).ip || 'unknown'], 'sensor.wi_fi_signal': [String((s.wifi || {}).rssi)], 'sensor.uptime': [String(s.up)],
      'sensor.restart_reason': [(s.health || {}).restart || ''], 'sensor.start_count': [String((s.health || {}).starts || 0)],
      'binary_sensor.card_problem': [on((s.health || {}).card)], 'binary_sensor.amplifier_problem': [on((s.health || {}).amp)], 'binary_sensor.sound_task_stuck': [on((s.health || {}).stuck)],
      'switch.automatic_updates': [on(u.auto)], 'switch.early_updates': [on(u.early)], 'text.update_address': [u.address || 'unknown'], 'switch.travel_mode': [on((s.travel || {}).on)],
      'sensor.firmware_trial': [u.trial_text || 'proven'],
      'update.firmware': [u.state === 2 && !u.older ? 'on' : 'off', { installed_version: u.current, latest_version: u.latest, in_progress: false }],
    };
  };
  const put = (s) => {
    const f = follow(s), states = {};
    for (const [k, [state, attributes]] of Object.entries(FIX.entities)) {
      const [domain, name] = k.split('.'), id = `${domain}.${P}_${name}`, now = f[k] || [state, {}];
      const next = { entity_id: id, state: now[0], attributes: { ...attributes, ...(now[1] || {}) } }, was = H.states[id];
      // An entity that did not change keeps its object and its times: the card is not told of a change.
      states[id] = was && was.state === next.state && JSON.stringify(was.attributes) === JSON.stringify(next.attributes) ? was : { ...next, last_changed: new Date().toISOString(), last_updated: new Date().toISOString() };
      H.entities[id] = { entity_id: id, device_id: DEV };
    }
    const libraryId = `script.${P}_library`;
    states[libraryId] = H.states[libraryId] || { entity_id: libraryId, state: 'off', attributes: {} };
    const changed = Object.keys(states).some((id) => states[id] !== H.states[id]);
    H.states = states; H.devices = { [DEV]: { id: DEV, name: s.label || s.name, sw_version: s.fw } };
    return changed;
  };
  const libraryPage = async (directory, offset) => {
    const page = await get('/api/library?dir=' + encodeURIComponent(directory) + '&offset=' + offset);
    return { entries: (page.entries || []).map(e => ({ name: e.n, size_bytes: e.s, is_directory: !!e.d })),
      has_more: page.more, next_offset: page.next, error: page.error };
  };
  const files = [];
  for (const [index, dir] of ['/Sleep_Sounds', '/RestMini_Sounds', '/Restore_Sounds', '/Downloaded', '/Recordings'].entries()) {
    let offset = 0;
    for (;;) {
      const page = await libraryPage(dir, offset);
      for (const e of page.entries) if (!e.is_directory && e.size_bytes) files.push([index, e.name]);
      if (!page.has_more || !(page.next_offset > offset)) break;
      offset = page.next_offset;
    }
  }
  const esphome = {}; for (const a of FIX.actions) esphome[`${P}_${a}`] = {};
  H.hass = () => ({ states: H.states, entities: H.entities, devices: H.devices, services: { esphome, script: {}, light: {}, automation: {} }, user: { is_admin: true }, config: { time_zone: 'America/Chicago' }, language: 'en', locale: {},
    callService: async (d, s, data) => { H.calls.push(`${d}.${s} ${JSON.stringify(data || {}).slice(0, 80)}`); return {}; },
    callApi: async (m, path) => {
      if (m === 'GET' && path === `config/script/config/${P}_library`) return { variables: { hatch_library: { scanned: new Date().toISOString(), files } } };
      if (String(m).toUpperCase() === 'GET') throw { status_code: 404 }; H.calls.push(`${m} ${path}`); return {}; },
    callWS: async (m) => {
      if (!m || m.type !== 'call_service' || m.domain !== 'esphome') return [];
      const d = m.service_data || {};
      if (/_library_page$/.test(m.service)) return { response: await libraryPage(d.directory, d.offset || 0) };
      if (/_hatch_items$/.test(m.service)) return { response: await post(`/__ha/hatch_items?offset=${d.offset || 0}`, '') };
      if (/_hatch_request$/.test(m.service)) {
        let op = ''; try { op = JSON.parse(d.body).op; } catch (e) { /* not JSON */ }
        if (op !== 'controls' && op !== 'about' && op !== 'recent' && !(actions && ['lock', 'button'].includes(op))) { H.calls.push(`hatch_request ${String(d.body).slice(0, 80)}`); return { response: { status: 200, body: '{"ok":true}' } }; }
        return { response: await post('/__ha/hatch_request', d.body) };
      }
      H.calls.push(`esphome.${m.service}`); return { response: {} };
    } });
  put(await get('/api/state'));
  const el = (window.__el = document.createElement('hatch-app')); el.setConfig({ type: 'custom:hatch-app' }); el.style.setProperty('--app-h', '100vh'); document.body.appendChild(el); el.hass = H.hass();
  H.look = async () => { if (put(await get('/api/state'))) el.hass = H.hass(); };
  setInterval(() => H.look().catch(() => {}), 1000);
  el._open(P);
  return P;
};
