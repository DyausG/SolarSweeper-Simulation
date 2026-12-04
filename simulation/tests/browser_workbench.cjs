/* Run against the local Python workbench. Install Playwright separately from the app. */
const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const path = require("node:path");
const { chromium } = require(process.env.SOLAR_PLAYWRIGHT || "playwright");

const base = process.env.SOLAR_TEST_URL || "http://127.0.0.1:8080";
const evidence = process.env.SOLAR_EVIDENCE_DIR || ".artifacts/workbench-browser";
const faultCases = {
  "SCN-C01": "DRIVER", "SCN-C02": "BELT_SKEW", "SCN-C03": "ROLLER_JAM", "SCN-C04": "LIMIT",
  "SCN-D02": "LEAK", "SCN-E01": "RAIL", "SCN-E02": "LEASE", "SCN-E03": "WATCHDOG_RESET",
};

async function main() {
  await fs.mkdir(evidence, {recursive: true});
  const browser = await chromium.launch({
    executablePath: process.env.SOLAR_BROWSER_EXE || undefined,
    args: ["--no-proxy-server", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"],
  });
  try {
    const page = await browser.newPage({viewport: {width: 1440, height: 965}});
    const errors = [], network = [], cases = [], controls = [];
    let intentionallyOffline = false;
    page.on("pageerror", error => errors.push(error.message));
    page.on("console", message => {
      if (message.type() === "error" && !intentionallyOffline && !message.text().includes("status of 409")) {
        errors.push(message.text());
      }
    });
    page.on("response", response => {
      if (response.status() >= 400) network.push({status: response.status(), url: response.url()});
    });
    async function writeEvidence() {
      await fs.writeFile(path.join(evidence, "browser-results.json"), JSON.stringify({cases, controls, errors, network}, null, 2));
    }

    const read = async () => (await page.request.get(base + "/api/state?include_camera=0")).json();
    const post = (action, data = {}) => page.request.post(base + "/api/control/" + action, {data});
    const shot = name => page.screenshot({path: path.join(evidence, name + ".png"), fullPage: true});
    async function waitFor(predicate, description, onSample, timeout = 155000) {
      const deadline = Date.now() + timeout;
      let state;
      do {
        state = await read();
        onSample?.(state);
        if (predicate(state)) return state;
        await page.waitForTimeout(160);
      } while (Date.now() < deadline);
      throw new Error(description + ": " + JSON.stringify({id: state.scenario_id, phase: state.interaction, t: state.sim_time_s}));
    }
    const waitAllowed = action => waitFor(state => state.interaction.allowed.includes(action), action + " available");
    async function clickAction(selector, action, controllerMayReject = false) {
      const [response] = await Promise.all([
        page.waitForResponse(item => item.url().endsWith("/api/control/" + action)),
        page.locator(selector).click(),
      ]);
      if (controllerMayReject && response.status() === 409) {
        assert.match((await response.json()).error, /LIMIT|RAIL/);
      } else {
        assert.ok(response.ok(), await response.text());
      }
    }
    async function chooseScenario(id) {
      const state = await waitAllowed("load_scenario");
      if (state.scenario_id === id) {
        if (state.interaction.phase !== "idle") await clickAction("#btn-reset", "reset");
      } else {
        await page.selectOption("#scenario-select", id);
        await clickAction("#btn-load", "load_scenario");
      }
      await waitFor(snapshot => snapshot.scenario_id === id && snapshot.interaction.phase === "idle", id + " loaded");
    }
    async function openDiagnostics(view) {
      if (!(await page.locator("#diagnostics").evaluate(element => element.open))) {
        await page.locator("#diagnostics summary").click();
      }
      await page.locator('[data-diagnostic="' + view + '"]').click();
    }
    const closeDiagnostics = async () => {
      if (await page.locator("#diagnostics").evaluate(element => element.open)) await page.locator("#diagnostics summary").click();
    };
    const phaseText = label => page.waitForFunction(expected => document.getElementById("run-phase").textContent === expected, label);
    const stateRoute = url => url.pathname === "/api/state";

    intentionallyOffline = true;
    await page.route(stateRoute, route => route.abort());
    await page.goto(base);
    await phaseText("Disconnected");
    assert.equal(await page.locator("#btn-start").isDisabled(), true);
    assert.equal(await page.locator("#btn-estop").isDisabled(), true);
    await page.unroute(stateRoute);
    await page.waitForFunction(() => document.getElementById("mesh-status").textContent.includes("CAD meshes"));
    await phaseText("Ready");
    intentionallyOffline = false;
    await shot("after-ready");
    for (const view of ["top", "side", "head", "iso"]) {
      const button = page.locator('[data-view="' + view + '"]');
      await button.click();
      assert.equal(await button.getAttribute("aria-pressed"), "true");
    }
    const bounds = await page.locator("#gl-canvas").boundingBox();
    await page.mouse.move(bounds.x + bounds.width * .5, bounds.y + bounds.height * .5);
    await page.mouse.down();
    await page.mouse.move(bounds.x + bounds.width * .6, bounds.y + bounds.height * .6, {steps: 5});
    await page.mouse.up();
    await page.mouse.wheel(0, -110);
    await page.locator("#gl-canvas").press("ArrowLeft");
    await page.locator("#gl-canvas").press("+");
    assert.equal(await page.locator('[data-view="iso"]').getAttribute("aria-pressed"), "false");
    await page.locator("#gl-canvas").press("f");
    assert.equal(await page.locator('[data-view="iso"]').getAttribute("aria-pressed"), "true");
    await page.locator('[data-view="side"]').click();
    await page.locator("#btn-fit-view").click();
    assert.equal(await page.locator('[data-view="iso"]').getAttribute("aria-pressed"), "true");
    for (const name of ["grid", "surface"]) {
      const layer = page.locator('[data-layer="' + name + '"]');
      await layer.click();
      assert.equal(await layer.getAttribute("aria-pressed"), "false");
      await layer.click();
      assert.equal(await layer.getAttribute("aria-pressed"), "true");
    }
    await page.locator("#viewport-help summary").press("Enter");
    await page.locator("#viewport-help p").waitFor();
    await page.keyboard.press("Escape");
    assert.equal(await page.locator("#viewport-help").evaluate(element => element.open), false);
    controls.push("Four view presets, pointer orbit, scroll zoom, keyboard, frame, grid/surface visibility and shortcut help");

    for (const speed of ["0.5", "1", "2", "5", "20"]) {
      await clickAction('[data-speed="' + speed + '"]', "speed");
      assert.equal((await read()).speed_multiplier, Number(speed));
    }
    await openDiagnostics("plant");
    for (const style of ["poly", "halfcut", "thinfilm", "img:dirty", "img:soiled", "img:bird_droppings", "mono"]) {
      const [response] = await Promise.all([
        page.waitForResponse(item => item.url().endsWith("/api/control/panel_image")),
        page.selectOption("#panel-style", style),
      ]);
      assert.ok(response.ok());
      await waitFor(state => state.panel_style === style, "Panel applied " + style);
    }
    controls.push("All seven panel inputs and all five speed settings");
    await closeDiagnostics();

    await chooseScenario("SCN-A03");
    await clickAction("#btn-start", "start");
    const active = await waitFor(state => state.fsm_state === "WET_CLEANING", "Wet cleaning");
    await phaseText("Running");
    assert.equal(await page.locator("#btn-start").isDisabled(), true);
    assert.equal(await page.locator("#scenario-select").isDisabled(), true);
    assert.equal((await post("start")).status(), 409);
    assert.equal((await post("load_scenario", {scenario_id: "SCN-A01"})).status(), 409);
    assert.equal((await post("panel_image", {style: "poly"})).status(), 409);
    await shot("after-active");
    await clickAction("#btn-pause", "pause");
    const paused = await waitFor(state => state.interaction.phase === "paused", "Paused");
    await phaseText("Paused");
    await page.waitForTimeout(300);
    assert.equal((await read()).sim_time_s, paused.sim_time_s);
    assert.equal(await page.locator("#btn-estop").isEnabled(), true);
    await shot("after-paused");
    await page.locator('[data-pane="camera"]').click();
    await page.locator("#camera-img").waitFor();
    await page.locator('[data-feed="inspection"]').click();
    await page.locator("#vision-overlay").waitFor();
    await shot("after-inspection");
    await page.locator('[data-feed="live"]').click();
    await page.locator("#camera-img").waitFor();
    await page.locator('[data-pane="world"]').click();
    await clickAction("#btn-resume", "resume");
    await waitFor(state => state.sim_time_s > paused.sim_time_s && state.interaction.phase === "running", "Resumed");
    await clickAction("#btn-stop", "stop");
    const stopped = await waitFor(state => state.interaction.phase === "stopped" && state.interaction.allowed.includes("reset"), "Stopped");
    assert.equal(stopped.stop_status.outputs_confirmed, true);
    await clickAction("#btn-reset", "reset");
    const cleanWorld = await waitFor(state => state.interaction.phase === "idle", "Reset");
    assert.ok(cleanWorld.safety_snapshot.world > active.safety_snapshot.world);
    assert.equal(cleanWorld.sim_time_s, 0);
    assert.equal((await post("start", {world: active.safety_snapshot.world})).status(), 409);
    controls.push("Real Start, Pause, Resume, Stop, Reset, Live/Inspection toggle and stale command rejection");

    const [first, second] = await Promise.all([post("start"), post("start")]);
    assert.deepEqual([first.status(), second.status()].sort(), [200, 409]);
    await phaseText("Running");
    await clickAction("#btn-estop", "estop");
    const emergency = await waitFor(state => state.interaction.phase === "emergency_stopped"
      && state.interaction.allowed.includes("reset"), "Emergency stop and rest");
    assert.equal(emergency.stop_status.outputs_confirmed, true);
    assert.equal(emergency.settling.physical_settled, true);
    await page.waitForFunction(() => document.getElementById("proof-output").textContent === "Confirmed");
    assert.match(await page.locator("#proof-rest").textContent(), /Settled/);
    assert.match(await page.locator("#control-feedback").textContent(), /See Stop evidence below/);
    await shot("after-emergency-stop");
    controls.push("Concurrent start serialized, emergency stop accepted and separately confirmed");

    await chooseScenario("SCN-A02");
    await openDiagnostics("faults");
    for (const [button, field] of [
      ["low_water", state => state.hardware.reservoir_mL < 200],
      ["crc_noise", state => state.serial_noise_rate === 0.25], ["network_outage", state => state.network_outage],
    ]) {
      await clickAction('[data-fault="' + button + '"]', "inject_fault");
      await waitFor(field, button + " observed");
    }
    await clickAction('[data-fault="network_outage"]', "inject_fault");
    assert.equal((await read()).network_outage, false);
    for (const [button, expected] of [["stall","DRIVER"], ["belt_slip","BELT_SKEW"], ["roller_jam","ROLLER_JAM"],
                                       ["leak","LEAK"], ["watchdog_hang","WATCHDOG_RESET"]]) {
      await clickAction("#btn-reset", "reset");
      await waitFor(state => state.interaction.phase === "idle", "Fault fixture ready");
      await clickAction("#btn-start", "start");
      await waitFor(state => state.fsm_state === "DRY_CLEANING" && state.physics.x_mm > 20, "Motion available");
      await clickAction('[data-fault="' + button + '"]', "inject_fault");
      await waitFor(state => state.latched_faults.includes(expected) && state.interaction.allowed.includes("reset"), expected);
    }
    await openDiagnostics("events");
    await page.waitForFunction(() => document.querySelector("#event-list").textContent.includes("Virtual fault"));
    await shot("after-fault");
    await openDiagnostics("fleet");
    await page.locator("#fleet-tbody tr").first().waitFor();
    assert.ok(await page.locator("#jobs-list").textContent());
    const [rawTab] = await Promise.all([page.waitForEvent("popup"), page.locator("#raw-telemetry").click()]);
    await rawTab.waitForLoadState("domcontentloaded");
    assert.ok(rawTab.url().endsWith("/api/telemetry"));
    await rawTab.close();
    const telemetry = await page.request.get(base + "/api/telemetry");
    assert.ok(telemetry.ok() && (await telemetry.json()).records.length);
    await closeDiagnostics();
    controls.push("All eight virtual faults, restore MQTT, event stream, fleet fixtures, job history and telemetry endpoint");

    const scenarios = (await (await page.request.get(base + "/api/scenarios")).json()).scenarios;
    for (const scenario of scenarios) {
      await chooseScenario(scenario.id);
      await clickAction("#btn-start", "start", ["SCN-C04", "SCN-E01"].includes(scenario.id));
      const trace = [];
      const sample = state => {
        if (trace.at(-1)?.fsm !== state.fsm_state) trace.push({fsm: state.fsm_state, t: state.sim_time_s, x: state.physics.x_mm});
      };
      const result = await waitFor(
        state => ["completed","faulted","emergency_stopped"].includes(state.interaction.phase)
          && state.interaction.allowed.includes("reset"),
        scenario.id + " reached its terminal condition", sample,
      );
      const expected = faultCases[scenario.id] ? "faulted" : scenario.id === "SCN-F02" ? "emergency_stopped" : "completed";
      assert.equal(result.interaction.phase, expected, scenario.id);
      if (faultCases[scenario.id]) assert.ok(result.latched_faults.includes(faultCases[scenario.id]), scenario.id);
      const water = result.environment.water_by_zone_mL;
      if (["SCN-A01","SCN-B02","SCN-B03"].includes(scenario.id)) assert.equal(result.passes_completed, 0);
      if (scenario.id === "SCN-A03") assert.ok(water[0] === 0 && water[1] > 0 && water[2] === 0);
      if (scenario.id === "SCN-A04" || scenario.id === "SCN-D03") assert.equal(result.passes_completed, 2);
      if (scenario.id === "SCN-B01") assert.equal(result.environment.water_delivered_mL, 0);
      if (scenario.id === "SCN-B03") assert.ok(result.vision.lens_occlusion_suspected);
      if (scenario.id === "SCN-D02") assert.ok(water[1] > 0 && result.cmd_wet_mask === 0);
      if (scenario.id === "SCN-F01") assert.ok(result.telemetry_replayed > 0 && result.offline_cached === 0);
      if (scenario.id === "SCN-F02") assert.ok(result.stop_status.outputs_confirmed);
      if (scenario.id === "SCN-F03") assert.ok(result.fleet_workload.nodes === 50 &&
        result.fleet_workload.messages >= 2000 && result.fleet_workload.settled);
      await phaseText(expected === "faulted" ? "Faulted" : expected === "completed" ? "Completed" : "Emergency stopped");
      if (scenario.id === "SCN-A03") await shot("after-completed");
      cases.push({id: scenario.id, phase: result.interaction.phase, trace, events: result.events,
        water, faults: result.latched_faults, passes: result.passes_completed,
        replayed: result.telemetry_replayed, fleet: result.fleet_workload});
      console.log(scenario.id + " " + result.interaction.phase + " " + result.latched_faults.join(","));
      await writeEvidence();
    }
    await openDiagnostics("fleet");
    await page.waitForFunction(() => document.querySelectorAll("#fleet-tbody tr").length === 50);
    await shot("after-fleet");
    await closeDiagnostics();

    intentionallyOffline = true;
    await page.route(stateRoute, route => route.abort());
    await phaseText("Disconnected");
    assert.equal(await page.locator("#btn-start").isDisabled(), true);
    assert.match(await page.locator("#control-feedback").textContent(), /Telemetry is unavailable/);
    assert.doesNotMatch(await page.locator("#hud-stop").textContent(), /outputs off confirmed by serial/);
    await shot("after-disconnected");
    await page.unroute(stateRoute);
    await phaseText("Completed");
    intentionallyOffline = false;
    controls.push("Startup disconnect, state and safety expiry, and recovery during actual browser request outages");
    for (const [width,height] of [[1024,768], [430,900]]) {
      await page.setViewportSize({width,height});
      await page.waitForFunction(() => document.documentElement.scrollWidth <= window.innerWidth);
      await shot("after-" + width);
    }
    controls.push("Desktop and compact viewport fit");
    await writeEvidence();
    assert.deepEqual(errors, []);
    assert.ok(network.every(item => item.status === 409 && item.url.endsWith("/api/control/start")), JSON.stringify(network));
  } finally {
    await browser.close();
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
