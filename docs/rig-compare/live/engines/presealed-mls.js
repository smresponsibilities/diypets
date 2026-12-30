// Pre-Sealed Two-Layer Geodesic MLS
// Focused Rig Lab candidate: native-grid run-length scale detection, a torso/limb
// depth split with an IMP-2 palette-safe majority-sealed torso backing, and
// independent Geodesic MLS deformation composited back-to-front.
// Loaded only as an extension for the live Rig Lab main adapter; historical
// engine snapshots remain untouched.

function presealedGcd(a, b) {
  while (b) {
    const t = a % b;
    a = b;
    b = t;
  }
  return a;
}

// Run-length native pixel block detector. Inspects opaque same-colour runs before
// extraction/flood-fill and only accepts a scale whose k x k tiles are flat.
function detectNativeGridScaleRuns(rgba, w, h, bbOpt) {
  const bb = bbOpt || findBbox(rgba, w, h);
  if (bb.bw < 8 || bb.bh < 8) return 1;
  const maxK = Math.min(8, Math.floor(Math.min(bb.bw, bb.bh) / 8));
  let g = 0;
  const take = (len) => {
    if (len > 0) g = g ? presealedGcd(g, len) : len;
  };
  for (let y = bb.minY; y <= bb.maxY; y++) {
    let run = 0, pr = -1, pg = -1, pb = -1;
    for (let x = bb.minX; x <= bb.maxX + 1; x++) {
      const p = (y * w + x) * 4;
      const op = x <= bb.maxX && rgba[p + 3] > 0;
      if (op) {
        const r = rgba[p], gg = rgba[p + 1], b = rgba[p + 2];
        if (run > 0 && r === pr && gg === pg && b === pb) run++;
        else {
          if (run > 0) take(run);
          run = 1; pr = r; pg = gg; pb = b;
        }
      } else {
        if (run > 0) { take(run); run = 0; }
      }
    }
  }
  for (let x = bb.minX; x <= bb.maxX; x++) {
    let run = 0, pr = -1, pg = -1, pb = -1;
    for (let y = bb.minY; y <= bb.maxY + 1; y++) {
      const p = (y * w + x) * 4;
      const op = y <= bb.maxY && rgba[p + 3] > 0;
      if (op) {
        const r = rgba[p], gg = rgba[p + 1], b = rgba[p + 2];
        if (run > 0 && r === pr && gg === pg && b === pb) run++;
        else {
          if (run > 0) take(run);
          run = 1; pr = r; pg = gg; pb = b;
        }
      } else {
        if (run > 0) { take(run); run = 0; }
      }
    }
  }
  if (g < 2) return 1;
  for (let k = Math.min(maxK, g); k >= 2; k--) {
    if (g % k !== 0) continue;
    let tiles = 0, flat = 0;
    const stepX = Math.max(1, Math.floor(bb.bw / (k * 28)));
    const stepY = Math.max(1, Math.floor(bb.bh / (k * 28)));
    for (let ty = 0; ty + k <= bb.bh; ty += k * stepY) {
      for (let tx = 0; tx + k <= bb.bw; tx += k * stepX) {
        const x0 = bb.minX + tx, y0 = bb.minY + ty;
        const p0 = (y0 * w + x0) * 4;
        const a0 = rgba[p0 + 3];
        if (a0 < 128) continue;
        tiles++;
        let isFlat = true;
        for (let dy = 0; dy < k && isFlat; dy++) {
          for (let dx = 0; dx < k; dx++) {
            const p = ((y0 + dy) * w + x0 + dx) * 4;
            if (
              Math.abs(rgba[p + 3] - a0) > 8 ||
              Math.abs(rgba[p] - rgba[p0]) > 2 ||
              Math.abs(rgba[p + 1] - rgba[p0 + 1]) > 2 ||
              Math.abs(rgba[p + 2] - rgba[p0 + 2]) > 2
            ) {
              isFlat = false;
              break;
            }
          }
        }
        if (isFlat) flat++;
      }
    }
    if (tiles >= 8 && flat / tiles >= 0.9) return k;
  }
  return 1;
}

function presealedPalette(grid) {
  const set = new Set(), arr = [];
  for (let i = 0; i < grid.length; i += 4) {
    if (grid[i + 3] === 0) continue;
    const c = (grid[i] << 16) | (grid[i + 1] << 8) | grid[i + 2];
    if (!set.has(c)) { set.add(c); arr.push(c); }
  }
  return { set, arr };
}

