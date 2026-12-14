// A pretend Home Assistant for the Home Assistant card, fed by the pretend Hatch (tests/hatch_web_sim.py): it runs
// in the browser page the card is loaded into. Its entities are a Hatch's as Home Assistant shows them
// (entities.json), with everything that follows the Hatch's state taken from /api/state every second; the card's
// two requests to the Hatch (hatch_request, hatch_items) go to the pretend Hatch's own code for them. Every other
// call the card makes is listed in window.H.calls and changes nothing: the comparison only looks.
window.matchHost = async function (FIX, STOCK) {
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
      'light.clock_display': [on(k.show), { brightness: Math.round(k.b * 2.55) }], 'switch.show_clock': [on(k.show)], 'switch.clock_follows_light': [on(k.follow)],
      'binary_sensor.clock_held': [on(k.held)], 'text.display_text': [k.text || 'unknown'], 'switch.24_hour_clock': [on(c.clock_24h)],
      'switch.toddler_lock': [on(c.manual_lock)], 'binary_sensor.buttons_locked': [on(s.lock)], 'switch.spoken_messages': [on(s.spoken)],
      'number.loudest_volume': [String(s.loudest)], 'sensor.night_light_button_light': [s.night ? `${s.night.rgbw.join(',')},${s.night.b}` : 'unknown'],
      'sensor.battery': [String(pw.battery)], 'binary_sensor.external_power_present': [on(pw.ext)], 'binary_sensor.wireless_voltage_present': [on(pw.wireless)], 'binary_sensor.charger_reports_charging': [on(pw.charging)],
      'sensor.ip_address': [(s.wifi || {}).ip || 'unknown'], 'sensor.wi_fi_signal': [String((s.wifi || {}).rssi)], 'sensor.uptime': [String(s.up)],
      'sensor.restart_reason': [(s.health || {}).restart || ''], 'sensor.start_count': [String((s.health || {}).starts || 0)],
      'binary_sensor.card_problem': [on((s.health || {}).card)], 'binary_sensor.amplifier_problem': [on((s.health || {}).amp)], 'binary_sensor.sound_task_stuck': [on((s.health || {}).stuck)],
      'switch.automatic_updates': [on(u.auto)], 'switch.early_updates': [on(u.early)], 'text.update_address': [u.address || 'unknown'], 'switch.travel_mode': [on((s.travel || {}).on)],
      'update.firmware': ['off', { installed_version: u.current, latest_version: u.latest, in_progress: false }],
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
    const changed = Object.keys(states).some((id) => states[id] !== H.states[id]);
    H.states = states; H.devices = { [DEV]: { id: DEV, name: s.label || s.name, sw_version: s.fw } };
    return changed;
  };
  const esphome = {}; for (const a of FIX.actions) if (a !== 'library_page' && a !== 'library_read') esphome[`${P}_${a}`] = {};
  H.hass = () => ({ states: H.states, entities: H.entities, devices: H.devices, services: { esphome, script: {}, light: {}, automation: {} }, user: { is_admin: true }, config: { time_zone: 'America/Chicago' }, language: 'en', locale: {},
    callService: async (d, s, data) => { H.calls.push(`${d}.${s} ${JSON.stringify(data || {}).slice(0, 80)}`); return {}; },
    callApi: async (m, path) => { if (String(m).toUpperCase() === 'GET') throw { status_code: 404 }; H.calls.push(`${m} ${path}`); return {}; },
    callWS: async (m) => {
      if (!m || m.type !== 'call_service' || m.domain !== 'esphome') return [];
      const d = m.service_data || {};
      if (/_hatch_items$/.test(m.service)) return { response: await post(`/__ha/hatch_items?offset=${d.offset || 0}`, '') };
      if (/_hatch_request$/.test(m.service)) {
        let op = ''; try { op = JSON.parse(d.body).op; } catch (e) { /* not JSON */ }
        if (op !== 'controls' && op !== 'about') { H.calls.push(`hatch_request ${String(d.body).slice(0, 80)}`); return { response: { status: 200, body: '{"ok":true}' } }; }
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
