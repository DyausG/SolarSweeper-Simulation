/* SolarSweeper Multi-Machine (EC01 / EC02 / EC03) WebGL1 Digital Twin + Telemetry Client */
(function () {
  "use strict";

  // ---------------------------------------------------------------------------
  // Minimal 4x4 Matrix Math (Column-Major for WebGL)
  // ---------------------------------------------------------------------------
  const Mat4 = {
    identity() {
      const m = new Float32Array(16);
      m[0] = m[5] = m[10] = m[15] = 1;
      return m;
    },
    multiply(a, b) {
      const out = new Float32Array(16);
      for (let c = 0; c < 4; c++) {
        for (let r = 0; r < 4; r++) {
          out[c * 4 + r] =
            a[0 * 4 + r] * b[c * 4 + 0] +
            a[1 * 4 + r] * b[c * 4 + 1] +
            a[2 * 4 + r] * b[c * 4 + 2] +
            a[3 * 4 + r] * b[c * 4 + 3];
        }
      }
      return out;
    },
    translate(x, y, z) {
      const m = Mat4.identity();
      m[12] = x;
      m[13] = y;
      m[14] = z;
      return m;
    },
    rotateY(rad) {
      const m = Mat4.identity();
      const c = Math.cos(rad);
      const s = Math.sin(rad);
      m[0] = c;
      m[2] = -s;
      m[8] = s;
      m[10] = c;
      return m;
    },
    perspective(fovyRad, aspect, near, far) {
      const f = 1.0 / Math.tan(fovyRad / 2);
      const nf = 1 / (near - far);
      const m = new Float32Array(16);
      m[0] = f / aspect;
      m[5] = f;
      m[10] = (far + near) * nf;
      m[11] = -1;
      m[14] = 2 * far * near * nf;
      return m;
    },
    lookAt(eye, target, up) {
      let zx = eye[0] - target[0];
      let zy = eye[1] - target[1];
      let zz = eye[2] - target[2];
      let len = Math.hypot(zx, zy, zz) || 1;
      zx /= len;
      zy /= len;
      zz /= len;
      let xx = up[1] * zz - up[2] * zy;
      let xy = up[2] * zx - up[0] * zz;
      let xz = up[0] * zy - up[1] * zx;
      len = Math.hypot(xx, xy, xz) || 1;
      xx /= len;
      xy /= len;
      xz /= len;
      const yx = zy * xz - zz * xy;
      const yy = zz * xx - zx * xz;
      const yz = zx * xy - zy * xx;
      const m = Mat4.identity();
      m[0] = xx; m[4] = xy; m[8] = xz;
      m[1] = yx; m[5] = yy; m[9] = yz;
      m[2] = zx; m[6] = zy; m[10] = zz;
      m[12] = -(xx * eye[0] + xy * eye[1] + xz * eye[2]);
      m[13] = -(yx * eye[0] + yy * eye[1] + yz * eye[2]);
      m[14] = -(zx * eye[0] + zy * eye[1] + zz * eye[2]);
      return m;
    },
  };

  function parseObjToMesh(objText) {
    const verts = [];
    const posOut = [];
    const normOut = [];
    const lines = objText.split(/\r?\n/);
    for (const line of lines) {
      if (line.startsWith("v ")) {
        const parts = line.trim().split(/\s+/);
        verts.push([parseFloat(parts[1]), parseFloat(parts[2]), parseFloat(parts[3])]);
      } else if (line.startsWith("f ")) {
        const parts = line.trim().split(/\s+/).slice(1);
        const i0 = parseInt(parts[0].split("/")[0], 10) - 1;
        const i1 = parseInt(parts[1].split("/")[0], 10) - 1;
        const i2 = parseInt(parts[2].split("/")[0], 10) - 1;
        const p0 = verts[i0];
        const p1 = verts[i1];
        const p2 = verts[i2];
        const ux = p1[0] - p0[0];
        const uy = p1[1] - p0[1];
        const uz = p1[2] - p0[2];
        const vx = p2[0] - p0[0];
        const vy = p2[1] - p0[1];
        const vz = p2[2] - p0[2];
        let nx = uy * vz - uz * vy;
        let ny = uz * vx - ux * vz;
        let nz = ux * vy - uy * vx;
        const nl = Math.hypot(nx, ny, nz) || 1;
        nx /= nl;
        ny /= nl;
        nz /= nl;
        for (const p of [p0, p1, p2]) {
          posOut.push(p[0], p[1], p[2]);
          normOut.push(nx, ny, nz);
        }
      }
    }
    return {
      positions: new Float32Array(posOut),
      normals: new Float32Array(normOut),
      count: posOut.length / 3,
    };
  }

  function hexToRgb(hex) {
    const clean = hex.replace("#", "");
    return [
      parseInt(clean.slice(0, 2), 16) / 255,
      parseInt(clean.slice(2, 4), 16) / 255,
      parseInt(clean.slice(4, 6), 16) / 255,
    ];
  }

  // ---------------------------------------------------------------------------
  // Shared CAD Meshes & Panel Surface Images
  // ---------------------------------------------------------------------------
  const MACHINES = [
    { id: "ec01", defaultStyle: "img:dirty" },
    { id: "ec02", defaultStyle: "img:soiled" },
    { id: "ec03", defaultStyle: "img:bird_droppings" },
  ];

  const REAL_PANEL_URLS = {
    "img:dirty": "/static/assets/panels/dirty_panel.png",
    "img:soiled": "/static/assets/panels/soiled_panel.png",
    "img:bird_droppings": "/static/assets/panels/bird_droppings_panel.png",
  };
  const REAL_PANEL_CLEAN_URLS = {
    "img:dirty": "/static/assets/panels/dirty_panel_clean.png",
    "img:soiled": "/static/assets/panels/soiled_panel_clean.png",
    "img:bird_droppings": "/static/assets/panels/bird_droppings_panel_clean.png",
  };

  let cadManifest = null;
  const cpuMeshes = {};
  let cadTotalTris = 0;
  let cadReady = false;
  const panelBaseCache = {};
  const panelImageListeners = [];

  function notifyPanelTextureListeners(style) {
    for (const cb of panelImageListeners) cb(style);
  }

  function buildPanelBaseCanvas(style) {
    if (panelBaseCache[style]) return panelBaseCache[style];
    if (REAL_PANEL_URLS[style]) {
      const c = document.createElement("canvas");
      c.width = 1024;
      c.height = 512;
      const ctx = c.getContext("2d");
      ctx.fillStyle = "#0b2540";
      ctx.fillRect(0, 0, c.width, c.height);
      panelBaseCache[style] = c;

      const img = new Image();
      img.onload = () => {
        ctx.clearRect(0, 0, c.width, c.height);
        ctx.drawImage(img, 0, 0, c.width, c.height);
        notifyPanelTextureListeners(style);
      };
      img.src = REAL_PANEL_URLS[style];

      if (REAL_PANEL_CLEAN_URLS[style] && !panelBaseCache[style + ":clean"]) {
        const cc = document.createElement("canvas");
        cc.width = 1024;
        cc.height = 512;
        const cctx = cc.getContext("2d");
        panelBaseCache[style + ":clean"] = cc;
        const cimg = new Image();
        cimg.onload = () => {
          cctx.clearRect(0, 0, cc.width, cc.height);
          cctx.drawImage(cimg, 0, 0, cc.width, cc.height);
          notifyPanelTextureListeners(style);
        };
        cimg.src = REAL_PANEL_CLEAN_URLS[style];
      }
      return c;
    }

    const c = document.createElement("canvas");
    c.width = 1024;
    c.height = 512;
    const ctx = c.getContext("2d");
    ctx.fillStyle = "#d4dbe4";
    ctx.fillRect(0, 0, 1024, 512);
    const pad = 10;
    const innerW = 1004;
    const innerH = 492;
    const cols = 12;
    const rows = 6;
    const gap = 4;
    const cellW = (innerW - gap * (cols - 1)) / cols;
    const cellH = (innerH - gap * (rows - 1)) / rows;
    for (let col = 0; col < cols; col++) {
      const x0 = pad + col * (cellW + gap);
      for (let row = 0; row < rows; row++) {
        const y0 = pad + row * (cellH + gap);
        ctx.fillStyle = "#0b1a30";
        ctx.fillRect(x0, y0, cellW, cellH);
      }
    }
    panelBaseCache[style] = c;
    return c;
  }

  async function loadCadMeshesOnce() {
    const resp = await fetch("/cad_assets/cad_scene_manifest.json");
    cadManifest = await resp.json();
    let totalTris = 0;
    for (const [name, info] of Object.entries(cadManifest.parts)) {
      const objResp = await fetch("/cad_assets/" + info.mesh);
      const objText = await objResp.text();
      const mesh = parseObjToMesh(objText);
      cpuMeshes[name] = {
        positions: mesh.positions,
        normals: mesh.normals,
        count: mesh.count,
        color: hexToRgb(info.color),
      };
      totalTris += Math.floor(mesh.count / 3);
    }
    cadTotalTris = totalTris;
    cadReady = true;
  }

  // ---------------------------------------------------------------------------
  // Independent Per-Machine Controller (WebGL + Camera + Stats)
  // ---------------------------------------------------------------------------
  const phaseLabels = {
    idle: "Ready",
    starting: "Starting",
    running: "Running",
    paused: "Paused",
    stopping: "Stopping",
    completed: "Completed",
    stopped: "Stopped",
    faulted: "Faulted",
    emergency_stopped: "Emergency stopped",
    loading: "Loading",
    recovering: "Resetting",
    disconnected: "Offline",
  };

  class MachineViewport {
    constructor(spec) {
      this.id = spec.id;
      this.panelStyle = spec.defaultStyle;
      this.cardEl = document.querySelector(`[data-machine="${this.id}"]`);
      this.statsEl = document.querySelector(`[data-stats-machine="${this.id}"]`);
      this.canvas = document.querySelector(`[data-gl-canvas="${this.id}"]`);
      this.axes = document.querySelector(`[data-axes="${this.id}"]`);
      this.meshStatusEl = document.querySelector(`[data-mesh-status="${this.id}"]`);
      this.worldPane = document.querySelector(`[data-world-pane="${this.id}"]`);
      this.cameraPane = document.querySelector(`[data-camera-pane="${this.id}"]`);
      this.worldTools = document.querySelector(`[data-world-tools="${this.id}"]`);
      this.cameraTools = document.querySelector(`[data-camera-tools="${this.id}"]`);
      this.cameraImg = document.querySelector(`[data-camera-img="${this.id}"]`);
      this.visionOverlay = document.querySelector(`[data-vision-overlay="${this.id}"]`);
      this.cameraEmpty = document.querySelector(`[data-camera-empty="${this.id}"]`);

      this.viewMode = "iso";
      this.selectedPane = "world";
      this.selectedFeed = "live";
      this.needsRender = true;
      this.latestState = null;
      this.cameraKey = undefined;
      this.pollingCamera = false;
      this.lastCameraObjectUrl = null;
      this.camera = {
        azimuth: -0.86,
        elevation: 0.53,
        distance: 3.12,
        target: [0.78, 0.0, 0.30],
      };

      this.gl = this.canvas ? this.canvas.getContext("webgl", { antialias: true }) : null;
      this.gpuMeshes = {};
      this.meshesUploaded = false;
      this.meshProgram = null;
      this.sprayProgram = null;
      this.sprayJetProgram = null;
      this.grid = null;
      this.quadBuffers = null;
      this.zoneSprayBuffers = [];
      this.panelTex = null;
      this.texCanvas = null;
      this.texCtx = null;
      this.soilingCanvas = null;
      this.soilingCtx = null;

      this.initWebGL();
      this.bindEvents();
      buildPanelBaseCanvas(this.panelStyle);
      panelImageListeners.push((style) => {
        if (this.panelStyle === style && this.latestState?.heatmap) {
          this.updatePanelTexture(this.latestState.heatmap);
        }
      });
    }

    initWebGL() {
      const gl = this.gl;
      if (!gl) {
        if (this.meshStatusEl) this.meshStatusEl.textContent = "WebGL unavailable";
        return;
      }

      const compile = (type, src) => {
        const s = gl.createShader(type);
        gl.shaderSource(s, src);
        gl.compileShader(s);
        return s;
      };
      const createProgram = (vsSrc, fsSrc) => {
        const p = gl.createProgram();
        gl.attachShader(p, compile(gl.VERTEX_SHADER, vsSrc));
        gl.attachShader(p, compile(gl.FRAGMENT_SHADER, fsSrc));
        gl.linkProgram(p);
        return p;
      };

      const vsMesh = `
        attribute vec3 aPos;
        attribute vec3 aNorm;
        uniform mat4 uMVP;
        uniform mat4 uModel;
        varying vec3 vNorm;
        void main() {
          gl_Position = uMVP * vec4(aPos, 1.0);
          vNorm = mat3(uModel) * aNorm;
        }
      `;
      const fsMesh = `
        precision mediump float;
        varying vec3 vNorm;
        uniform vec3 uColor;
        void main() {
          vec3 n = normalize(vNorm);
          vec3 l1 = normalize(vec3(0.35, -0.55, 0.82));
          vec3 l2 = normalize(vec3(-0.64, 0.5, 0.5));
          float diffuse = max(dot(n, l1), 0.0) * 0.61 + max(dot(n, l2), 0.0) * 0.28;
          vec3 col = uColor * (0.38 + diffuse);
          gl_FragColor = vec4(col, 1.0);
        }
      `;
      this.meshProgram = createProgram(vsMesh, fsMesh);

      const vertices = [];
      for (let i = -8; i <= 14; i++) {
        const x = i * 0.18;
        vertices.push(x, -1.8, -0.32, x, 1.8, -0.32);
      }
      for (let i = -10; i <= 10; i++) {
        const y = i * 0.18;
        vertices.push(-1.44, y, -0.32, 2.52, y, -0.32);
      }
      this.grid = { buffer: gl.createBuffer(), count: vertices.length / 3 };
      gl.bindBuffer(gl.ARRAY_BUFFER, this.grid.buffer);
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(vertices), gl.STATIC_DRAW);

      const vsTex = `
        attribute vec3 aPos;
        attribute vec2 aUV;
        uniform mat4 uMVP;
        varying vec2 vUV;
        void main() {
          gl_Position = uMVP * vec4(aPos, 1.0);
          vUV = aUV;
        }
      `;
      const fsTex = `
        precision mediump float;
        varying vec2 vUV;
        uniform sampler2D uTex;
        void main() {
          gl_FragColor = texture2D(uTex, vUV);
        }
      `;
      this.sprayProgram = createProgram(vsTex, fsTex);

      const vsJet = `
        attribute vec3 aPos;
        uniform mat4 uMVP;
        void main() {
          gl_Position = uMVP * vec4(aPos, 1.0);
        }
      `;
      const fsJet = `
        precision mediump float;
        uniform vec4 uJetColor;
        void main() {
          gl_FragColor = uJetColor;
        }
      `;
      this.sprayJetProgram = createProgram(vsJet, fsJet);

      this.zoneSprayBuffers = [];
      for (let z = 0; z < 3; z++) {
        const y0 = -0.315 + z * 0.210 + 0.012;
        const y1 = -0.315 + (z + 1) * 0.210 - 0.012;
        const xC = 0.035;
        const jetVerts = new Float32Array([
          // Vertical nozzle spray curtain from applicator bar down to glass
          xC, y0, 0.050,  xC, y1, 0.050,  xC, y1, 0.004,
          xC, y0, 0.050,  xC, y1, 0.004,  xC, y0, 0.004,
          // Narrow localized footprint band on panel surface
          xC - 0.010, y0, 0.0045,  xC + 0.010, y0, 0.0045,  xC + 0.010, y1, 0.0045,
          xC - 0.010, y0, 0.0045,  xC + 0.010, y1, 0.0045,  xC - 0.010, y1, 0.0045,
        ]);
        const jb = gl.createBuffer();
        gl.bindBuffer(gl.ARRAY_BUFFER, jb);
        gl.bufferData(gl.ARRAY_BUFFER, jetVerts, gl.STATIC_DRAW);
        this.zoneSprayBuffers.push({ buffer: jb, count: jetVerts.length / 3 });
      }

      const qPos = new Float32Array([
        0.150, -0.315, 0.0015,
        1.350, -0.315, 0.0015,
        1.350,  0.315, 0.0015,
        0.150, -0.315, 0.0015,
        1.350,  0.315, 0.0015,
        0.150,  0.315, 0.0015,
      ]);
      const qUV = new Float32Array([0, 0, 1, 0, 1, 1, 0, 0, 1, 1, 0, 1]);
      const pb = gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER, pb);
      gl.bufferData(gl.ARRAY_BUFFER, qPos, gl.STATIC_DRAW);
      const ub = gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER, ub);
      gl.bufferData(gl.ARRAY_BUFFER, qUV, gl.STATIC_DRAW);
      this.quadBuffers = { pos: pb, uv: ub };

      this.texCanvas = document.createElement("canvas");
      this.texCanvas.width = 1024;
      this.texCanvas.height = 512;
      this.texCtx = this.texCanvas.getContext("2d");
      this.soilingCanvas = document.createElement("canvas");
      this.soilingCanvas.width = 120;
      this.soilingCanvas.height = 63;
      this.soilingCtx = this.soilingCanvas.getContext("2d");
      this.panelTex = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D, this.panelTex);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);

      // Initialize panel texture immediately with the machine's photo
      const initBase = buildPanelBaseCanvas(this.panelStyle);
      this.texCtx.drawImage(initBase, 0, 0, this.texCanvas.width, this.texCanvas.height);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, this.texCanvas);
    }

    uploadMeshesIfReady() {
      const gl = this.gl;
      if (!gl || !cadReady || this.meshesUploaded) return;
      for (const [name, mesh] of Object.entries(cpuMeshes)) {
        const posBuf = gl.createBuffer();
        gl.bindBuffer(gl.ARRAY_BUFFER, posBuf);
        gl.bufferData(gl.ARRAY_BUFFER, mesh.positions, gl.STATIC_DRAW);
        const normBuf = gl.createBuffer();
        gl.bindBuffer(gl.ARRAY_BUFFER, normBuf);
        gl.bufferData(gl.ARRAY_BUFFER, mesh.normals, gl.STATIC_DRAW);
        this.gpuMeshes[name] = { posBuf, normBuf, count: mesh.count, color: mesh.color };
      }
      this.meshesUploaded = true;
      this.needsRender = true;
      if (this.meshStatusEl) {
        this.meshStatusEl.textContent = `${Object.keys(this.gpuMeshes).length} CAD meshes · ${cadTotalTris.toLocaleString()} triangles`;
      }
    }

    updatePanelTexture(heatmap) {
      if (!heatmap || !this.texCtx || !this.soilingCtx || !this.gl) return;
      const { nx, ny, water, visited } = heatmap;
      const isRealImg = this.panelStyle.startsWith("img:");
      if (this.soilingCanvas.width !== nx || this.soilingCanvas.height !== ny) {
        this.soilingCanvas.width = nx;
        this.soilingCanvas.height = ny;
      }
      const img = this.soilingCtx.createImageData(nx, ny);
      for (let ix = 0; ix < nx; ix++) {
        for (let iy = 0; iy < ny; iy++) {
          const w = water[ix][iy];
          let r = 0, g = 0, b = 0, a = 0;
          const wa = Math.min(0.45, w * 0.55);
          if (wa > 0.01) {
            r = 94;
            g = 234;
            b = 212;
            a = wa;
          }
          if (!isRealImg) {
            const d = heatmap.dust[ix][iy];
            const da = Math.min(0.88, d * 0.85);
            if (da > 0.01) {
              const outA = da + a * (1 - da);
              r = (194 * da + r * a * (1 - da)) / outA;
              g = (174 * da + g * a * (1 - da)) / outA;
              b = (138 * da + b * a * (1 - da)) / outA;
              a = outA;
            }
          }
          const idx = (iy * nx + ix) * 4;
          img.data[idx] = r;
          img.data[idx + 1] = g;
          img.data[idx + 2] = b;
          img.data[idx + 3] = Math.round(a * 255);
        }
      }
      this.soilingCtx.putImageData(img, 0, 0);

      const base = buildPanelBaseCanvas(this.panelStyle);
      this.texCtx.clearRect(0, 0, this.texCanvas.width, this.texCanvas.height);
      this.texCtx.drawImage(base, 0, 0, this.texCanvas.width, this.texCanvas.height);
      if (isRealImg && visited) {
        const cleanBase = panelBaseCache[this.panelStyle + ":clean"] || buildPanelBaseCanvas("mono");
        const colW = this.texCanvas.width / nx;
        this.texCtx.save();
        for (let ix = 0; ix < nx; ix++) {
          let anyVisited = false;
          for (let iy = 0; iy < ny; iy++) {
            if (visited[ix] && visited[ix][iy]) {
              anyVisited = true;
              break;
            }
          }
          if (anyVisited) {
            const sx = ix * colW;
            this.texCtx.drawImage(cleanBase, sx, 0, colW + 1, cleanBase.height, sx, 0, colW + 1, this.texCanvas.height);
          }
        }
        this.texCtx.restore();
      }
      this.texCtx.imageSmoothingEnabled = true;
      this.texCtx.drawImage(this.soilingCanvas, 0, 0, this.texCanvas.width, this.texCanvas.height);

      this.gl.bindTexture(this.gl.TEXTURE_2D, this.panelTex);
      this.gl.texImage2D(this.gl.TEXTURE_2D, 0, this.gl.RGBA, this.gl.RGBA, this.gl.UNSIGNED_BYTE, this.texCanvas);
      this.needsRender = true;
    }

    drawOrientation(view) {
      const ctx = this.axes?.getContext("2d");
      if (!ctx) return;
      const cx = 38;
      const cy = 38;
      const directions = [
        { axis: "X", color: "#fbbf24", offset: 0 },
        { axis: "Y", color: "#5eead4", offset: 4 },
        { axis: "Z", color: "#cbd5e1", offset: 8 },
      ].sort((a, b) => view[a.offset + 2] - view[b.offset + 2]);
      ctx.clearRect(0, 0, this.axes.width, this.axes.height);
      ctx.font = "11px Consolas, monospace";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      for (const { axis, color, offset } of directions) {
        const dx = view[offset];
        const dy = -view[offset + 1];
        ctx.lineWidth = 1.65;
        ctx.strokeStyle = ctx.fillStyle = color;
        ctx.beginPath();
        ctx.moveTo(cx, cy);
        ctx.lineTo(cx + dx * 24, cy + dy * 24);
        ctx.stroke();
        if (Math.hypot(dx, dy) > 0.18) ctx.fillText(axis, cx + dx * 32, cy + dy * 32);
      }
      ctx.fillStyle = "#cbd5e1";
      ctx.fillRect(cx - 1, cy - 1, 2, 2);
    }

    renderFrame() {
      this.uploadMeshesIfReady();
      const gl = this.gl;
      const canvas = this.canvas;
      if (!gl || !canvas || !this.meshesUploaded || canvas.closest("[hidden]")) return;
      if (canvas.clientWidth === 0 || canvas.clientHeight === 0) return;

      const ratio = Math.min(window.devicePixelRatio || 1, 1.5);
      const width = Math.max(1, Math.round(canvas.clientWidth * ratio));
      const height = Math.max(1, Math.round(canvas.clientHeight * ratio));
      if (width !== canvas.width || height !== canvas.height) {
        canvas.width = width;
        canvas.height = height;
        this.needsRender = true;
      }
      if (!this.needsRender) return;
      this.needsRender = false;

      gl.viewport(0, 0, canvas.width, canvas.height);
      gl.clearColor(0.035, 0.114, 0.200, 1.0);
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      gl.enable(gl.DEPTH_TEST);

      if (this.viewMode === "head") {
        this.camera.target[0] = (this.latestState?.physics?.x_mm || 0) * 0.001 + 0.15;
      }
      const distance = this.camera.distance * Math.max(1, 1.19 / (canvas.width / canvas.height));
      const ex = this.camera.target[0] + distance * Math.cos(this.camera.elevation) * Math.cos(this.camera.azimuth);
      const ey = this.camera.target[1] + distance * Math.cos(this.camera.elevation) * Math.sin(this.camera.azimuth);
      const ez = this.camera.target[2] + distance * Math.sin(this.camera.elevation);
      const view = Mat4.lookAt([ex, ey, ez], this.camera.target, [0, 0, 1]);
      this.drawOrientation(view);
      const proj = Mat4.perspective((45 * Math.PI) / 180, canvas.width / canvas.height, 0.05, 20.0);
      const vp = Mat4.multiply(proj, view);

      const phys = this.latestState ? this.latestState.physics : { x_mm: 0, head_pivot_deg: 0, roller_angle_rad: 0, shaft_angle_rad: 0 };
      const xM = (phys.x_mm || 0) * 0.001;
      const headRad = ((phys.head_pivot_deg || 0) * Math.PI) / 180;
      const rollerRad = phys.roller_angle_rad || 0;
      const shaftRad = phys.shaft_angle_rad || 0;

      const bridgeModel = Mat4.translate(cadManifest.home_world_x_m + xM, 0, 0);
      const piv = cadManifest.head_pivot_local_m;
      const headModel = Mat4.multiply(
        Mat4.multiply(bridgeModel, Mat4.translate(piv[0], piv[1], piv[2])),
        Mat4.rotateY(headRad)
      );
      const roff = cadManifest.roller_offset_from_pivot_m;
      const rollerModel = Mat4.multiply(
        Mat4.multiply(headModel, Mat4.translate(roff[0], roff[1], roff[2])),
        Mat4.rotateY(rollerRad)
      );
      const sw = cadManifest.sync_shaft_world_m;
      const shaftModel = Mat4.multiply(Mat4.translate(sw[0], sw[1], sw[2]), Mat4.rotateY(shaftRad));

      const modelMap = {
        fixed_frame: Mat4.identity(),
        solar_panel: Mat4.identity(),
        sync_shaft: shaftModel,
        moving_bridge: bridgeModel,
        applicator_bar: bridgeModel,
        cleaning_head: headModel,
        roller_brush: rollerModel,
      };

      gl.useProgram(this.meshProgram);
      const aPos = gl.getAttribLocation(this.meshProgram, "aPos");
      const aNorm = gl.getAttribLocation(this.meshProgram, "aNorm");
      const uMVP = gl.getUniformLocation(this.meshProgram, "uMVP");
      const uModel = gl.getUniformLocation(this.meshProgram, "uModel");
      const uColor = gl.getUniformLocation(this.meshProgram, "uColor");

      gl.enableVertexAttribArray(aPos);
      gl.enableVertexAttribArray(aNorm);

      // Reference grid always on
      if (this.grid) {
        gl.bindBuffer(gl.ARRAY_BUFFER, this.grid.buffer);
        gl.vertexAttribPointer(aPos, 3, gl.FLOAT, false, 0, 0);
        gl.disableVertexAttribArray(aNorm);
        gl.vertexAttrib3f(aNorm, 0, 0, 1);
        gl.uniformMatrix4fv(uMVP, false, vp);
        gl.uniformMatrix4fv(uModel, false, Mat4.identity());
        gl.uniform3f(uColor, 0.145, 0.282, 0.440);
        gl.drawArrays(gl.LINES, 0, this.grid.count);
        gl.enableVertexAttribArray(aNorm);
      }

      for (const [name, mesh] of Object.entries(this.gpuMeshes)) {
        const model = modelMap[name] || Mat4.identity();
        const mvp = Mat4.multiply(vp, model);
        gl.bindBuffer(gl.ARRAY_BUFFER, mesh.posBuf);
        gl.vertexAttribPointer(aPos, 3, gl.FLOAT, false, 0, 0);
        gl.bindBuffer(gl.ARRAY_BUFFER, mesh.normBuf);
        gl.vertexAttribPointer(aNorm, 3, gl.FLOAT, false, 0, 0);
        gl.uniformMatrix4fv(uMVP, false, mvp);
        gl.uniformMatrix4fv(uModel, false, model);
        gl.uniform3fv(uColor, mesh.color);
        gl.drawArrays(gl.TRIANGLES, 0, mesh.count);
      }

      // Panel surface overlay always on
      gl.useProgram(this.sprayProgram);
      const taPos = gl.getAttribLocation(this.sprayProgram, "aPos");
      const taUV = gl.getAttribLocation(this.sprayProgram, "aUV");
      gl.enableVertexAttribArray(taPos);
      gl.enableVertexAttribArray(taUV);
      gl.bindBuffer(gl.ARRAY_BUFFER, this.quadBuffers.pos);
      gl.vertexAttribPointer(taPos, 3, gl.FLOAT, false, 0, 0);
      gl.bindBuffer(gl.ARRAY_BUFFER, this.quadBuffers.uv);
      gl.vertexAttribPointer(taUV, 2, gl.FLOAT, false, 0, 0);
      gl.uniformMatrix4fv(gl.getUniformLocation(this.sprayProgram, "uMVP"), false, vp);
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, this.panelTex);
      gl.uniform1i(gl.getUniformLocation(this.sprayProgram, "uTex"), 0);
      gl.drawArrays(gl.TRIANGLES, 0, 6);

      // Targeted active-zone nozzle spray indicator (only lit for active wet mask bits)
      const activeWetMask = Number(this.latestState?.active_wet_mask || 0);
      if (activeWetMask > 0 && this.sprayJetProgram && this.zoneSprayBuffers.length === 3) {
        const jetMVP = Mat4.multiply(vp, bridgeModel);
        gl.useProgram(this.sprayJetProgram);
        const jaPos = gl.getAttribLocation(this.sprayJetProgram, "aPos");
        gl.enableVertexAttribArray(jaPos);
        gl.uniformMatrix4fv(gl.getUniformLocation(this.sprayJetProgram, "uMVP"), false, jetMVP);
        gl.uniform4f(gl.getUniformLocation(this.sprayJetProgram, "uJetColor"), 0.22, 0.74, 0.97, 0.62);
        gl.enable(gl.BLEND);
        gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
        gl.depthMask(false);
        for (let z = 0; z < 3; z++) {
          if ((activeWetMask & (1 << z)) === 0) continue;
          const jb = this.zoneSprayBuffers[z];
          gl.bindBuffer(gl.ARRAY_BUFFER, jb.buffer);
          gl.vertexAttribPointer(jaPos, 3, gl.FLOAT, false, 0, 0);
          gl.drawArrays(gl.TRIANGLES, 0, jb.count);
        }
        gl.depthMask(true);
        gl.disable(gl.BLEND);
      }
    }

    setViewMode(mode) {
      this.viewMode = mode;
      this.needsRender = true;
      for (const btn of this.cardEl.querySelectorAll(`[data-view]`)) {
        btn.setAttribute("aria-pressed", String(btn.dataset.view === mode));
      }
    }

    applyView(mode) {
      const presets = {
        iso: [-0.86, 0.53, 3.12, [0.78, 0, 0.30]],
        top: [-1.57, 1.50, 1.95, [0.75, 0, 0]],
        side: [-1.57, 0.12, 2.32, [0.75, 0, 0.34]],
        head: [-0.65, 0.35, 0.96, [0.15, 0, 0.05]],
      };
      const [az, el, dist, target] = presets[mode];
      this.camera.azimuth = az;
      this.camera.elevation = el;
      this.camera.distance = dist;
      this.camera.target = [...target];
      this.setViewMode(mode);
    }

    bindEvents() {
      if (!this.cardEl || !this.canvas) return;
      let pointer = null;

      this.canvas.addEventListener("pointerdown", (event) => {
        if (event.button !== 0 || pointer) return;
        pointer = { id: event.pointerId, x: event.clientX, y: event.clientY };
        this.canvas.setPointerCapture(event.pointerId);
      });
      const endOrbit = (event) => {
        if (pointer?.id === event.pointerId) pointer = null;
      };
      this.canvas.addEventListener("pointerup", endOrbit);
      this.canvas.addEventListener("pointercancel", endOrbit);
      this.canvas.addEventListener("lostpointercapture", endOrbit);

      const orbit = (dx, dy) => {
        this.setViewMode("manual");
        this.camera.azimuth -= dx * 0.008;
        this.camera.elevation = Math.max(0.05, Math.min(1.52, this.camera.elevation + dy * 0.008));
      };
      this.canvas.addEventListener("pointermove", (event) => {
        if (pointer?.id !== event.pointerId) return;
        orbit(event.clientX - pointer.x, event.clientY - pointer.y);
        pointer.x = event.clientX;
        pointer.y = event.clientY;
      });
      const zoom = (delta) => {
        this.camera.distance = Math.max(0.65, Math.min(5, this.camera.distance + delta));
        this.needsRender = true;
      };
      this.canvas.addEventListener("wheel", (event) => {
        event.preventDefault();
        zoom(event.deltaY * 0.002);
      }, { passive: false });
      this.canvas.addEventListener("keydown", (event) => {
        const moves = { ArrowLeft: [-15, 0], ArrowRight: [15, 0], ArrowUp: [0, 15], ArrowDown: [0, -15] };
        if (moves[event.key]) orbit(...moves[event.key]);
        else if (event.key === "+" || event.key === "=") zoom(-0.15);
        else if (event.key === "-") zoom(0.15);
        else if (event.key.toLowerCase() === "f") this.applyView("iso");
        else return;
        event.preventDefault();
      });

      for (const btn of this.cardEl.querySelectorAll("[data-view]")) {
        btn.addEventListener("click", () => this.applyView(btn.dataset.view));
      }
      for (const btn of this.cardEl.querySelectorAll("[data-pane]")) {
        btn.addEventListener("click", () => {
          this.selectedPane = btn.dataset.pane;
          for (const other of this.cardEl.querySelectorAll("[data-pane]")) {
            other.setAttribute("aria-pressed", String(other === btn));
          }
          this.worldPane.hidden = this.worldTools.hidden = this.selectedPane !== "world";
          this.cameraPane.hidden = this.cameraTools.hidden = this.selectedPane !== "camera";
          if (this.selectedPane === "world") this.needsRender = true;
          else this.pollCamera();
        });
      }
    }

    clearCamera() {
      if (this.cameraImg) this.cameraImg.hidden = true;
      if (this.visionOverlay) this.visionOverlay.hidden = true;
      if (this.cameraEmpty) {
        this.cameraEmpty.hidden = false;
        this.cameraEmpty.textContent = "Waiting for camera frames…";
      }
    }

    drawVisionOverlay(vision) {
      const ov = this.visionOverlay;
      if (!ov) return;
      const ctx = ov.getContext("2d");
      ctx.clearRect(0, 0, ov.width, ov.height);
      if (!vision) return;

      const xMin = 750 - 1428.7 / 2;
      const xSpan = 1428.7;
      const yMin = -822.546 / 2;
      const ySpan = 822.546;
      const pxX = (xMm) => ((150 + xMm - xMin) / xSpan) * ov.width;
      const pxY = (yMm) => ((-315 + yMm - yMin) / ySpan) * ov.height;

      ctx.strokeStyle = "rgba(94, 234, 212, 0.45)";
      ctx.lineWidth = 1;
      ctx.setLineDash([4, 4]);
      for (const zy of [210, 420]) {
        const py = pxY(zy);
        ctx.beginPath();
        ctx.moveTo(pxX(0), py);
        ctx.lineTo(pxX(1200), py);
        ctx.stroke();
      }
      ctx.setLineDash([]);

      for (const d of vision.detections || []) {
        if (Array.isArray(d.bbox_px) && d.bbox_px.length === 4 && d.bbox_px[2] > d.bbox_px[0]) {
          const fw = Array.isArray(d.frame_size) && d.frame_size[0] > 0 ? d.frame_size[0] : 640;
          const fh = Array.isArray(d.frame_size) && d.frame_size[1] > 0 ? d.frame_size[1] : 368;
          const x0 = (d.bbox_px[0] / fw) * ov.width;
          const y0 = (d.bbox_px[1] / fh) * ov.height;
          const bw = Math.max(12, ((d.bbox_px[2] - d.bbox_px[0]) / fw) * ov.width);
          const bh = Math.max(12, ((d.bbox_px[3] - d.bbox_px[1]) / fh) * ov.height);
          const isWet = d.class === "dirt" || d.class === "bird_dropping";
          ctx.strokeStyle = isWet ? "#5eead4" : "#ffb400";
          ctx.lineWidth = 2;
          ctx.strokeRect(x0, y0, bw, bh);
          ctx.fillStyle = isWet ? "rgba(94, 234, 212, 0.95)" : "rgba(255, 180, 0, 0.95)";
          ctx.font = "bold 11px sans-serif";
          const lbl = `${d.class || "debris"} ${(d.confidence * 100).toFixed(0)}% (N${d.target_nozzle_id ?? 0})`;
          ctx.fillText(lbl, x0 + 2, Math.max(13, y0 - 4));
        } else {
          const x0 = pxX(d.x0_mm);
          const y0 = pxY(d.y0_mm);
          const x1 = pxX(d.x1_mm);
          const y1 = pxY(d.y1_mm);
          const isWet = d.class === "dirt" || d.class === "bird_dropping";
          ctx.strokeStyle = isWet ? "#5eead4" : "#ffb400";
          ctx.lineWidth = 2;
          ctx.strokeRect(x0 - 3, y0 - 3, Math.max(12, x1 - x0 + 6), Math.max(12, y1 - y0 + 6));
          ctx.fillStyle = isWet ? "rgba(94, 234, 212, 0.95)" : "rgba(255, 180, 0, 0.95)";
          ctx.font = "bold 11px sans-serif";
          const zoneNum = (d.zone ?? d.target_nozzle_id ?? 0) + 1;
          ctx.fillText(`${d.class || "bio"} ${(d.confidence * 100).toFixed(0)}% (Z${zoneNum})`, x0, Math.max(12, y0 - 5));
        }
      }
    }

    async pollCamera(connectedUntil) {
      if (this.selectedPane !== "camera" || !this.cameraImg || this.pollingCamera) return;
      const world = this.latestState?.safety_snapshot?.world;
      if (!world) return;
      if (connectedUntil && performance.now() >= connectedUntil) {
        this.clearCamera();
        this.cameraKey = undefined;
        if (this.cameraEmpty) this.cameraEmpty.textContent = "Camera state unavailable.";
        return;
      }
      const key = `${world}:live:${this.latestState?.sim_time_s}`;
      if (key === this.cameraKey) return;
      this.pollingCamera = true;
      try {
        const resp = await fetch(`/api/machines/${this.id}/camera?view=live&world=${world}`, {
          cache: "no-store",
          signal: AbortSignal.timeout(4000),
        });
        if (!resp.ok || resp.status === 204 || resp.headers.get("content-type") !== "image/png") {
          this.clearCamera();
          return;
        }
        const blob = await resp.blob();
        const url = URL.createObjectURL(blob);
        this.cameraImg.onload = () => {
          if (this.lastCameraObjectUrl && this.lastCameraObjectUrl !== url) {
            URL.revokeObjectURL(this.lastCameraObjectUrl);
          }
          this.lastCameraObjectUrl = url;
          this.cameraImg.hidden = false;
          if (this.visionOverlay) this.visionOverlay.hidden = false;
          if (this.cameraEmpty) this.cameraEmpty.hidden = true;
        };
        this.cameraImg.onerror = () => {
          URL.revokeObjectURL(url);
          this.clearCamera();
        };
        this.cameraImg.src = url;
        this.cameraKey = key;
      } catch (_) {
        this.clearCamera();
      } finally {
        this.pollingCamera = false;
      }
    }

    setCardField(name, value) {
      const el = this.cardEl?.querySelector(`[data-field="${name}"]`);
      if (el) el.textContent = value;
    }

    setStatField(name, value) {
      const el = this.statsEl?.querySelector(`[data-stat="${name}"]`);
      if (el) el.textContent = value;
    }

    applyState(st) {
      const oldWorld = this.latestState?.safety_snapshot?.world;
      this.latestState = st;

      if (st.panel_style && st.panel_style !== this.panelStyle) {
        this.panelStyle = st.panel_style;
        buildPanelBaseCanvas(this.panelStyle);
      }
      if (oldWorld && oldWorld !== st.safety_snapshot?.world) {
        this.cameraKey = undefined;
        this.clearCamera();
      }

      const phase = st.interaction?.phase || "idle";
      const phaseEl = this.cardEl?.querySelector(`[data-field="phase"]`);
      if (phaseEl) {
        phaseEl.textContent = phaseLabels[phase] || phase;
        phaseEl.dataset.phase = phase;
      }
      const statPhaseEl = this.statsEl?.querySelector(`[data-stat="fsm"]`);
      if (statPhaseEl) {
        statPhaseEl.textContent = st.fsm_state || phaseLabels[phase] || "—";
        statPhaseEl.dataset.phase = phase;
      }

      this.selectedFeed = "live";

      this.updatePanelTexture(st.heatmap);
      this.needsRender = true;

      const numeric = (value, unit = "", digits = 1) =>
        Number.isFinite(value) ? value.toFixed(digits) + unit : "—";

      if (st.vision) {
        this.setCardField(
          "vision-action",
          st.vision.abstain ? "Abstained" : String(st.vision.recommended_action || "—").replaceAll("_", " ")
        );
        this.setCardField("v-dust", numeric(st.vision.estimated_dust_level, "", 2));
        this.setCardField("v-glare", numeric(st.vision.glare_fraction == null ? NaN : st.vision.glare_fraction * 100, "%"));
        this.setCardField(
          "v-mask",
          Number.isInteger(st.vision.wet_zone_mask) ? "0b" + st.vision.wet_zone_mask.toString(2).padStart(3, "0") : "—"
        );
        this.setCardField("v-lat", numeric(st.vision.inference_latency_ms, " ms"));
        this.setCardField(
          "v-lens",
          st.vision.lens_occlusion_suspected == null ? "—" : st.vision.lens_occlusion_suspected ? "Occluded" : "Clear"
        );
        this.drawVisionOverlay(st.vision);
      }

      // Stats tab: Plant & setup engineering values
      const p = st.physics;
      const h = st.hardware;
      const e = st.environment;
      if (p) {
        this.setStatField("torque", `${p.stepper_torque_Nm.toFixed(3)} Nm`);
        this.setStatField("belt", `${p.belt_tight_N.toFixed(1)} / ${p.belt_slack_N.toFixed(1)} N`);
        this.setStatField("skew", `${p.yaw_skew_deg.toFixed(3)}°`);
        this.setStatField("contact", `${p.normal_contact_N.toFixed(2)} N`);
      }
      if (h) {
        this.setStatField("batt", `${(h.battery_protected_mV / 1000).toFixed(2)} V`);
        this.setStatField("batt-i", `${h.battery_mA} mA`);
        this.setStatField("12act", `${h.rail12act_mV} mV`);
        this.setStatField("k1", `${h.k1_energized ? "CLOSED" : "OPEN"} / ${h.chain_ok ? "OK" : "TRIP"}`);
        this.setStatField("wd", h.wd_health ? "HEALTHY" : "RESET TRIP");
        this.setStatField("home", `${h.home_left ? 1 : 0} / ${h.home_right ? 1 : 0}`);
        this.setStatField("flow", h.pump_flows_mL_s.map((v) => v.toFixed(2)).join(" / ") + " mL/s");
        this.setStatField("leak", `${h.leak_adc_raw} (${h.leak_detected ? "LEAK!" : "DRY"})`);
      }
      if (e) {
        this.setStatField("dust-rem", `${e.dust_removed_pct.toFixed(1)}%`);
        this.setStatField("stub-rem", `${e.stubborn_removed_pct.toFixed(1)}%`);
        this.setStatField("water-used", `${e.water_delivered_mL.toFixed(1)} mL`);
        this.setStatField("pr", e.performance_ratio.toFixed(3));
      }
      this.setStatField("boot", `${st.boot_id} / ${st.session_id ? "BOUND" : "0"}`);
      this.setStatField("seq", `${st.seq}`);
      this.setStatField("lease", `${st.lease_remaining_ms} ms`);
      this.setStatField("pass-count", st.passes_completed ?? "—");
      this.setStatField("serial-noise", numeric(st.serial_noise_rate == null ? NaN : st.serial_noise_rate * 100, "%", 0));
      this.setStatField("serial-retries", st.serial_retries ?? "—");
    }
  }

  // ---------------------------------------------------------------------------
  // Accessible Tab Switching (Machines | Stats)
  // ---------------------------------------------------------------------------
  const tabButtons = Array.from(document.querySelectorAll('.sim-tablist [role="tab"]'));
  const tabPanels = Array.from(document.querySelectorAll('.tab-panels > [role="tabpanel"]'));

  function selectTab(targetTab, moveFocus = false) {
    for (const tab of tabButtons) {
      const selected = tab === targetTab;
      tab.setAttribute("aria-selected", String(selected));
      tab.toggleAttribute("focusgroupstart", selected);
    }
    for (const panel of tabPanels) {
      const visible = panel.getAttribute("aria-labelledby") === targetTab.id;
      panel.hidden = !visible;
    }
    if (moveFocus) targetTab.focus();
    targetTab.scrollIntoView({ block: "nearest", inline: "nearest" });
    if (targetTab.id === "tab-machines") {
      for (const vp of viewports) vp.needsRender = true;
    }
  }

  for (const tab of tabButtons) {
    tab.addEventListener("click", () => selectTab(tab));
    tab.addEventListener("keydown", (event) => {
      const idx = tabButtons.indexOf(tab);
      let nextIdx = -1;
      if (event.key === "ArrowRight") nextIdx = (idx + 1) % tabButtons.length;
      else if (event.key === "ArrowLeft") nextIdx = (idx - 1 + tabButtons.length) % tabButtons.length;
      else if (event.key === "Home") nextIdx = 0;
      else if (event.key === "End") nextIdx = tabButtons.length - 1;
      if (nextIdx >= 0) {
        event.preventDefault();
        selectTab(tabButtons[nextIdx], true);
      }
    });
  }

  for (const panel of tabPanels) {
    panel.addEventListener("beforematch", () => {
      const associatedTab = tabButtons.find((t) => t.id === panel.getAttribute("aria-labelledby"));
      if (associatedTab) selectTab(associatedTab);
    });
  }

  // ---------------------------------------------------------------------------
  // Main Polling & Animation Loop
  // ---------------------------------------------------------------------------
  const viewports = MACHINES.map((spec) => new MachineViewport(spec));
  const viewportById = Object.fromEntries(viewports.map((vp) => [vp.id, vp]));

  let pollingMachines = false;
  let connectedUntil = 0;
  let attemptedState = false;

  function updateConnectionBanner() {
    const conn = document.getElementById("connection");
    if (!conn) return;
    const online = performance.now() < connectedUntil;
    const isNative = viewports[0]?.latestState?.interaction?.mode === "cpp";
    conn.textContent = online ? (isNative ? "Native bridge" : "Virtual hardware")
      : attemptedState ? "State link unavailable" : "Connecting";
    conn.dataset.online = String(online);
  }

  async function pollMachines() {
    if (pollingMachines) return;
    pollingMachines = true;
    const requestedAt = performance.now();
    try {
      const resp = await fetch("/api/machines", {
        cache: "no-store",
        signal: AbortSignal.timeout(3000),
      });
      if (!resp.ok) return;
      const payload = await resp.json();
      const list = Array.isArray(payload.machines) ? payload.machines : [];
      if (list.length) {
        connectedUntil = requestedAt + 1200;
        for (const st of list) {
          const vp = viewportById[st.machine_id] || viewports[0];
          if (vp) vp.applyState(st);
        }
        for (const vp of viewports) {
          if (vp.selectedPane === "camera") vp.pollCamera(connectedUntil);
        }
      }
    } catch (_) {
      // Ignore transient poll errors; updateConnectionBanner reflects timeout.
    } finally {
      pollingMachines = false;
      attemptedState = true;
      updateConnectionBanner();
    }
  }

  function animationLoop() {
    for (const vp of viewports) vp.renderFrame();
    requestAnimationFrame(animationLoop);
  }

  loadCadMeshesOnce().then(() => {
    for (const vp of viewports) vp.uploadMeshesIfReady();
  });
  pollMachines();
  setInterval(pollMachines, 250);
  setInterval(updateConnectionBanner, 500);
  requestAnimationFrame(animationLoop);
})();