function presealedMajority(counts) {
  let best = -1, bestN = -1;
  for (const [c, n] of counts) {
    if (n > bestN || (n === bestN && (best < 0 || c < best))) { bestN = n; best = c; }
  }
  return best;
}

// Fill a target mask from already-opaque neighbours using existing palette colours only.
function presealedFillMaskFromOpaque(buf, w, h, mask, pal) {
  const n = w * h;
  let remaining = 0;
  for (let i = 0; i < n; i++) if (mask[i] && buf[i * 4 + 3] === 0) remaining++;
  let guard = 0;
  while (remaining > 0 && guard++ < Math.max(8, w + h) * 4) {
    const snap = new Uint8ClampedArray(buf);
    let changed = 0;
    for (let y = 0; y < h; y++) {
      for (let x = 0; x < w; x++) {
        const i = y * w + x;
        if (!mask[i] || snap[i * 4 + 3] > 0) continue;
        const counts = new Map();
        for (const [dx, dy] of [[-1, 0], [1, 0], [0, -1], [0, 1]]) {
          const nx = x + dx, ny = y + dy;
          if (nx < 0 || nx >= w || ny < 0 || ny >= h) continue;
          const p = (ny * w + nx) * 4;
          if (snap[p + 3] > 0) {
            const c = (snap[p] << 16) | (snap[p + 1] << 8) | snap[p + 2];
            counts.set(c, (counts.get(c) || 0) + 1);
          }
        }
        if (!counts.size) {
          for (let dy = -1; dy <= 1; dy++) {
            for (let dx = -1; dx <= 1; dx++) {
              if (!dx && !dy) continue;
              const nx = x + dx, ny = y + dy;
              if (nx < 0 || nx >= w || ny < 0 || ny >= h) continue;
              const p = (ny * w + nx) * 4;
              if (snap[p + 3] > 0) {
                const c = (snap[p] << 16) | (snap[p + 1] << 8) | snap[p + 2];
                counts.set(c, (counts.get(c) || 0) + 1);
              }
            }
          }
        }
        if (counts.size) {
          const best = presealedMajority(counts);
          buf[i * 4] = best >> 16;
          buf[i * 4 + 1] = (best >> 8) & 255;
          buf[i * 4 + 2] = best & 255;
          buf[i * 4 + 3] = 255;
          changed++;
          remaining--;
        }
      }
    }
    if (!changed) {
      let fallback = -1;
      for (let i = 0; i < n && fallback < 0; i++) {
        if (buf[i * 4 + 3] > 0) fallback = (buf[i * 4] << 16) | (buf[i * 4 + 1] << 8) | buf[i * 4 + 2];
      }
      if (fallback < 0) fallback = pal.arr.length ? pal.arr[0] : 0;
      for (let i = 0; i < n; i++) {
        if (mask[i] && buf[i * 4 + 3] === 0) {
          buf[i * 4] = fallback >> 16;
          buf[i * 4 + 1] = (fallback >> 8) & 255;
          buf[i * 4 + 2] = fallback & 255;
          buf[i * 4 + 3] = 255;
          remaining--;
        }
      }
    }
  }
}

function presealedInteriorHoleMask(buf, w, h) {
  const n = w * h;
  const ext = new Uint8Array(n);
  const q = new Int32Array(n);
  let head = 0, tail = 0;
  const push = (i) => {
    if (i >= 0 && i < n && !ext[i] && buf[i * 4 + 3] === 0) { ext[i] = 1; q[tail++] = i; }
  };
  for (let x = 0; x < w; x++) { push(x); push((h - 1) * w + x); }
  for (let y = 0; y < h; y++) { push(y * w); push(y * w + w - 1); }
  while (head < tail) {
    const i = q[head++], x = i % w, y = (i / w) | 0;
    if (x > 0) push(i - 1);
    if (x < w - 1) push(i + 1);
    if (y > 0) push(i - w);
    if (y < h - 1) push(i + w);
  }
  const mask = new Uint8Array(n);
  for (let i = 0; i < n; i++) if (buf[i * 4 + 3] === 0 && !ext[i]) mask[i] = 1;
  return mask;
}

function sealInteriorHolesPaletteSafe(buf, w, h, pal) {
  for (let pass = 0; pass < 3; pass++) {
    const mask = presealedInteriorHoleMask(buf, w, h);
    let any = false;
    for (let i = 0; i < w * h; i++) if (mask[i]) { any = true; break; }
    if (!any) return;
    presealedFillMaskFromOpaque(buf, w, h, mask, pal);
  }
}

