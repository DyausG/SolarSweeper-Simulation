// Run with node --test simulation/tests/test_dashboard_stop_freshness.cjs.
// Exercise the production polling entry point with a DOM stub and deterministic time.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const root = path.resolve(__dirname, '../..');
const app = fs.readFileSync(process.env.P0A_DASHBOARD_SOURCE || path.join(root, 'simulation/cloud/dashboard/app.js'), 'utf8');
const apiStart = app.indexOf('  // API Control & Live Polling Loop');
assert.ok(apiStart >= 0 && app.trimEnd().endsWith('})();'));
const source = app.slice(apiStart, app.lastIndexOf('})();'));

function state(simMs = 1000, serialMs = simMs, requested = true, confirmed = true) {
  return {
    scenario_id: 'SCN-A02', boot_id: 1, session_id: 99, sim_time_s: simMs / 1000,
    safety_snapshot: {publisher: 'a'.repeat(32), revision: simMs, world: 1, boot_id: '1', session_id: '99'},
    fsm_state: confirmed ? 'EMERGENCY_STOP' : requested ? 'EMERGENCY_STOP_PENDING' : 'IDLE',
    stop_status: {
      requested, outputs_confirmed: confirmed,
      confirmation: confirmed ? 'OUTPUTS_OFF_CONFIRMED' : requested ? 'REQUESTED' : 'NOT_REQUESTED',
      source: confirmed ? 'validated_serial_status' : 'unconfirmed',
      observed_at_ms: serialMs, observation_age_ms: serialMs === null ? null : simMs - serialMs,
      observation_identity: serialMs === null ? null : {boot_id: '1', session_id: '99'},
    },
    settling: {source: 'simulated_plant_truth', physical_settled: true, quiet_for_ms: 100},
    environment: {cleanliness_pct: 100, performance_ratio: 1, coverage_pct: 0,
      dust_removed_pct: 0, stubborn_removed_pct: 0, water_delivered_mL: 0},
    physics: {x_mm: 0, v_mm_s: 0, stepper_torque_Nm: 0, belt_tight_N: 0, belt_slack_N: 0,
      yaw_skew_deg: 0, roller_rpm: 0, normal_contact_N: 0},
    hardware: {reservoir_mL: 1000, battery_protected_mV: 12000, pump_flows_mL_s: [0, 0, 0]},
  };
}

function dashboard() {
  let now = 0;
  let nextID = 0;
  let poll;
  const timers = new Map();
  const elements = new Map();
  function element(id) {
    if (!elements.has(id)) elements.set(id, {addEventListener() {}, appendChild() {}, textContent: ''});
    return elements.get(id);
  }
  function setTimeout(fn, delay) {
    const id = ++nextID;
    timers.set(id, {fn, at: now + delay});
    return id;
  }
  const input = {state: state(), fleet: {online_units: 1, total_units: 1, avg_pr: 1, units: []}};
  vm.runInNewContext(source, {
    document: {getElementById: element, createElement: () => ({}), querySelectorAll: () => [], addEventListener() {}},
    performance: {now: () => now}, setTimeout, clearTimeout: id => timers.delete(id),
    AbortSignal: {timeout(ms) {
      const controller = new AbortController();
      setTimeout(() => controller.abort(), ms);
      return controller.signal;
    }},
    setInterval: fn => { poll = fn; },
    fetch: async (url, options) => {
      if (url === '/api/scenarios') return {ok: true, json: async () => ({scenarios: []})};
      const value = url === '/api/state' ? input.state : input.fleet;
      if (value instanceof Error) throw value;
      return {ok: value !== 503, json: async () => {
        if (typeof value !== 'function') return structuredClone(value);
        const signal = options?.signal;
        return new Promise((resolve, reject) => {
          signal?.addEventListener('abort', () => reject(signal.reason), {once: true});
          value(resolve);
        });
      }};
    },
    initWebGL() {}, loadCadMeshes() {}, renderFrame() {}, updatePanelTexture() {}, drawVisionOverlay() {}, latestState: null,
  });
  async function flush() {
    // Let the mocked fetch, body decoding and production polls finish their microtasks.
    await new Promise(resolve => setImmediate(resolve));
  }
  return {
    input,
    async poll() { poll(); await flush(); },
    async advance(ms) {
      const end = now + ms;
      for (;;) {
        const first = [...timers].sort((a, b) => a[1].at - b[1].at)[0];
        if (!first || first[1].at > end) break;
        now = first[1].at;
        timers.delete(first[0]);
        first[1].fn();
        await flush();
      }
      now = end;
      await flush();
    },
    badge: () => element('hud-stop').textContent,
    fsm: () => element('val-fsm').textContent,
    fleet: () => element('val-fleet-summary').textContent,
  };
}

const confirmed = /outputs off confirmed by serial/;
const quiet = /quiet for 100 ms \(synthetic\)/;
const pending = /requested \/ UNCONFIRMED/;
const stale = /stale/i;
const unknown = /unknown/i;

