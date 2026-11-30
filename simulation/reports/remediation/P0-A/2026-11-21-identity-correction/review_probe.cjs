// Replay actual corrected API samples through the production dashboard poller.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {test} = require('node:test');
const tests = path.resolve(__dirname, '../../../../../simulation/tests');
const suite = fs.readFileSync(path.join(tests, 'test_dashboard_stop_freshness.cjs'), 'utf8');
const end = suite.indexOf('\nconst confirmed =');
assert.ok(end > 0);
const {dashboard} = new Function('require', '__dirname', suite.slice(0, end) + '\nreturn {dashboard};')(require, tests);
const s = JSON.parse(fs.readFileSync(path.join(__dirname, 'scenario_samples.json'), 'utf8'));
const confirmed = /outputs off confirmed by serial/;
const settled = /quiet for 100 ms/;

test('original watchdog case invalidates confirmation and settling immediately', async () => {
  const d = dashboard();
  d.input.state = s.before_watchdog;
  await d.poll();
  assert.match(d.badge(), confirmed);
  await d.advance(160);
  d.input.state = s.after_watchdog;
  await d.poll();
  assert.doesNotMatch(d.badge(), confirmed);
  assert.doesNotMatch(d.badge(), settled);
  assert.match(d.fsm(), /UNKNOWN|UNCONFIRMED/);
  await d.advance(340);
  assert.doesNotMatch(d.badge(), confirmed);
});

test('original superseded-session replay fails and fresh current evidence recovers', async () => {
  const d = dashboard();
  d.input.state = s.before_watchdog;
  await d.poll();
  assert.match(d.badge(), confirmed);
  await d.advance(160);
  d.input.state = s.restarted;
  await d.poll();
  assert.match(d.badge(), /Stop: not requested/);
  await d.advance(500);
  d.input.state = s.before_watchdog;
  await d.poll();
  assert.doesNotMatch(d.badge(), confirmed);
  assert.doesNotMatch(d.badge(), settled);
  d.input.state = s.recovered;
  await d.poll();
  assert.match(d.badge(), confirmed);
  assert.match(d.badge(), settled);
});