function presealedSnapBuffer(buf, w, h, pal) {
  const cache = new Map();
  for (let i = 0; i < w * h; i++) {
    const p = i * 4;
    if (buf[p + 3] === 0) {
      buf[p] = 0; buf[p + 1] = 0; buf[p + 2] = 0; buf[p + 3] = 0;
      continue;
    }
    const c = (buf[p] << 16) | (buf[p + 1] << 8) | buf[p + 2];
    if (pal.set.has(c)) continue;
    let best = cache.get(c);
    if (best === undefined) {
      let bd = Infinity;
      best = pal.arr.length ? pal.arr[0] : 0;
      for (const k of pal.arr) {
        const d = ((c >> 16) - (k >> 16)) ** 2 + (((c >> 8) & 255) - ((k >> 8) & 255)) ** 2 + ((c & 255) - (k & 255)) ** 2;
        if (d < bd) { bd = d; best = k; }
      }
      cache.set(c, best);
    }
    buf[p] = best >> 16;
    buf[p + 1] = (best >> 8) & 255;
    buf[p + 2] = best & 255;
  }
}

function presealedGroundLock(out, rig, fx) {
  const w = rig.w, h = rig.h, bbox = rig.bbox, bodyType = rig.bodyType;
  const grounded = (fx === "walk" || fx === "run" || fx === "breathe" || fx === "wave" || fx === "sleep") &&
    (bodyType === "quadruped" || bodyType === "biped" || bodyType === "crawler");
  if (!grounded) return out;
  let cur = -1;
  for (let y = h - 1; y >= 0 && cur === -1; y--) {
    for (let x = 0; x < w; x++) {
      if (out[(y * w + x) * 4 + 3] > 0) { cur = y; break; }
    }
  }
  if (cur === -1 || cur === bbox.maxY) return out;
  const shift = bbox.maxY - cur;
  if (Math.abs(shift) > 28) return out;
  const aligned = new Uint8ClampedArray(w * h * 4);
  for (let y = 0; y < h; y++) {
    const ty = y + shift;
    if (ty < 0 || ty >= h) continue;
    for (let x = 0; x < w; x++) {
      const sp = (y * w + x) * 4, dp = (ty * w + x) * 4;
      aligned[dp] = out[sp]; aligned[dp + 1] = out[sp + 1];
      aligned[dp + 2] = out[sp + 2]; aligned[dp + 3] = out[sp + 3];
    }
  }
  return aligned;
}

