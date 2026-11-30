# What the finished SolarSweeper simulation will do

**30 November 2026** · [Technical plan and source evidence](SIMULATION_INTEGRATION_TECHNICAL_PLAN.md)

An operator will open the team's dashboard, choose a virtual robot and start a cleaning job. The screen will show the robot, the panel and what the inspection camera sees. The team's vision model will look at those images, and the team's edge program will decide which cleaning actions are allowed. The virtual robot will move in response. The camera will inspect again after the pass, and the dashboard will show the observed result and whether another pass was requested.

```mermaid
flowchart LR
  A["Operator starts or stops a job"] --> B["Team dashboard sends request"]
  B --> C["Team daemon decides what action is allowed"]
  C --> D["Virtual controller moves or stops the robot"]
  D --> E["Panel, motion, water and sensor readings change"]
  E --> F["Virtual camera captures a new image"]
  F --> G["Team model checks the image"]
  G --> C
  E --> H["Dashboard shows observed status and progress"]
  G --> H
```

## What already works

The current simulator can run a full virtual cleaning cycle on the earlier EC01 gantry. It generates synthetic camera images, detects a deposit with its own image-processing rules, applies simulated water in the center zone, spins the brush, returns home and confirms that its virtual outputs are off. It has a useful engineering viewer and fault controls. The current scene is a gantry with a single traverse drive.

The team's React dashboard already has the screens an operator would use, including start and emergency-stop controls. Its current command responses and progress are generated inside the browser. The public Hugging Face copy serves the same mock patterns. The team's C++ edge program has working code paths for making decisions and communicating, but its supplied configuration selects mocks and the written serial contract conflicts with its code. No real controller program for the current crawler or finished backend source was found in the supplied repositories. [Verified repository inventory](SIMULATION_INTEGRATION_TECHNICAL_PLAN.md#repository-and-component-inventory)

## How the parts will connect

Run the dashboard, gateway, messaging service and edge program locally. The gateway translates operator requests into messages the daemon understands and sends real state and history back to the dashboard. A stop button should first show **requested**, then **acknowledged** when receipt is known, and **confirmed** when fresh matching controller evidence shows that the outputs are off. The display should say **stale** or **unknown** when that evidence is gone. A still-moving brush after power loss is possible in the model, so settling is a separate display. Pause and resume depend on the actual controller contract.

Use the existing 3D viewer as a synchronized engineering view. The operational dashboard will show the controls, camera, results and important faults. The same run identity ties both views together. A later version can embed the 3D view in the dashboard if that makes the real operator workflow easier.

The virtual controller will use simulated sensors and actuators through a dedicated adapter. It will have no connection to the physical serial port, camera or robot messaging topics. The physical deployment stays a separate execution profile.

## What the virtual camera will see

Place a provisional fixed camera above the panel so the full inspection area fits in the image with room around the edges. The proposed camera stand and its sightlines are simulation assets. The actual camera, lens and mounting dimensions need to be confirmed from the physical build. Moving the virtual camera or changing its lens should visibly change the rendered image. The moving brush, rails, shadows, reflections, dust and wet areas should appear as they would from that particular viewpoint.

The model receives pixels and their capture time. It reports boxes and confidence in the image. A calibration maps those pixels onto measured panel coordinates, which the daemon can use to select the relevant region. The simulator can keep the exact soil map for checking results. The model and controller will receive ordinary image observations. If the robot blocks the relevant part of the panel, or a frame is missing or old, the result should be invalid and the operator should be able to see why.

Both supplied optimized model files ran on two simulator images. The first model scored the dirty image below its threshold, so the normal pipeline would have skipped the detector. The detector gave a strong dirt score when run separately. That small test shows why camera realism and model calibration matter before the trained model is allowed to choose a cleaning action. [Model smoke test](../../demo/integration-preview/model_probe.json)

## What the mentor video shows

The 88-second video follows a real run of the **EC01 gantry simulator**, from homing through inspection, targeted wetting, a brush pass, reinspection and a confirmed stop. The camera view and detection overlay come from the simulator and its rule-based detector. The stand, visual water droplets, screen arrangement and shot timing were added for the preview. The final panel still shows a residual patch. The video illustrates the intended workflow using the earlier mechanism. It does not depict the approved crawler, the public dashboard controlling the robot, or trained-model results. [Video and reproduction notes](../../demo/integration-preview/README.md)

## What to build next

1. Confirm the exact crawler assembly, measured dimensions, firmware and camera setup. The newest build direction found is Option A R1. The EC01 gantry remains a useful test profile and the tabletop gantry export remains a separate design.
2. Connect the team's React dashboard to its C++ daemon through a local gateway and broker. Exercise start, dry motion, stop and progress on virtual hardware before adding water or custom camera geometry.
3. Add an adjustable virtual inspection camera and pass rendered frames to the real inference package. Check performance against real photos and prove that detected locations map to the right panel region.
4. Bring the confirmed crawler geometry into a native physics scene. Validate wheel motion, contacts, stopping and brush clearance, then add supported wet cleaning and reinspection.
5. Verify faults, reconnect, job history, timing and simulated versus measured results. Keep the previous stop and freshness tests as acceptance gates when the new stack replaces simulator-only logic.

The approved crawler export and firmware, actual mounting measurements, and any existing backend source are the main handoffs needed to proceed. The previous stop correction is still awaiting independent sign-off. The earlier implementation sequence remains on hold.