test('loss of state polling expires both badges at 500 ms even while fleet succeeds', async () => {
  const d = dashboard();
  await d.poll();
  assert.match(d.badge(), confirmed);
  assert.match(d.badge(), quiet);
  d.input.state = new Error('network down');
  d.input.fleet = {online_units: 0, total_units: 1, avg_pr: 0, units: []};
  await d.advance(499);
  await d.poll();
  await d.advance(1);
  assert.doesNotMatch(d.badge(), confirmed);
  assert.doesNotMatch(d.badge(), quiet);
  assert.equal(d.badge().match(/stale/gi)?.length, 2);
  assert.match(d.fsm(), stale);
  assert.match(d.fleet(), /0\/1 Online/);
});

test('fresh pending stop appears even when fleet fetch fails, then confirmation recovers', async () => {
  const d = dashboard();
  await d.poll();
  assert.match(d.badge(), confirmed);
  await d.advance(160);
  d.input.fleet = new Error('fleet unavailable');
  d.input.state = state(1160, null, true, false);
  await d.poll();
  assert.match(d.badge(), pending);
  assert.equal(d.fsm(), 'EMERGENCY_STOP_PENDING');
  assert.doesNotMatch(d.badge(), confirmed);
  await d.advance(500);
  assert.match(d.badge(), stale);
  d.input.state = state(1800);
  await d.poll();
  assert.match(d.badge(), confirmed);
  assert.match(d.badge(), quiet);
});

test('identical and older successful snapshots cannot extend either observation', async () => {
  const d = dashboard();
  await d.poll();
  for (let n = 0; n < 4; n++) {
    await d.advance(160);
    if (n === 3) d.input.state = state(900);
    await d.poll();
  }
  assert.equal(d.badge().match(/stale/gi)?.length, 2);
  d.input.state = state(1640);
  await d.poll();
  assert.match(d.badge(), confirmed);
  assert.match(d.badge(), quiet);
});

test('a running plant does not renew an unchanged serial observation', async () => {
  const d = dashboard();
  await d.poll();
  await d.advance(450);
  d.input.state = state(1450, 1000);
  await d.poll();
  await d.advance(50);
  assert.match(d.badge(), /Stop:.*stale/i);
  assert.doesNotMatch(d.badge(), confirmed);
  assert.match(d.badge(), quiet);
});

test('delayed data spends the freshness budget and timed-out data cannot restore it', async () => {
  const d = dashboard();
  await d.poll();
  let reply;
  await d.advance(100);
  d.input.state = resolve => { reply = resolve; };
  await d.poll();
  await d.advance(400);
  reply(state(1100));
  await d.advance(0);
  assert.match(d.badge(), confirmed);
  await d.advance(100);
  assert.match(d.badge(), stale);
  d.input.state = resolve => { reply = resolve; };
  await d.poll();
  await d.advance(510);
  reply(state(1600));
  await d.advance(0);
  assert.match(d.badge(), stale);
  assert.doesNotMatch(d.badge(), quiet);
  d.input.state = state(2200);
  await d.poll();
  assert.match(d.badge(), confirmed);
});

test('a state request with a hung body expires and leaves polling able to recover', async () => {
  const d = dashboard();
  await d.poll();
  await d.advance(50);
  d.input.state = () => {};
  await d.poll();
  await d.advance(500);
  assert.match(d.badge(), stale);
  d.input.state = state(1550, null, true, false);
  await d.poll();
  assert.match(d.badge(), pending);
});

test('missing or invalid observations are unknown and cannot create affirmative labels', async () => {
  const d = dashboard();
  d.input.state = state();
  delete d.input.state.stop_status;
  d.input.state.settling.source = 'unknown';
  await d.poll();
  assert.equal(d.badge().match(/unknown/gi)?.length, 2);
  assert.match(d.fsm(), unknown);
  d.input.state = state(1160);
  d.input.state.stop_status.source = 'unknown';
  await d.poll();
  assert.match(d.badge(), unknown);
  assert.doesNotMatch(d.badge(), confirmed);
  assert.match(d.badge(), quiet);
});

test('HTTP error or a hung fleet body cannot hold back fresh stop data', async () => {
  const d = dashboard();
  await d.poll();
  await d.advance(160);
  d.input.fleet = () => {};
  d.input.state = state(1160, null, true, false);
  await d.poll();
  assert.match(d.badge(), pending);
  await d.advance(500);
  assert.match(d.badge(), stale);
  d.input.fleet = 503;
  d.input.state = state(1660);
  await d.poll();
  assert.match(d.badge(), confirmed);
  d.input.state = 503;
  await d.advance(400);
  await d.poll();
  await d.advance(100);
  assert.equal(d.badge().match(/stale/gi)?.length, 2);
});

