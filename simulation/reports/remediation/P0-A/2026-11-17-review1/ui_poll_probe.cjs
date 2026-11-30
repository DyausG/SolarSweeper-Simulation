// Review-only execution of the unmodified polling function with a minimal DOM.
// This is a source-level JavaScript probe, not browser visual acceptance.
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const out = __dirname;
const root = path.resolve(out, '../../../../..');
const source = fs.readFileSync(path.join(root, 'simulation/cloud/dashboard/app.js'), 'utf8');
const start = source.indexOf('  async function pollState()');
const end = source.indexOf('\n  initWebGL();', start);
if (start < 0 || end < 0) throw Error('Polling function boundary changed');
const supplied = JSON.parse(fs.readFileSync(path.join(out, 'http_samples.json')));
const confirmed = supplied.findLast(s => s.stop_status.outputs_confirmed && s.settling.physical_settled);
if (!confirmed) throw Error('Need actual confirmed HTTP sample');
const pending = structuredClone(confirmed);
pending.stop_status.outputs_confirmed = false;
pending.stop_status.confirmation = 'REQUESTED';
pending.fsm_state = 'EMERGENCY_STOP_PENDING';
const elements = new Map();
let mode = 'healthy';
const ctx = {
  document: {getElementById(id) { if (!elements.has(id)) elements.set(id, {}); return elements.get(id); }},
  updatePanelTexture() {}, drawVisionOverlay() {}, latestState: null,
  fetch: async (url) => {
    if (mode === 'all_failed' || (mode === 'fleet_failed' && url === '/api/fleet')) throw Error('review-injected HTTP outage');
    return {json: async () => url === '/api/state' ? (mode === 'healthy' ? confirmed : pending)
        : {online_units:1,total_units:1,avg_pr:.9,units:[],jobs:[]}};
  }
};
vm.createContext(ctx);
vm.runInContext(source.slice(start,end), ctx);
(async () => {
  await ctx.pollState();
  const initial = elements.get('hud-stop').textContent;
  mode = 'all_failed';
  // Poll failures persist well beyond the baseline's 500 ms display threshold.
  await new Promise(resolve => setTimeout(resolve,650));
  for (let n=0;n<6;n++) await ctx.pollState();
  const afterOutage = elements.get('hud-stop').textContent;
  mode = 'fleet_failed';
  await ctx.pollState();
  const afterFleetFailure = elements.get('hud-stop').textContent;
  const result = {
    scope:'Unmodified pollState source executed in Node VM with minimal DOM; not a browser test',
    healthy_badge:initial,after_more_than_500ms_http_outage:afterOutage,
    after_fresh_pending_state_but_failed_fleet_request:afterFleetFailure,
    confirmed_badge_remains_after_outage:afterOutage===initial && afterOutage.includes('confirmed by serial'),
    fleet_failure_masks_new_pending_stop:afterFleetFailure===initial && !afterFleetFailure.includes('UNCONFIRMED'),
    required_acceptance_passed:afterOutage!==initial && afterFleetFailure.includes('UNCONFIRMED')
  };
  fs.writeFileSync(path.join(out,'ui_poll_result.json'),JSON.stringify(result,null,2));
  console.log(JSON.stringify(result,null,2));
  process.exitCode=result.required_acceptance_passed ? 0 : 1;
})();
