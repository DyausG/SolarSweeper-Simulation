// Use the existing deterministic DOM harness with actual simulator state samples.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {test} = require('node:test');
const root = path.resolve(__dirname, '../../../../..');
const tests = path.join(root, 'simulation/tests');
const established = fs.readFileSync(path.join(tests, 'test_dashboard_stop_freshness.cjs'), 'utf8');
const end = established.indexOf('\nconst confirmed =');
assert.ok(end > 0);
const {dashboard} = new Function('require', '__dirname', established.slice(0, end) + '\nreturn {dashboard};')(require, tests);
const samples = JSON.parse(fs.readFileSync(path.join(__dirname, 'scenario_samples.json'), 'utf8'));
const confirmed = /outputs off confirmed by serial/;

test('watchdog boot change cannot extend the old serial confirmation', async () => {
  const d = dashboard();
  d.input.state = samples.before_watchdog;
  await d.poll();
  assert.match(d.badge(), confirmed);
  await d.advance(160);
  d.input.state = samples.after_watchdog;
  await d.poll();
  await d.advance(340);
  console.log('500 ms from the prior valid observation:', d.badge(), '|', d.fsm());
  assert.doesNotMatch(d.badge(), confirmed);
});

test('repeated snapshot from a superseded session cannot restore confirmation', async () => {
  const d = dashboard();
  d.input.state = samples.before_watchdog;
  await d.poll();
  await d.advance(160);
  d.input.state = samples.restarted;
  await d.poll();
  assert.match(d.badge(), /Stop: not requested/);
  await d.advance(500);
  d.input.state = samples.before_watchdog;
  await d.poll();
  console.log('After repeating the superseded-session response:', d.badge(), '|', d.fsm());
  assert.doesNotMatch(d.badge(), confirmed);
});
