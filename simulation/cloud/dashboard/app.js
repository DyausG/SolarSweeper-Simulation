/* SolarSweeper HW-V1-A WebGL1 Real-CAD Digital Twin + Live Telemetry Client */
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
      m[12] = x; m[13] = y; m[14] = z;
      return m;
    },
    rotateY(rad) {
      const m = Mat4.identity();
      const c = Math.cos(rad), s = Math.sin(rad);
      m[0] = c; m[2] = -s;
      m[8] = s; m[10] = c;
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
      let zx = eye[0] - target[0], zy = eye[1] - target[1], zz = eye[2] - target[2];
      let len = Math.hypot(zx, zy, zz) || 1;
      zx /= len; zy /= len; zz /= len;
      let xx = up[1] * zz - up[2] * zy;
      let xy = up[2] * zx - up[0] * zz;
      let xz = up[0] * zy - up[1] * zx;
      len = Math.hypot(xx, xy, xz) || 1;
      xx /= len; xy /= len; xz /= len;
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
        const p0 = verts[i0], p1 = verts[i1], p2 = verts[i2];
        const ux = p1[0] - p0[0], uy = p1[1] - p0[1], uz = p1[2] - p0[2];
        const vx = p2[0] - p0[0], vy = p2[1] - p0[1], vz = p2[2] - p0[2];
        let nx = uy * vz - uz * vy;
        let ny = uz * vx - ux * vz;
        let nz = ux * vy - uy * vx;
        const nl = Math.hypot(nx, ny, nz) || 1;
        nx /= nl; ny /= nl; nz /= nl;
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
  // WebGL1 CAD Scene Renderer
  // ---------------------------------------------------------------------------
  const canvas = document.getElementById("gl-canvas");
  const gl = canvas.getContext("webgl", { antialias: true });
  let cadManifest = null;
  const gpuMeshes = {};
  let panelTex = null;
  let texCanvas = null;
  let texCtx = null;
  let soilingCanvas = null;
  let soilingCtx = null;
  let selectedPanelStyle = "mono";
  const panelBaseCache = {};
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
  let quadBuffers = null;
  let sprayProgram = null;
  let meshProgram = null;
  let latestState = null;

  const camera = {
    azimuth: -0.78,
    elevation: 0.58,
    distance: 2.35,
    target: [0.80, 0.0, 0.15],
  };

  function compileShader(type, src) {
    const s = gl.createShader(type);
    gl.shaderSource(s, src);
    gl.compileShader(s);
    return s;
  }

  function createProgram(vsSrc, fsSrc) {
    const p = gl.createProgram();
    gl.attachShader(p, compileShader(gl.VERTEX_SHADER, vsSrc));
    gl.attachShader(p, compileShader(gl.FRAGMENT_SHADER, fsSrc));
    gl.linkProgram(p);
    return p;
  }

  function initWebGL() {
    if (!gl) {
      document.getElementById("mesh-status").textContent = "WebGL unavailable";
      return;
    }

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
        vec3 l1 = normalize(vec3(0.45, -0.35, 0.82));
        vec3 l2 = normalize(vec3(-0.5, 0.5, 0.4));
        float diff = max(dot(n, l1), 0.0) * 0.72 + max(dot(n, l2), 0.0) * 0.25;
        vec3 col = uColor * (0.30 + diff);
        gl_FragColor = vec4(col, 1.0);
      }
    `;
    meshProgram = createProgram(vsMesh, fsMesh);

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
    sprayProgram = createProgram(vsTex, fsTex);

    // Quad sitting flush on solar glass: X in [0.150, 1.350], Y in [-0.315, +0.315], Z = 0.0015
    const qPos = new Float32Array([
      0.150, -0.315, 0.0015,
      1.350, -0.315, 0.0015,
      1.350,  0.315, 0.0015,
      0.150, -0.315, 0.0015,
      1.350,  0.315, 0.0015,
      0.150,  0.315, 0.0015,
    ]);
    const qUV = new Float32Array([
      0, 0, 1, 0, 1, 1,
      0, 0, 1, 1, 0, 1,
    ]);
    const pb = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, pb);
    gl.bufferData(gl.ARRAY_BUFFER, qPos, gl.STATIC_DRAW);
    const ub = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, ub);
    gl.bufferData(gl.ARRAY_BUFFER, qUV, gl.STATIC_DRAW);
    quadBuffers = { pos: pb, uv: ub };

    texCanvas = document.createElement("canvas");
    texCanvas.width = 1024;
    texCanvas.height = 512;
    texCtx = texCanvas.getContext("2d");
    soilingCanvas = document.createElement("canvas");
    soilingCanvas.width = 120;
    soilingCanvas.height = 63;
    soilingCtx = soilingCanvas.getContext("2d");
    panelTex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, panelTex);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
  }

  function buildPanelBaseCanvas(style) {
    if (panelBaseCache[style]) return panelBaseCache[style];
    if (REAL_PANEL_URLS[style]) {
      const c = document.createElement("canvas");
      c.width = 1024;
      c.height = 512;
      const ctx = c.getContext("2d");
      ctx.fillStyle = "#0b1322";
      ctx.fillRect(0, 0, c.width, c.height);
      panelBaseCache[style] = c;
      const img = new Image();
      img.onload = () => {
        ctx.clearRect(0, 0, c.width, c.height);
        ctx.drawImage(img, 0, 0, c.width, c.height);
        if (selectedPanelStyle === style && latestState?.heatmap) {
          updatePanelTexture(latestState.heatmap);
        }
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
          if (selectedPanelStyle === style && latestState?.heatmap) {
            updatePanelTexture(latestState.heatmap);
          }
        };
        cimg.src = REAL_PANEL_CLEAN_URLS[style];
      }
      return c;
    }
    const W = 1024, H = 512;
    const c = document.createElement("canvas");
    c.width = W;
    c.height = H;
    const ctx = c.getContext("2d");

    // Outer anodized/backsheet border
    ctx.fillStyle = style === "poly" ? "#e2e8f0" : style === "thinfilm" ? "#1c1917" : "#d4dbe4";
    ctx.fillRect(0, 0, W, H);

    const pad = 10;
    const innerW = W - pad * 2;
    const innerH = H - pad * 2;

    if (style === "thinfilm") {
      const grad = ctx.createLinearGradient(0, 0, W, H);
      grad.addColorStop(0, "#1c1917");
      grad.addColorStop(0.5, "#292524");
      grad.addColorStop(1, "#171717");
      ctx.fillStyle = grad;
      ctx.fillRect(pad, pad, innerW, innerH);
      // Laser-scribed vertical cell lines
      ctx.strokeStyle = "rgba(168, 162, 158, 0.22)";
      ctx.lineWidth = 1;
      for (let x = pad + 18; x < W - pad; x += 18) {
        ctx.beginPath();
        ctx.moveTo(x, pad);
        ctx.lineTo(x, H - pad);
        ctx.stroke();
      }
      // Subtle glass sheen
      const sheen = ctx.createLinearGradient(0, 0, W, H * 0.7);
      sheen.addColorStop(0, "rgba(255,255,255,0.09)");
      sheen.addColorStop(0.45, "rgba(255,255,255,0.01)");
      sheen.addColorStop(1, "rgba(0,0,0,0.08)");
      ctx.fillStyle = sheen;
      ctx.fillRect(pad, pad, innerW, innerH);
      panelBaseCache[style] = c;
      return c;
    }

    const cols = style === "halfcut" ? 20 : 12;
    const rows = 6;
    const gap = style === "halfcut" ? 3 : 4;
    const centerGap = style === "halfcut" ? 12 : 0;
    const cellW = (innerW - gap * (cols - 1) - centerGap) / cols;
    const cellH = (innerH - gap * (rows - 1)) / rows;

    // Deterministic pseudo-random helper for polycrystalline facets
    let seed = 42;
    const rand = () => {
      seed = (seed * 1664525 + 1013904223) >>> 0;
      return seed / 4294967296;
    };

    for (let col = 0; col < cols; col++) {
      const extraX = (style === "halfcut" && col >= cols / 2) ? centerGap : 0;
      const x0 = pad + col * (cellW + gap) + extraX;
      for (let row = 0; row < rows; row++) {
        const y0 = pad + row * (cellH + gap);
        ctx.save();
        ctx.beginPath();
        if (style === "mono") {
          // Chamfered monocrystalline wafer corners
          const ch = 6;
          ctx.moveTo(x0 + ch, y0);
          ctx.lineTo(x0 + cellW - ch, y0);
          ctx.lineTo(x0 + cellW, y0 + ch);
          ctx.lineTo(x0 + cellW, y0 + cellH - ch);
          ctx.lineTo(x0 + cellW - ch, y0 + cellH);
          ctx.lineTo(x0 + ch, y0 + cellH);
          ctx.lineTo(x0, y0 + cellH - ch);
          ctx.lineTo(x0, y0 + ch);
          ctx.closePath();
        } else {
          ctx.rect(x0, y0, cellW, cellH);
        }
        ctx.clip();

        if (style === "poly") {
          ctx.fillStyle = "#163b7a";
          ctx.fillRect(x0, y0, cellW, cellH);
          // Multi-crystal silicon grain facets
          for (let f = 0; f < 9; f++) {
            const fx = x0 + rand() * cellW;
            const fy = y0 + rand() * cellH;
            const fw = 12 + rand() * 34;
            const fh = 12 + rand() * 34;
            const shade = Math.floor(rand() * 32);
            ctx.fillStyle = `rgba(${28 + shade}, ${78 + shade * 1.4}, ${155 + shade * 1.6}, 0.45)`;
            ctx.beginPath();
            ctx.moveTo(fx, fy);
            ctx.lineTo(fx + fw, fy + (rand() - 0.5) * 18);
            ctx.lineTo(fx + fw * 0.7, fy + fh);
            ctx.closePath();
            ctx.fill();
          }
        } else if (style === "halfcut") {
          const g = ctx.createLinearGradient(x0, y0, x0 + cellW, y0 + cellH);
          g.addColorStop(0, "#0f1f3a");
          g.addColorStop(1, "#162d52");
          ctx.fillStyle = g;
          ctx.fillRect(x0, y0, cellW, cellH);
        } else {
          const g = ctx.createLinearGradient(x0, y0, x0 + cellW, y0 + cellH);
          g.addColorStop(0, "#0b1322");
          g.addColorStop(0.5, "#111c30");
          g.addColorStop(1, "#09101d");
          ctx.fillStyle = g;
          ctx.fillRect(x0, y0, cellW, cellH);
        }

        // Fine horizontal silver fingers
        ctx.strokeStyle = style === "mono" ? "rgba(180, 198, 220, 0.16)" : "rgba(210, 224, 240, 0.24)";
        ctx.lineWidth = 0.7;
        for (let fy = y0 + 5; fy < y0 + cellH; fy += 5.5) {
          ctx.beginPath();
          ctx.moveTo(x0, fy);
          ctx.lineTo(x0 + cellW, fy);
          ctx.stroke();
        }

        // Vertical silver busbar ribbons
        const busbars = style === "halfcut" ? 2 : 3;
        ctx.fillStyle = style === "mono" ? "rgba(203, 213, 225, 0.55)" : "rgba(226, 232, 240, 0.72)";
        for (let b = 1; b <= busbars; b++) {
          const bx = x0 + (cellW * b) / (busbars + 1);
          ctx.fillRect(bx - 0.8, y0, 1.6, cellH);
        }
        ctx.restore();
      }
    }

    if (style === "halfcut") {
      // Center interconnect busbar
      ctx.fillStyle = "#94a3b8";
      ctx.fillRect(pad + innerW / 2 - 2, pad, 4, innerH);
    }

    // Tempered anti-reflective glass diagonal sheen
    const glass = ctx.createLinearGradient(0, 0, W, H);
    glass.addColorStop(0, "rgba(255, 255, 255, 0.10)");
    glass.addColorStop(0.4, "rgba(255, 255, 255, 0.02)");
    glass.addColorStop(1, "rgba(0, 0, 0, 0.08)");
    ctx.fillStyle = glass;
    ctx.fillRect(pad, pad, innerW, innerH);

    panelBaseCache[style] = c;
    return c;
  }

  async function loadCadMeshes() {
    const resp = await fetch("/cad_assets/cad_scene_manifest.json");
    cadManifest = await resp.json();
    let totalTris = 0;
    for (const [name, info] of Object.entries(cadManifest.parts)) {
      const objResp = await fetch("/cad_assets/" + info.mesh);
      const objText = await objResp.text();
      const mesh = parseObjToMesh(objText);
      const posBuf = gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER, posBuf);
      gl.bufferData(gl.ARRAY_BUFFER, mesh.positions, gl.STATIC_DRAW);
      const normBuf = gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER, normBuf);
      gl.bufferData(gl.ARRAY_BUFFER, mesh.normals, gl.STATIC_DRAW);
      gpuMeshes[name] = {
        posBuf,
        normBuf,
        count: mesh.count,
        color: hexToRgb(info.color),
      };
      totalTris += Math.floor(mesh.count / 3);
    }
    document.getElementById("mesh-status").textContent =
      `7 OBJ assemblies (${totalTris} tris, watertight)`;
  }

  function updatePanelTexture(heatmap) {
    if (!heatmap || !texCtx || !soilingCtx || !gl) return;
    const { nx, ny, dust, stubborn, water, visited } = heatmap;
    const isRealImg = selectedPanelStyle.startsWith("img:");
    if (soilingCanvas.width !== nx || soilingCanvas.height !== ny) {
      soilingCanvas.width = nx;
      soilingCanvas.height = ny;
    }
    const img = soilingCtx.createImageData(nx, ny);
    for (let ix = 0; ix < nx; ix++) {
      for (let iy = 0; iy < ny; iy++) {
        const d = dust[ix][iy];
        const s = stubborn[ix][iy];
        const w = water[ix][iy];
        // Composite transparent soiling/water layer over the realistic PV base
        let r = 0, g = 0, b = 0, a = 0;
        const wa = Math.min(0.45, w * 0.55);
        if (wa > 0.01) {
          r = 56; g = 189; b = 248; a = wa;
        }
        if (!isRealImg) {
          const da = Math.min(0.88, d * 0.85);
          if (da > 0.01) {
            const outA = da + a * (1 - da);
            r = (194 * da + r * a * (1 - da)) / outA;
            g = (174 * da + g * a * (1 - da)) / outA;
            b = (138 * da + b * a * (1 - da)) / outA;
            a = outA;
          }
          const sa = Math.min(0.95, s * 0.95);
          if (sa > 0.01) {
            const outA = sa + a * (1 - sa);
            r = (128 * sa + r * a * (1 - sa)) / outA;
            g = (84 * sa + g * a * (1 - sa)) / outA;
            b = (42 * sa + b * a * (1 - sa)) / outA;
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
    soilingCtx.putImageData(img, 0, 0);

    const base = buildPanelBaseCanvas(selectedPanelStyle);
    texCtx.clearRect(0, 0, texCanvas.width, texCanvas.height);
    texCtx.drawImage(base, 0, 0, texCanvas.width, texCanvas.height);
    if (isRealImg && visited) {
      // Wipe cleaned columns to the panel's own clean counterpart as the roller sweeps
      const cleanBase = panelBaseCache[selectedPanelStyle + ":clean"] || buildPanelBaseCanvas("mono");
      const colW = texCanvas.width / nx;
      texCtx.save();
      texCtx.globalAlpha = 1.0;
      for (let ix = 0; ix < nx; ix++) {
        let anyVisited = false;
        for (let iy = 0; iy < ny; iy++) {
          if (visited[ix] && visited[ix][iy]) { anyVisited = true; break; }
        }
        if (anyVisited) {
          const sx = ix * colW;
          texCtx.drawImage(cleanBase, sx, 0, colW + 1, cleanBase.height, sx, 0, colW + 1, texCanvas.height);
        }
      }
      texCtx.restore();
    }
    texCtx.imageSmoothingEnabled = true;
    texCtx.drawImage(soilingCanvas, 0, 0, texCanvas.width, texCanvas.height);

    gl.bindTexture(gl.TEXTURE_2D, panelTex);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, texCanvas);
  }

  function renderFrame() {
    if (gl && cadManifest && Object.keys(gpuMeshes).length > 0) {
      gl.viewport(0, 0, canvas.width, canvas.height);
      gl.clearColor(0.03, 0.05, 0.08, 1.0);
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      gl.enable(gl.DEPTH_TEST);

      const ex = camera.target[0] + camera.distance * Math.cos(camera.elevation) * Math.cos(camera.azimuth);
      const ey = camera.target[1] + camera.distance * Math.cos(camera.elevation) * Math.sin(camera.azimuth);
      const ez = camera.target[2] + camera.distance * Math.sin(camera.elevation);
      const view = Mat4.lookAt([ex, ey, ez], camera.target, [0, 0, 1]);
      const proj = Mat4.perspective(45 * Math.PI / 180, canvas.width / canvas.height, 0.05, 20.0);
      const vp = Mat4.multiply(proj, view);

      const phys = latestState ? latestState.physics : { x_mm: 0, head_pivot_deg: 0, roller_angle_rad: 0, shaft_angle_rad: 0 };
      const xM = (phys.x_mm || 0) * 0.001;
      const headRad = (phys.head_pivot_deg || 0) * Math.PI / 180;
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

      gl.useProgram(meshProgram);
      const aPos = gl.getAttribLocation(meshProgram, "aPos");
      const aNorm = gl.getAttribLocation(meshProgram, "aNorm");
      const uMVP = gl.getUniformLocation(meshProgram, "uMVP");
      const uModel = gl.getUniformLocation(meshProgram, "uModel");
      const uColor = gl.getUniformLocation(meshProgram, "uColor");

      gl.enableVertexAttribArray(aPos);
      gl.enableVertexAttribArray(aNorm);

      for (const [name, mesh] of Object.entries(gpuMeshes)) {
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

      // Draw live textured PV glass soiling overlay
      gl.useProgram(sprayProgram);
      const taPos = gl.getAttribLocation(sprayProgram, "aPos");
      const taUV = gl.getAttribLocation(sprayProgram, "aUV");
      gl.enableVertexAttribArray(taPos);
      gl.enableVertexAttribArray(taUV);
      gl.bindBuffer(gl.ARRAY_BUFFER, quadBuffers.pos);
      gl.vertexAttribPointer(taPos, 3, gl.FLOAT, false, 0, 0);
      gl.bindBuffer(gl.ARRAY_BUFFER, quadBuffers.uv);
      gl.vertexAttribPointer(taUV, 2, gl.FLOAT, false, 0, 0);
      gl.uniformMatrix4fv(gl.getUniformLocation(sprayProgram, "uMVP"), false, vp);
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, panelTex);
      gl.uniform1i(gl.getUniformLocation(sprayProgram, "uTex"), 0);
      gl.drawArrays(gl.TRIANGLES, 0, 6);
    }
    requestAnimationFrame(renderFrame);
  }

  // Orbit mouse interaction
  let dragging = false, lastMX = 0, lastMY = 0;
  canvas.addEventListener("mousedown", (e) => { dragging = true; lastMX = e.clientX; lastMY = e.clientY; });
  window.addEventListener("mouseup", () => { dragging = false; });
  window.addEventListener("mousemove", (e) => {
    if (!dragging) return;
    const dx = e.clientX - lastMX, dy = e.clientY - lastMY;
    lastMX = e.clientX; lastMY = e.clientY;
    camera.azimuth -= dx * 0.008;
    camera.elevation = Math.max(0.05, Math.min(1.52, camera.elevation + dy * 0.008));
  });
  canvas.addEventListener("wheel", (e) => {
    e.preventDefault();
    camera.distance = Math.max(0.7, Math.min(5.0, camera.distance + e.deltaY * 0.002));
  }, { passive: false });

  document.querySelectorAll("[data-view]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const v = btn.getAttribute("data-view");
      if (v === "iso") { camera.azimuth = -0.78; camera.elevation = 0.58; camera.distance = 2.35; camera.target = [0.80, 0.0, 0.15]; }
      if (v === "top") { camera.azimuth = -1.57; camera.elevation = 1.50; camera.distance = 2.15; camera.target = [0.75, 0.0, 0.0]; }
      if (v === "side") { camera.azimuth = -1.57; camera.elevation = 0.12; camera.distance = 2.10; camera.target = [0.75, 0.0, 0.15]; }
      if (v === "head") {
        const xm = latestState ? (latestState.physics.x_mm * 0.001 + 0.15) : 0.4;
        camera.azimuth = -0.65; camera.elevation = 0.35; camera.distance = 0.95; camera.target = [xm, 0.0, 0.05];
      }
    });
  });

  // ---------------------------------------------------------------------------
  // Vision Detection Overlay
  // ---------------------------------------------------------------------------
  function drawVisionOverlay(vision) {
    const ov = document.getElementById("vision-overlay");
    const ctx = ov.getContext("2d");
    ctx.clearRect(0, 0, ov.width, ov.height);
    if (!vision) return;

    // FOV = 1428.7 x 822.5 mm centered at X=750, Y=0. Panel X=[150..1350], Y=[-315..+315]
    const xMin = 750 - 1428.7 / 2, xSpan = 1428.7;
    const yMin = -822.546 / 2, ySpan = 822.546;
    const pxX = (xMm) => ((150 + xMm - xMin) / xSpan) * ov.width;
    const pxY = (yMm) => ((-315 + yMm - yMin) / ySpan) * ov.height;

    // Draw Zone A/B/C divider lines
    ctx.strokeStyle = "rgba(56, 189, 248, 0.45)";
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

    // Draw AI detections
    for (const d of vision.detections || []) {
      if (Array.isArray(d.bbox_px) && d.bbox_px.length === 4 && (d.bbox_px[2] > d.bbox_px[0])) {
        const fw = (Array.isArray(d.frame_size) && d.frame_size[0] > 0) ? d.frame_size[0] : 640;
        const fh = (Array.isArray(d.frame_size) && d.frame_size[1] > 0) ? d.frame_size[1] : 368;
        const x0 = (d.bbox_px[0] / fw) * ov.width;
        const y0 = (d.bbox_px[1] / fh) * ov.height;
        const bw = Math.max(12, ((d.bbox_px[2] - d.bbox_px[0]) / fw) * ov.width);
        const bh = Math.max(12, ((d.bbox_px[3] - d.bbox_px[1]) / fh) * ov.height);
        const isDirt = (d.class === "dirt");
        ctx.strokeStyle = isDirt ? "#38bdf8" : "#f59e0b";
        ctx.lineWidth = 2;
        ctx.strokeRect(x0, y0, bw, bh);
        ctx.fillStyle = isDirt ? "rgba(56, 189, 248, 0.95)" : "rgba(245, 158, 11, 0.95)";
        ctx.font = "bold 11px sans-serif";
        const lbl = `${d.class || "debris"} ${(d.confidence * 100).toFixed(0)}% (N${d.target_nozzle_id ?? 0})`;
        ctx.fillText(lbl, x0 + 2, Math.max(13, y0 - 4));
      } else {
        const x0 = pxX(d.x0_mm), y0 = pxY(d.y0_mm);
        const x1 = pxX(d.x1_mm), y1 = pxY(d.y1_mm);
        ctx.strokeStyle = "#f59e0b";
        ctx.lineWidth = 2;
        ctx.strokeRect(x0 - 3, y0 - 3, Math.max(12, x1 - x0 + 6), Math.max(12, y1 - y0 + 6));
        ctx.fillStyle = "rgba(245, 158, 11, 0.9)";
        ctx.font = "11px sans-serif";
        ctx.fillText(`Z${d.zone} bio ${(d.confidence * 100).toFixed(0)}%`, x0, Math.max(12, y0 - 5));
      }
    }
  }

  // ---------------------------------------------------------------------------
  // API Control & Live Polling Loop
  // ---------------------------------------------------------------------------
  async function postJson(url, body) {
    const r = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body || {}),
    });
    return r.json();
  }

  async function initScenarios() {
    const resp = await fetch("/api/scenarios");
    const data = await resp.json();
    const sel = document.getElementById("scenario-select");
    sel.innerHTML = "";
    for (const s of data.scenarios) {
      const opt = document.createElement("option");
      opt.value = s.id;
      opt.textContent = `${s.id} — ${s.name}`;
      if (s.id === "SCN-A03") opt.selected = true;
      sel.appendChild(opt);
    }
  }

  document.getElementById("btn-load").addEventListener("click", () => {
    postJson("/api/control/load_scenario", { scenario_id: document.getElementById("scenario-select").value });
  });
  document.getElementById("btn-start").addEventListener("click", () => postJson("/api/control/start"));
  document.getElementById("btn-pause").addEventListener("click", () => postJson("/api/control/pause"));
  document.getElementById("btn-reset").addEventListener("click", () => postJson("/api/control/reset"));
  document.getElementById("btn-estop").addEventListener("click", () => postJson("/api/control/estop"));
  const panelStyleSel = document.getElementById("panel-style");
  if (panelStyleSel) {
    panelStyleSel.addEventListener("change", (e) => {
      selectedPanelStyle = e.target.value;
      if (latestState?.heatmap) updatePanelTexture(latestState.heatmap);
      postJson("/api/control/panel_image", { style: selectedPanelStyle });
    });
  }
  const speedSel = document.getElementById("speed-select");
  if (speedSel) {
    speedSel.addEventListener("change", (e) => {
      postJson("/api/control/speed", { multiplier: parseFloat(e.target.value) });
    });
  }
  document.querySelectorAll(".btn-fault").forEach((btn) => {
    btn.addEventListener("click", () => postJson("/api/control/inject_fault", { fault: btn.getAttribute("data-fault") }));
  });

  const SAFETY_FRESH_MS = 500;
  const stopStates = new Set(["EMERGENCY_STOP_PENDING", "EMERGENCY_STOP", "COMPLETING", "COMPLETED"]);
  const confirmedStopLabel = "outputs off confirmed by serial";
  let acceptedSnapshot;
  let lastSnapshotTime = -1;
  let lastSerialTime = -1;
  let stopObservation;
  let settlingObservation;
  let safetyExpiry;
  let safetyFsm;
  let safetyFaultCode = null;
  let safetyFaultReason = null;
  let pollingState = false;
  let pollingCamera = false;
  let lastCameraObjectUrl = null;
  let pollingFleet = false;

  function renderSafety() {
    clearTimeout(safetyExpiry);
    const now = performance.now();
    const freshLabel = observation => !observation ? "unknown" :
      now >= observation.expires ? "stale" : observation.label;
    const stopLabel = freshLabel(stopObservation);
    const faultSuffix = (safetyFsm && safetyFsm.toUpperCase() === "ERROR" && safetyFaultReason)
      ? ` · Fault: ${safetyFaultReason} (Reset to re-home)`
      : "";
    document.getElementById("hud-stop").textContent =
      `Stop: ${stopLabel} · Model settling: ${freshLabel(settlingObservation)}${faultSuffix}`;

    if (safetyFsm) {
      const fsmEl = document.getElementById("val-fsm");
      const normFsm = safetyFsm.toUpperCase();
      let current = safetyFsm;
      if (stopStates.has(safetyFsm) && (stopLabel === "stale" || stopLabel === "unknown")) {
        current = stopLabel.toUpperCase();
      } else if ((safetyFsm === "EMERGENCY_STOP" || safetyFsm === "COMPLETED") && stopLabel !== confirmedStopLabel) {
        current = "UNCONFIRMED";
      } else if (normFsm === "ERROR") {
        if (safetyFaultCode === "ESTOP_TRIGGERED") {
          current = "E-STOPPED";
        } else if (safetyFaultCode) {
          current = `ERROR (${safetyFaultCode})`;
        } else {
          current = "ERROR";
        }
      }
      const normCurrent = current.toUpperCase();
      fsmEl.textContent = current;
      const isErr = normCurrent === "E-STOPPED" || normCurrent.startsWith("ERROR") ||
        normCurrent === "HARDWARE_FAULT" || normCurrent.startsWith("EMERGENCY_STOP");
      fsmEl.className = "v tag " + (isErr ? "err" : normCurrent === "COMPLETED" ? "ok" : "");
    }

    const deadlines = [stopObservation, settlingObservation]
      .map(observation => observation?.expires).filter(expires => expires > now);
    if (deadlines.length) safetyExpiry = setTimeout(renderSafety, Math.ceil(Math.min(...deadlines) - now));
  }

  function validWireId(value) {
    return typeof value === "string" && /^(0|[1-9]\d{0,19})$/.test(value) && BigInt(value) <= 0xffffffffffffffffn;
  }

  function observeSafety(st, requestedAt) {
    const snapshot = st?.safety_snapshot;
    // A page cannot order snapshots from different server lifetimes. It stays
    // pinned to its first valid publisher until the page is reloaded.
    if (typeof snapshot?.publisher !== "string" || !/^[0-9a-f]{32}$/.test(snapshot.publisher) ||
        !Number.isSafeInteger(snapshot.revision) || snapshot.revision < 1 ||
        !Number.isSafeInteger(snapshot.world) || snapshot.world < 1 ||
        !validWireId(snapshot.boot_id) || snapshot.boot_id === "0" || !validWireId(snapshot.session_id) ||
        !Number.isFinite(st.sim_time_s) || st.sim_time_s < 0 || typeof st.fsm_state !== "string" ||
        (acceptedSnapshot && snapshot.publisher !== acceptedSnapshot.publisher)) {
      stopObservation = settlingObservation = undefined;
      renderSafety();
      return false;
    }
    if (acceptedSnapshot && (snapshot.revision <= acceptedSnapshot.revision || snapshot.world < acceptedSnapshot.world ||
        (snapshot.world === acceptedSnapshot.world && st.sim_time_s < lastSnapshotTime))) return false;

    if (!acceptedSnapshot || snapshot.world !== acceptedSnapshot.world ||
        snapshot.boot_id !== acceptedSnapshot.boot_id || snapshot.session_id !== acceptedSnapshot.session_id) {
      lastSnapshotTime = lastSerialTime = -1;
      stopObservation = settlingObservation = undefined;
    }
    acceptedSnapshot = snapshot;
    // A successful fetch can contain the same or an older plant sample.
    if (st.sim_time_s === lastSnapshotTime) return true;
    lastSnapshotTime = st.sim_time_s;
    safetyFsm = st.fsm_state;
    safetyFaultCode = st.fault_code || null;
    safetyFaultReason = st.fault_reason || null;

    // Budget from request start so delayed HTTP bodies cannot make old data look new.
    const expires = requestedAt + SAFETY_FRESH_MS;
    const settling = st.settling;
    settlingObservation = snapshot.session_id !== "0" && settling?.source === "simulated_plant_truth" &&
      typeof settling.physical_settled === "boolean" &&
      (!settling.physical_settled || (Number.isFinite(settling.quiet_for_ms) && settling.quiet_for_ms >= 100))
      ? {label: settling.physical_settled ? "quiet for 100 ms (synthetic)" : "not yet established (synthetic)", expires}
      : undefined;

    const stop = st.stop_status;
    if (stop?.requested === true && stop.outputs_confirmed === true &&
        stop.confirmation === "OUTPUTS_OFF_CONFIRMED" && stop.source === "validated_serial_status" &&
        snapshot.session_id !== "0" && stop.observation_identity?.boot_id === snapshot.boot_id &&
        stop.observation_identity?.session_id === snapshot.session_id &&
        Number.isSafeInteger(stop.observed_at_ms) && stop.observed_at_ms >= 0 &&
        Number.isFinite(stop.observation_age_ms) && stop.observation_age_ms >= 0) {
      const serialExpires = expires - stop.observation_age_ms;
      if (stop.observed_at_ms > lastSerialTime) {
        lastSerialTime = stop.observed_at_ms;
        stopObservation = {label: confirmedStopLabel, expires: serialExpires};
      } else if (stop.observed_at_ms === lastSerialTime && stopObservation?.label === confirmedStopLabel) {
        stopObservation.expires = Math.min(stopObservation.expires, serialExpires);
      } else if (stop.observed_at_ms < lastSerialTime) {
        stopObservation = undefined;
      }
    } else if (typeof stop?.requested === "boolean" && stop.outputs_confirmed === false &&
        stop.confirmation === (stop.requested ? "REQUESTED" : "NOT_REQUESTED")) {
      stopObservation = {label: stop.requested ? "requested / UNCONFIRMED" : "not requested", expires};
    } else {
      stopObservation = undefined;
    }
    renderSafety();
    return true;
  }

  async function pollState() {
    if (pollingState) return;
    pollingState = true;
    const requestedAt = performance.now();
    try {
      const sResp = await fetch("/api/state", {
        cache: "no-store",
        headers: {"X-Include-Camera": "0"},
        signal: AbortSignal.timeout(SAFETY_FRESH_MS),
      });
      if (!sResp.ok) return;
      const st = await sResp.json();
      if (performance.now() - requestedAt >= SAFETY_FRESH_MS) return;
      if (!observeSafety(st, requestedAt)) return;
      latestState = st;

      updatePanelTexture(st.heatmap);

      const setText = (id, value) => {
        const el = document.getElementById(id);
        if (el) el.textContent = value;
      };

      setText("val-scenario", st.scenario_id);
      setText("val-pico", st.pico_state);
      setText("val-time", `${st.sim_time_s.toFixed(1)} s${st.world_paused ? " (world paused)" : ""}`);
      setText("val-x", `${st.physics.x_mm.toFixed(1)} mm`);
      setText("val-clean", `${st.environment.cleanliness_pct.toFixed(1)}%`);
      setText("val-pr", st.environment.performance_ratio.toFixed(3));
      setText("val-water", `${st.hardware.reservoir_mL.toFixed(1)} mL`);
      setText("val-mqtt", `${st.mqtt_published} / ${st.db_records}`);

      const wm = st.cmd_wet_mask || 0;
      setText("hud-zones", `Zones: A[${wm & 1 ? "ON" : "OFF"}] B[${wm & 2 ? "ON" : "OFF"}] C[${wm & 4 ? "ON" : "OFF"}]`);

      if (st.camera_b64) {
        const camImg = document.getElementById("camera-img");
        if (camImg) camImg.src = st.camera_b64;
      }
      if (st.vision) {
        drawVisionOverlay(st.vision);
        setText("val-vision-action", st.vision.recommended_action);
        setText("v-dust", st.vision.estimated_dust_level.toFixed(2));
        setText("v-glare", `${(st.vision.glare_fraction * 100).toFixed(1)}%`);
        setText("v-mask", "0b" + st.vision.wet_zone_mask.toString(2).padStart(3, "0"));
        setText("v-lat", `${st.vision.inference_latency_ms.toFixed(1)} ms`);
        setText("v-lens", st.vision.lens_occlusion_suspected ? "OCCLUDED" : "OK");
      }

      setText("m-cov", `${st.environment.coverage_pct.toFixed(1)}%`);
      setText("m-dust-rem", `${st.environment.dust_removed_pct.toFixed(1)}%`);
      setText("m-stub-rem", `${st.environment.stubborn_removed_pct.toFixed(1)}%`);
      setText("m-water-used", `${st.environment.water_delivered_mL.toFixed(1)} mL`);

      const p = st.physics, h = st.hardware;
      setText("t-vel", `${p.v_mm_s.toFixed(1)} mm/s`);
      setText("t-torque", `${p.stepper_torque_Nm.toFixed(3)} Nm`);
      setText("t-belt", `${p.belt_tight_N.toFixed(1)} / ${p.belt_slack_N.toFixed(1)} N`);
      setText("t-skew", `${p.yaw_skew_deg.toFixed(3)}°`);
      setText("t-rpm", `${p.roller_rpm.toFixed(0)} rpm`);
      setText("t-contact", `${p.normal_contact_N.toFixed(2)} N`);

      setText("t-batt", `${(h.battery_protected_mV / 1000).toFixed(2)} V`);
      setText("t-batt-i", `${h.battery_mA} mA`);
      setText("t-12act", `${h.rail12act_mV} mV`);
      setText("t-k1", `${h.k1_energized ? "CLOSED" : "OPEN"} / ${h.chain_ok ? "OK" : "TRIP"}`);
      setText("t-wd", h.wd_health ? "HEALTHY" : "RESET TRIP");
      setText("t-home", `${h.home_left ? 1 : 0} / ${h.home_right ? 1 : 0}`);

      setText("t-boot", `${st.boot_id} / ${st.session_id ? "BOUND" : "0"}`);
      setText("t-seq", `${st.seq}`);
      setText("t-lease", `${st.lease_remaining_ms} ms`);
      setText("t-flow", h.pump_flows_mL_s.map((v) => v.toFixed(2)).join(" / ") + " mL/s");
      setText("t-leak", `${h.leak_adc_raw} (${h.leak_detected ? "LEAK!" : "DRY"})`);
      setText("t-cache", `${st.offline_cached} msgs`);

      const fEl = document.getElementById("val-faults");
      if (fEl) {
        if (st.latched_faults && st.latched_faults.length > 0) {
          fEl.textContent = "FAULTS: " + st.latched_faults.join(", ");
          fEl.className = "fault-pill active";
        } else {
          fEl.textContent = "FAULTS: NONE";
          fEl.className = "fault-pill";
        }
      }

    } catch (_) {
      // The safety timer expires the previous observations even if polling fails.
    } finally {
      pollingState = false;
    }
  }

  async function pollFleet() {
    const tbody = document.getElementById("fleet-tbody");
    if (!tbody || pollingFleet) return;
    pollingFleet = true;
    try {
      const response = await fetch("/api/fleet", {signal: AbortSignal.timeout(SAFETY_FRESH_MS)});
      if (!response.ok) return;
      const fl = await response.json();
      const summaryEl = document.getElementById("val-fleet-summary");
      if (summaryEl) {
        summaryEl.textContent = `${fl.online_units}/${fl.total_units} Online · Avg PR ${fl.avg_pr.toFixed(3)}`;
      }
      tbody.innerHTML = fl.units.map((u) => `
        <tr>
          <td><strong>${u.uid}</strong></td>
          <td>${u.site}</td>
          <td>${u.state}</td>
          <td>${u.pr.toFixed(3)}</td>
          <td>${u.battery_V.toFixed(2)}V</td>
          <td>${u.water_mL} mL</td>
        </tr>`).join("");

      const jobsDiv = document.getElementById("jobs-list");
      if (fl.jobs && fl.jobs.length > 0) {
        jobsDiv.innerHTML = fl.jobs.map((j) =>
          `<div>#${j.id} [${j.device_uid}] ${j.scenario_id} → <strong>${j.status}</strong> | Clean: ${j.cleanliness_pct.toFixed(1)}% | Water: ${j.water_used_mL.toFixed(1)} mL | PR: ${j.performance_ratio.toFixed(3)}</div>`
        ).join("");
      }
    } catch (_) {
      // Fleet failures do not affect stop observations.
    } finally {
      pollingFleet = false;
    }
  }

  async function pollCamera() {
    const camImg = document.getElementById("camera-img");
    if (!camImg || pollingCamera || typeof URL === "undefined" || !URL.createObjectURL) return;
    pollingCamera = true;
    try {
      const resp = await fetch("/api/camera", {cache: "no-store", signal: AbortSignal.timeout(1000)});
      if (resp.status !== 200) return;
      const blob = await resp.blob();
      const nextUrl = URL.createObjectURL(blob);
      camImg.src = nextUrl;
      if (lastCameraObjectUrl) URL.revokeObjectURL(lastCameraObjectUrl);
      lastCameraObjectUrl = nextUrl;
    } catch (_) {
      // Camera poll errors do not affect safety state.
    } finally {
      pollingCamera = false;
    }
  }

  initWebGL();
  initScenarios();
  loadCadMeshes();
  renderFrame();
  document.addEventListener("visibilitychange", renderSafety);
  setInterval(() => {
    pollState();
    pollFleet();
    pollCamera();
  }, 160);
})();