function presealedMlsSplitLayers(rig) {
  if (rig._presealedMlsLayers) return rig._presealedMlsLayers;
  const { grid, w, h, pins, geo, bodyType } = rig;
  const n = w * h;
  const pal = presealedPalette(grid);
  const fgIds = new Set();
  if (bodyType === "quadruped") { fgIds.add("fl"); fgIds.add("br"); fgIds.add("head"); fgIds.add("tail"); }
  else if (bodyType === "biped") { fgIds.add("fl"); fgIds.add("br"); fgIds.add("l_hand"); fgIds.add("r_hand"); fgIds.add("head"); fgIds.add("tail"); }
  else if (bodyType === "bird") { fgIds.add("wing"); fgIds.add("fl"); fgIds.add("head"); fgIds.add("tail"); }
  else if (bodyType === "swimmer") { fgIds.add("head"); fgIds.add("tail"); }
  else if (bodyType === "blob") { fgIds.add("fl"); fgIds.add("br"); }
  const fgPins = pins.map((p) => fgIds.has(p.id));
  const limbMask = new Uint8Array(n);
  for (let i = 0; i < n; i++) {
    if (grid[i * 4 + 3] > 0 && fgPins[geo.domPin[i]]) limbMask[i] = 1;
  }
  const capAdd = new Uint8Array(n);
  for (let pi = 0; pi < pins.length; pi++) {
    if (!fgPins[pi]) continue;
    const roots = [];
    for (let y = 1; y < h - 1; y++) {
      for (let x = 1; x < w - 1; x++) {
        const i = y * w + x;
        if (!limbMask[i] || geo.domPin[i] !== pi) continue;
        let touchesBody = false;
        for (let dy = -1; dy <= 1 && !touchesBody; dy++) {
          for (let dx = -1; dx <= 1; dx++) {
            if (!dx && !dy) continue;
            const j = (y + dy) * w + (x + dx);
            if (grid[j * 4 + 3] > 0 && !limbMask[j]) { touchesBody = true; break; }
          }
        }
        if (touchesBody) roots.push(i);
      }
    }
    if (!roots.length) {
      let minY = h;
      for (let i = 0; i < n; i++) if (limbMask[i] && geo.domPin[i] === pi) minY = Math.min(minY, (i / w) | 0);
      for (let i = 0; i < n; i++) {
        if (limbMask[i] && geo.domPin[i] === pi && ((i / w) | 0) <= minY + 1) roots.push(i);
      }
    }
    for (const i of roots) {
      const x = i % w, y = (i / w) | 0;
      for (let dy = -1; dy <= 1; dy++) {
        for (let dx = -1; dx <= 1; dx++) {
          const xx = x + dx, yy = y + dy;
          if (xx < 0 || xx >= w || yy < 0 || yy >= h) continue;
          const j = yy * w + xx;
          if (grid[j * 4 + 3] > 0 && !limbMask[j] && !fgPins[geo.domPin[j]] && !capAdd[j]) capAdd[j] = 1;
        }
      }
    }
  }
  const limbMaskFinal = new Uint8Array(n);
  for (let i = 0; i < n; i++) limbMaskFinal[i] = limbMask[i] || capAdd[i] ? 1 : 0;
  const torso = new Uint8ClampedArray(n * 4);
  const limbs = new Uint8ClampedArray(n * 4);
  const torsoBaseOpaque = new Uint8Array(n);
  for (let i = 0; i < n; i++) {
    if (grid[i * 4 + 3] === 0) continue;
    const p = i * 4;
    if (limbMaskFinal[i]) {
      limbs[p] = grid[p]; limbs[p + 1] = grid[p + 1]; limbs[p + 2] = grid[p + 2]; limbs[p + 3] = 255;
    } else {
      torso[p] = grid[p]; torso[p + 1] = grid[p + 1]; torso[p + 2] = grid[p + 2]; torso[p + 3] = 255;
      torsoBaseOpaque[i] = 1;
    }
  }
  const backing = new Uint8Array(n);
  for (let i = 0; i < n; i++) if (capAdd[i]) backing[i] = 1;
  let frontier = [];
  for (let i = 0; i < n; i++) if (torsoBaseOpaque[i]) frontier.push(i);
  for (let step = 0; step < 2; step++) {
    const next = [];
    for (const i of frontier) {
      const x = i % w, y = (i / w) | 0;
      for (let dy = -1; dy <= 1; dy++) {
        for (let dx = -1; dx <= 1; dx++) {
          const xx = x + dx, yy = y + dy;
          if (xx < 0 || xx >= w || yy < 0 || yy >= h) continue;
          const j = yy * w + xx;
          if (limbMaskFinal[j] && !backing[j] && !torsoBaseOpaque[j]) { backing[j] = 1; next.push(j); }
        }
      }
    }
    frontier = next;
  }
  presealedFillMaskFromOpaque(torso, w, h, backing, pal);
  sealInteriorHolesPaletteSafe(torso, w, h, pal);
  const torsoMask = new Uint8Array(n);
  for (let i = 0; i < n; i++) if (torso[i * 4 + 3] > 0) torsoMask[i] = 1;
  const layer = {
    torso, limbs, torsoMask, limbMask: limbMaskFinal,
    blockScale: rig.blockScale || 1,
    fgPins, fgIds: pins.filter((_, i) => fgPins[i]).map((p) => p.id),
    palette: pal,
  };
  rig._presealedMlsLayers = layer;
  return layer;
}

function presealedMlsRasterLayer(out, w, h, layerBuf, srcPins, dstPins, weights, numPins, bbox, depth) {
  const step = 1;
  const y0 = Math.max(0, bbox.minY), y1 = Math.min(h - 1, bbox.maxY);
  const x0 = Math.max(0, bbox.minX), x1 = Math.min(w - 1, bbox.maxX);
  const vx = new Float32Array((w + 1) * (h + 1));
  const vy = new Float32Array((w + 1) * (h + 1));
  for (let y = y0; y <= y1 + step; y += step) {
    const cy = Math.min(h, y), sy = Math.min(h - 1, cy);
    for (let x = x0; x <= x1 + step; x += step) {
      const cx = Math.min(w, x), sx = Math.min(w - 1, cx);
      const cellIdx = sy * w + sx;
      const p = evalRigidMlsForward(cx, cy, srcPins, dstPins, weights, cellIdx * numPins);
      const vi = cy * (w + 1) + cx;
      vx[vi] = p.x;
      vy[vi] = p.y;
    }
  }
  const zBuf = new Int8Array(w * h).fill(-10);
  for (let y = y0; y <= y1; y += step) {
    const yNext = Math.min(h, y + step);
    for (let x = x0; x <= x1; x += step) {
      const xNext = Math.min(w, x + step);
      let has = false;
      for (let ty = y; ty < yNext && !has; ty++) {
        for (let tx = x; tx < xNext; tx++) {
          if (layerBuf[(ty * w + tx) * 4 + 3] > 0) { has = true; break; }
        }
      }
      if (!has) continue;
      const i00 = y * (w + 1) + x, i10 = y * (w + 1) + xNext;
      const i01 = yNext * (w + 1) + x, i11 = yNext * (w + 1) + xNext;
      rasterizeTriEpx(out, zBuf, w, h, layerBuf, w, h, 1, vx[i00], vy[i00], x, y, vx[i10], vy[i10], xNext, y, vx[i11], vy[i11], xNext, yNext, depth);
      rasterizeTriEpx(out, zBuf, w, h, layerBuf, w, h, 1, vx[i00], vy[i00], x, y, vx[i11], vy[i11], xNext, yNext, vx[i01], vy[i01], x, yNext, depth);
    }
  }
}