test('server-reported serial age consumes the budget independently of settling', async () => {
  const d = dashboard();
  d.input.state = state(1000, 600);
  await d.poll();
  assert.match(d.badge(), confirmed);
  await d.advance(100);
  assert.doesNotMatch(d.badge(), confirmed);
  assert.match(d.badge(), quiet);
  d.input.state = state(1100, 600);
  await d.poll();
  assert.doesNotMatch(d.badge(), confirmed);
  d.input.state = state(1101);
  await d.poll();
  assert.match(d.badge(), confirmed);
});

test('watchdog reboot cannot carry the previous boot confirmation past its deadline', async () => {
  const d = dashboard();
  d.input.state = state(3620, 3600);
  await d.poll();
  assert.match(d.badge(), confirmed);
  await d.advance(160);
  d.input.state = state(3640, 3600);
  Object.assign(d.input.state, {boot_id: 2, session_id: 0});
  Object.assign(d.input.state.safety_snapshot, {boot_id: '2', session_id: '0'});
  await d.poll();
  const atReboot = d.badge();
  await d.advance(340);
  assert.doesNotMatch(d.badge(), confirmed, 'the previous boot sample must never get a new deadline');
  assert.doesNotMatch(atReboot, confirmed, 'invalidate as soon as the boot change is observed');
  assert.doesNotMatch(atReboot, quiet, 'an unbound boot cannot claim settling for a current session');
  assert.notEqual(d.fsm(), 'EMERGENCY_STOP');
});

test('a superseded-session replay restores neither affirmative badge', async () => {
  const d = dashboard();
  const superseded = state(3620);
  d.input.state = superseded;
  await d.poll();
  assert.match(d.badge(), confirmed);
  await d.advance(160);
  d.input.state = state(300, null, false, false);
  Object.assign(d.input.state.safety_snapshot, {world: 2, revision: 3621, session_id: '84'});
  d.input.state.session_id = 84;
  d.input.state.settling.physical_settled = false;
  await d.poll();
  assert.match(d.badge(), /Stop: not requested/);
  await d.advance(500);
  d.input.state = superseded;
  await d.poll();
  assert.doesNotMatch(d.badge(), confirmed);
  assert.doesNotMatch(d.badge(), quiet);
});

test('an unseen older identity cannot replace the current snapshot or block ordered recovery', async () => {
  const d = dashboard();
  d.input.state = state(1200, null, true, false);
  d.input.state.safety_snapshot.world = 2;
  await d.poll();
  assert.match(d.badge(), pending);
  await d.advance(160);
  d.input.state = state(1100);
  Object.assign(d.input.state.safety_snapshot, {world: 1, boot_id: '200', session_id: '800'});
  Object.assign(d.input.state, {boot_id: 200, session_id: 800});
  Object.assign(d.input.state.stop_status.observation_identity, {boot_id: '200', session_id: '800'});
  await d.poll();
  assert.match(d.badge(), pending);
  d.input.state = state(1360);
  d.input.state.safety_snapshot.world = 2;
  await d.poll();
  assert.match(d.badge(), confirmed);
});

test('a foreign publisher or missing ordering metadata produces unknown and does not replace the pinned publisher', async () => {
  const d = dashboard();
  await d.poll();
  assert.match(d.badge(), confirmed);
  await d.advance(160);
  d.input.state = state(1160);
  d.input.state.safety_snapshot.publisher = 'b'.repeat(32);
  await d.poll();
  assert.equal(d.badge().match(/unknown/gi)?.length, 2);
  d.input.state = state(1161);
  delete d.input.state.safety_snapshot;
  await d.poll();
  assert.equal(d.badge().match(/unknown/gi)?.length, 2);
  d.input.state = state(1162);
  await d.poll();
  assert.match(d.badge(), confirmed);
});

test('opaque u64 session identity and newer current evidence are checked independently of settling', async () => {
  const d = dashboard();
  d.input.state = state();
  d.input.state.session_id = Number('9223372036854775807');
  d.input.state.safety_snapshot.session_id = '9223372036854775807';
  d.input.state.stop_status.observation_identity.session_id = '9223372036854775806';
  await d.poll();
  assert.doesNotMatch(d.badge(), confirmed);
  assert.match(d.badge(), quiet);
  await d.advance(160);
  d.input.state = state(1160);
  d.input.state.safety_snapshot.session_id = '9223372036854775807';
  d.input.state.stop_status.observation_identity.session_id = '9223372036854775807';
  d.input.state.settling.physical_settled = false;
  await d.poll();
  assert.match(d.badge(), confirmed);
  assert.doesNotMatch(d.badge(), quiet);
});

test('a higher publication revision cannot renew a repeated plant or serial sample', async () => {
  const d = dashboard();
  await d.poll();
  await d.advance(499);
  d.input.state.safety_snapshot.revision++;
  await d.poll();
  assert.match(d.badge(), confirmed);
  assert.match(d.badge(), quiet);
  await d.advance(1);
  assert.equal(d.badge().match(/stale/gi)?.length, 2);
});