function renderPresealedMlsFrame(rig, fx, frameIdx, totalFrames, techOpt, ampScaleOpt) {
  const { grid, w, h, bbox, pins, geo } = rig;
  let ampScale = 1.0;
  if (typeof document !== "undefined") {
    const ampEl = document.getElementById("gif-amp");
    if (ampEl) ampScale = Math.max(0.3, Math.min(2.0, parseFloat(ampEl.value) || 1.0));
  }
  if (typeof ampScaleOpt === "number") ampScale = ampScaleOpt;
  const layers = presealedMlsSplitLayers(rig);
  const pal = layers.palette || presealedPalette(grid);
  const dstAnim = computeAnimatedPinsWithSpring(rig, fx, frameIdx, totalFrames, ampScale);
  const fgPins = layers.fgPins;
  const torsoIdx = [];
  for (let i = 0; i < pins.length; i++) if (!fgPins[i]) torsoIdx.push(i);
  const effectiveTorsoIdx = torsoIdx.length ? torsoIdx : pins.map((_, i) => i);
  const torsoSrcPins = effectiveTorsoIdx.map((i) => pins[i]);
  if (!rig._presealedTorsoGeo) {
    rig._presealedTorsoGeo = computeGeodesicSkinning(grid, w, h, torsoSrcPins);
  }
  const torsoGeo = rig._presealedTorsoGeo;
  const torsoDst = effectiveTorsoIdx.map((i) => {
    const p = pins[i], q = dstAnim[i];
    const dx = q.x - p.x, dy = q.y - p.y;
    const k = fx === "breathe" ? 0.8 : 0.5;
    return { id: p.id, x: p.x + dx * k, y: p.y + dy * k };
  });
  const torsoTargetByIndex = new Map();
  for (let k = 0; k < torsoIdx.length; k++) torsoTargetByIndex.set(torsoIdx[k], torsoDst[k]);
  const limbDst = pins.map((p, i) => {
    if (fgPins[i]) return { id: p.id, x: dstAnim[i].x, y: dstAnim[i].y };
    const t = torsoTargetByIndex.get(i);
    return t ? { id: p.id, x: t.x, y: t.y } : { id: p.id, x: p.x, y: p.y };
  });
  const torsoOut = new Uint8ClampedArray(w * h * 4);
  presealedMlsRasterLayer(torsoOut, w, h, layers.torso, torsoSrcPins, torsoDst, torsoGeo.weights, torsoGeo.numPins, bbox, 3);
  const limbOut = new Uint8ClampedArray(w * h * 4);
  presealedMlsRasterLayer(limbOut, w, h, layers.limbs, pins, limbDst, geo.weights, geo.numPins, bbox, 5);
  const out = new Uint8ClampedArray(w * h * 4);
  for (let i = 0; i < w * h; i++) {
    const p = i * 4;
    if (torsoOut[p + 3] > 0) {
      out[p] = torsoOut[p]; out[p + 1] = torsoOut[p + 1];
      out[p + 2] = torsoOut[p + 2]; out[p + 3] = 255;
    }
    if (limbOut[p + 3] > 0) {
      out[p] = limbOut[p]; out[p + 1] = limbOut[p + 1];
      out[p + 2] = limbOut[p + 2]; out[p + 3] = 255;
    }
  }
  let finalOut = alignAndSealOutput(out, rig, fx);
  finalOut = presealedGroundLock(finalOut, rig, fx);
  sealPinholesAndSpecks(finalOut, w, h);
  sealInteriorHolesPaletteSafe(finalOut, w, h, pal);
  presealedSnapBuffer(finalOut, w, h, pal);
  return finalOut;
}
