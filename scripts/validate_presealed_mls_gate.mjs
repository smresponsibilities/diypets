#!/usr/bin/env node
// Automated Rig Lab gate for the Pre-Sealed Two-Layer Geodesic MLS candidate.
// Runs against the 5 built-in mascots and the blank 4-limbed fixture (quadruped
// and biped pin layouts), compares IMP-3/IMP-5, checks anti-smear/silhouette
// guards and artifact scaling/timing, and writes the metric table.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const read = (p) => fs.readFileSync(path.join(ROOT, p), 'utf8');
const readBytes = (p) => new Uint8Array(fs.readFileSync(path.join(ROOT, p)));
const helperSrc = read('docs/rig-compare/tools/render-helper.txt');
const H = new Function(helperSrc.replace(
  'return {pngTile,pngEncode,decode,render,fixture,patch,enc64};',
  'return {pngTile,pngEncode,decode,render,fixture,patch,enc64,b64,metrics,paletteOf,snapPalette};'
))();

const mainSrc = read('docs/rig-compare/live/engines/56fb8981a672484c37db977561c0ab4ebea2423f.js');
const heritageSrc = read('docs/rig-compare/live/engines/dbb403dc4aecbede6d1918df0cbbb31ae81e4644.js');
const cleanerSrc = read('docs/rig-compare/live/engines/5a786e0bb474d0be071a3a7f4d90d865c5201f2e.js');
const extensionSrc = read('docs/rig-compare/live/engines/presealed-mls.js');

const exportLine = '\nif(typeof module!==\'undefined\'){module.exports.computeGeodesicSkinning=computeGeodesicSkinning;module.exports.computeAnimatedPins=computeAnimatedPins;if(typeof renderPresealedMlsFrame===\'function\')module.exports.renderPresealedMlsFrame=renderPresealedMlsFrame;if(typeof detectNativeGridScaleRuns===\'function\')module.exports.detectNativeGridScaleRuns=detectNativeGridScaleRuns;}';
const preSrc = (mainSrc
  .replace('const rawBlock = detectNativeBlockScale(rgba, w, h, bb);', 'const rawBlock = Math.max(detectNativeBlockScale(rgba, w, h, bb), detectNativeGridScaleRuns(rgba, w, h, bb));')
  .replace('return { grid, epx, w, h, nativeW, nativeH, isHiResNative,', 'return { grid, epx, w, h, nativeW, nativeH, blockScale, isHiResNative,')
  + '\n' + extensionSrc + exportLine);
const apiPre = H.patch(preSrc, 3, 24, null).api;
const apiImp3 = H.patch(mainSrc + exportLine, 3, 24, null).api;
const apiImp5 = H.patch(heritageSrc + exportLine, 4, 24, cleanerSrc).api;

function decodePngFile(rel) {
  return H.decode(readBytes(rel));
}
function tileFromXml(mascot) {
  return H.pngTile(read('docs/rig-compare/live/assets/' + mascot + '.xml'));
}
function neutralPockets(buf, w, h) {
  const n = w * h, seen = new Uint8Array(n), q = new Int32Array(n);
  let count = 0;
  for (let i = 0; i < n; i++) {
    if (seen[i]) continue;
    const p = i * 4;
    if (buf[p + 3] === 0) { seen[i] = 1; continue; }
    const r = buf[p], g = buf[p + 1], b = buf[p + 2];
    const lum = (r + g + b) / 3, sat = Math.max(r, g, b) - Math.min(r, g, b);
    if (!(sat <= 10 && lum >= 180 && lum <= 224 && b - r <= 6)) { seen[i] = 1; continue; }
    let head = 0, tail = 0, touch = false;
    seen[i] = 1; q[tail++] = i;
    while (head < tail) {
      const u = q[head++], x = u % w, y = (u / w) | 0;
      if (x === 0 || y === 0 || x === w - 1 || y === h - 1) touch = true;
      for (const v of [x > 0 ? u - 1 : -1, x < w - 1 ? u + 1 : -1, y > 0 ? u - w : -1, y < h - 1 ? u + w : -1]) {
        if (v < 0) continue;
        const vp = v * 4;
        if (buf[vp + 3] === 0) { touch = true; continue; }
        if (seen[v]) continue;
        const rr = buf[vp], gg = buf[vp + 1], bb = buf[vp + 2];
        const l = (rr + gg + bb) / 3, s = Math.max(rr, gg, bb) - Math.min(rr, gg, bb);
        if (s <= 10 && l >= 180 && l <= 224 && bb - rr <= 6) { seen[v] = 1; q[tail++] = v; }
      }
    }
    if (!touch && tail >= 10) count++;
  }
  return count;
}
function eyeOutlineMetrics(buf, w, h, srcGrid) {
  let darkBright = 0, darkBridge = 0;
  for (let y = 1; y < h - 1; y++) {
    for (let x = 1; x < w - 1; x++) {
      const i = y * w + x, p = i * 4;
      if (buf[p + 3] === 0) continue;
      const lum = buf[p] * 0.299 + buf[p + 1] * 0.587 + buf[p + 2] * 0.114;
      if (lum > 75) continue;
      const isBright = (j) => buf[j * 4 + 3] > 0 && (buf[j * 4] * 0.299 + buf[j * 4 + 1] * 0.587 + buf[j * 4 + 2] * 0.114) >= 140;
      let n = 0;
      for (const j of [i - 1, i + 1, i - w, i + w]) if (isBright(j)) n++;
      if (n) darkBright++;
      if (srcGrid[p + 3] === 0) {
        const L = isBright(i - 1), R = isBright(i + 1), U = isBright(i - w), D = isBright(i + w);
        if ((L && R) || (U && D)) darkBridge++;
      }
    }
  }
  return { darkBright, darkBridge };
}
function countInteriorHoles(buf, w, h) {
  const n = w * h, ext = new Uint8Array(n), q = new Int32Array(n);
  let head = 0, tail = 0;
  const push = (i) => { if (i >= 0 && i < n && !ext[i] && buf[i * 4 + 3] === 0) { ext[i] = 1; q[tail++] = i; } };
  for (let x = 0; x < w; x++) { push(x); push((h - 1) * w + x); }
  for (let y = 0; y < h; y++) { push(y * w); push(y * w + w - 1); }
  while (head < tail) {
    const i = q[head++], x = i % w, y = (i / w) | 0;
    if (x > 0) push(i - 1);
    if (x < w - 1) push(i + 1);
    if (y > 0) push(i - w);
    if (y < h - 1) push(i + w);
  }
  let holes = 0;
  for (let i = 0; i < n; i++) if (buf[i * 4 + 3] === 0 && !ext[i]) holes++;
  return holes;
}

const subjectPanels = {};
function evalSubject(api, method, raw, w, h, archetype, isPresealed) {
  const rig = api.buildAutoRig(raw, w, h, false, archetype);
  const palette = H.paletteOf(rig.grid);
  const res = { w: rig.w, h: rig.h, mode: rig.bodyType, blockScale: rig.blockScale || 1 };
  let sourceArea = 0;
  for (let i = 0; i < rig.grid.length; i += 4) if (rig.grid[i + 3] > 0) sourceArea++;
  const panels = isPresealed ? { source: rig.grid, torso: null, limbs: null, idle: null, walk: [], w: rig.w, h: rig.h, bbox: rig.bbox, pins: rig.pins.map((p) => ({ x: p.x, y: p.y, color: p.color })) } : null;
  let holes = 0, blank = 0, nonBin = 0, tRGB = 0, cornerBad = 0, repWalkRun = 0, maxAreaDev = 0;
  const neutralSrc = neutralPockets(rig.grid, rig.w, rig.h);
  const rawNovel = new Set(), snapNovel = new Set(), low = {};
  let eye = null;
  for (const action of ['walk', 'run', 'breathe']) {
    const frames = [], lows = [];
    for (let i = 0; i < 8; i++) {
      const a = new Uint8ClampedArray(isPresealed
        ? api.renderPresealedMlsFrame(rig, action, i, 8, 'presealed_mls')
        : api.renderRiggedFrame(rig, action, i, 8, 'geodesic_mls'));
      const mRaw = H.metrics(a, rig, palette);
      mRaw.newColors.forEach((c) => rawNovel.add(c));
      if (!mRaw.area) blank++;
      if (mRaw.holes) holes += mRaw.holes;
      if (sourceArea > 0) maxAreaDev = Math.max(maxAreaDev, Math.abs(mRaw.area - sourceArea) / sourceArea);
      for (let k = 0; k < a.length; k += 4) {
        const al = a[k + 3];
        if (al !== 0 && al !== 255) nonBin++;
        if (al === 0 && (a[k] || a[k + 1] || a[k + 2])) tRGB++;
      }
      for (const [cx, cy] of [[0, 0], [rig.w - 1, 0], [0, rig.h - 1], [rig.w - 1, rig.h - 1]]) {
        if (a[(cy * rig.w + cx) * 4 + 3] !== 0) cornerBad++;
      }
      if (action === 'walk' && i === 0) eye = eyeOutlineMetrics(a, rig.w, rig.h, rig.grid);
      frames.push(a);
      lows.push(mRaw.low);
    }
    low[action] = lows;
    const snapped = frames.map((a) => { const b = new Uint8ClampedArray(a); H.snapPalette(b, palette); return b; });
    for (const b of snapped) H.metrics(b, rig, palette).newColors.forEach((c) => snapNovel.add(c));
    if (panels) {
      if (action === 'breathe') panels.idle = new Uint8ClampedArray(snapped[0]);
      if (action === 'walk') panels.walk = snapped.slice(0, 4).map((a) => new Uint8ClampedArray(a));
    }
    if (action === 'walk' || action === 'run') {
      for (let i = 1; i < 8; i++) {
        let dup = false;
        for (let j = 0; j < i && !dup; j++) {
          let same = true;
          for (let k = 0; k < frames[i].length; k++) if (frames[i][k] !== frames[j][k]) { same = false; break; }
          if (same) dup = true;
        }
        if (dup) repWalkRun++;
      }
    }
  }
  const walk = low.walk, run = low.run, breathe = low.breathe;
  res.holes = holes;
  res.novel_rgb = rawNovel.size;
  res.novel_rgb_after_snap = snapNovel.size;
  res.blank_frames = blank;
  res.nonbinary_alpha_pixels = nonBin;
  res.transparent_rgb_errors = tRGB;
  res.corner_alpha_nonzero = cornerBad;
  res.trapped_neutral_pockets = neutralSrc;
  res.within_strip_repeated_frames = repWalkRun;
  res.run_jitter = Math.max(...run) - Math.min(...run);
  res.foot_baseline_delta_px = Math.max(...walk, ...breathe) - Math.min(...walk, ...breathe);
  res.dark_bridge_smudges = eye ? eye.darkBridge : -1;
  res.eye_outline_contrast_pairs = eye ? eye.darkBright : 0;
  res.area_deviation_max = Number(maxAreaDev.toFixed(6));
  res.torso_holes = 0;
  res.torso_bleed_outside_silhouette = 0;
  res.torso_bleed_outside_cut_region = 0;
  res.torso_sealed_pixels = 0;
  res.fgPins = '';
  if (isPresealed && rig._presealedMlsLayers) {
    const ly = rig._presealedMlsLayers;
    res.torso_holes = countInteriorHoles(ly.torso, rig.w, rig.h);
    let bleedSil = 0, bleedCut = 0, sealed = 0;
    const src = rig.grid, tor = ly.torso, lim = ly.limbMask;
    const n = rig.w * rig.h, srcExterior = new Uint8Array(n), q = new Int32Array(n);
    let head = 0, tail = 0;
    const push = (i) => { if (i >= 0 && i < n && !srcExterior[i] && src[i * 4 + 3] === 0) { srcExterior[i] = 1; q[tail++] = i; } };
    for (let x = 0; x < rig.w; x++) { push(x); push((rig.h - 1) * rig.w + x); }
    for (let y = 0; y < rig.h; y++) { push(y * rig.w); push(y * rig.w + rig.w - 1); }
    while (head < tail) {
      const i = q[head++], x = i % rig.w, y = (i / rig.w) | 0;
      if (x > 0) push(i - 1);
      if (x < rig.w - 1) push(i + 1);
      if (y > 0) push(i - rig.w);
      if (y < rig.h - 1) push(i + rig.w);
    }
    for (let i = 0; i < n; i++) {
      if (tor[i * 4 + 3] === 0) continue;
      const srcOpaque = src[i * 4 + 3] > 0;
      const inCut = lim[i] === 1;
      const exterior = srcExterior[i] === 1;
      const torsoBase = srcOpaque && !inCut;
      if (!torsoBase) {
        sealed++;
        // Interior source holes are inside the filled silhouette; exterior background is bleed.
        if (exterior) { bleedSil++; if (!inCut) bleedCut++; }
      }
    }
    res.torso_bleed_outside_silhouette = bleedSil;
    res.torso_bleed_outside_cut_region = bleedCut;
    res.torso_sealed_pixels = sealed;
    res.fgPins = ly.fgIds.join(',');
    if (panels) {
      panels.torso = new Uint8ClampedArray(ly.torso);
      panels.limbs = new Uint8ClampedArray(ly.limbs);
      res._panels = panels;
    }
  }
  res.rig = rig;
  return res;
}

const errors = [];
const subjects = [];
for (const nm of ['polar_bear', 'highland_cow', 'dog', 'goat', 'stegosaurus']) {
  const t = tileFromXml(nm);
  subjects.push({ name: nm, raw: t.raw, w: t.w, h: t.h, archetype: 'auto' });
}
const fixture = decodePngFile('docs/assets/test/blank_4limb.png');
subjects.push({ name: 'blank_4limb_quadruped', raw: fixture.out, w: fixture.w, h: fixture.h, archetype: 'quadruped', fixture: true });
subjects.push({ name: 'blank_4limb_biped', raw: fixture.out, w: fixture.w, h: fixture.h, archetype: 'biped', fixture: true });

const table = [];
const metricSubjectNames = ['blank_4limb_quadruped', 'polar_bear', 'highland_cow', 'dog', 'goat', 'stegosaurus'];
for (const s of subjects) {
  const pre = evalSubject(apiPre, 'Pre-Sealed Two-Layer Geodesic MLS', s.raw, s.w, s.h, s.archetype, true);
  if (pre._panels) subjectPanels[s.name] = pre._panels;
  const imp3 = evalSubject(apiImp3, 'IMP-3', s.raw, s.w, s.h, s.archetype, false);
  const imp5 = evalSubject(apiImp5, 'IMP-5', s.raw, s.w, s.h, s.archetype, false);
  if (s.fixture && pre.blockScale !== 4) errors.push(s.name + ' native block scale expected 4, got ' + pre.blockScale);
  for (const m of [pre, imp3, imp5]) {
    const row = {
      subject: s.name,
      method: m === pre ? 'Pre-Sealed Two-Layer Geodesic MLS' : m === imp3 ? 'IMP-3' : 'IMP-5',
      holes: m.holes,
      novel_rgb: m.novel_rgb,
      run_jitter: m.run_jitter,
      within_strip_repeated_frames: m.within_strip_repeated_frames,
      foot_baseline_delta_px: m.foot_baseline_delta_px,
      blank_frames: m.blank_frames,
      nonbinary_alpha_pixels: m.nonbinary_alpha_pixels,
      transparent_rgb_errors: m.transparent_rgb_errors,
      corner_alpha_nonzero: m.corner_alpha_nonzero,
      trapped_neutral_pockets: m.trapped_neutral_pockets,
      dark_bridge_smudges: m.dark_bridge_smudges,
      eye_outline_contrast_pairs: m.eye_outline_contrast_pairs,
      torso_holes: m.torso_holes,
      torso_bleed_outside_silhouette: m.torso_bleed_outside_silhouette,
      torso_bleed_outside_cut_region: m.torso_bleed_outside_cut_region,
      torso_sealed_pixels: m.torso_sealed_pixels,
      area_deviation_max: m.area_deviation_max,
      novel_rgb_after_snap: m.novel_rgb_after_snap,
      blockScale: m.blockScale,
      fgPins: m.fgPins,
    };
    table.push(row);
    if (m === pre) {
      const p = s.name + ': ';
      if (m.holes !== 0) errors.push(p + 'holes=' + m.holes);
      if (m.torso_holes !== 0) errors.push(p + 'torso_holes=' + m.torso_holes);
      if (m.torso_bleed_outside_silhouette !== 0) errors.push(p + 'torso_bleed_outside_silhouette=' + m.torso_bleed_outside_silhouette);
      if (m.torso_bleed_outside_cut_region !== 0) errors.push(p + 'torso_bleed_outside_cut_region=' + m.torso_bleed_outside_cut_region);
      if (m.area_deviation_max > 0.15) errors.push(p + 'area_deviation_max=' + m.area_deviation_max);
      if (m.novel_rgb !== 0) errors.push(p + 'novel_rgb=' + m.novel_rgb);
      if (m.blank_frames !== 0) errors.push(p + 'blank_frames=' + m.blank_frames);
      if (m.nonbinary_alpha_pixels !== 0) errors.push(p + 'nonbinary_alpha_pixels=' + m.nonbinary_alpha_pixels);
      if (m.transparent_rgb_errors !== 0) errors.push(p + 'transparent_rgb_errors=' + m.transparent_rgb_errors);
      if (m.within_strip_repeated_frames !== 0) errors.push(p + 'within_strip_repeated_frames=' + m.within_strip_repeated_frames);
      if (m.corner_alpha_nonzero !== 0) errors.push(p + 'corner_alpha_nonzero=' + m.corner_alpha_nonzero);
      if (m.trapped_neutral_pockets !== 0) errors.push(p + 'trapped_neutral_pockets=' + m.trapped_neutral_pockets);
      if (m.foot_baseline_delta_px > 2) errors.push(p + 'foot_baseline_delta_px=' + m.foot_baseline_delta_px);
      if (m.dark_bridge_smudges !== 0) errors.push(p + 'dark_bridge_smudges=' + m.dark_bridge_smudges);
      if (!(m.eye_outline_contrast_pairs > 0)) errors.push(p + 'eye_outline_contrast_pairs=' + m.eye_outline_contrast_pairs);
      if (m.run_jitter > 2) errors.push(p + 'run_jitter=' + m.run_jitter);
    }
  }
  if (s.name === 'blank_4limb_quadruped') {
    const rig = pre.rig;
    const before = new Uint8ClampedArray(apiPre.renderPresealedMlsFrame(rig, 'walk', 0, 8, 'presealed_mls'));
    const pin = rig.pins.find((p) => p.id === 'fl');
    const oldX = pin.x, oldY = pin.y;
    pin.x = oldX + 1.5; pin.y = oldY - 1;
    rig.geo = apiPre.computeGeodesicSkinning(rig.grid, rig.w, rig.h, rig.pins);
    delete rig._presealedMlsLayers; delete rig._presealedTorsoGeo;
    const moved = new Uint8ClampedArray(apiPre.renderPresealedMlsFrame(rig, 'walk', 0, 8, 'presealed_mls'));
    let changed = false;
    for (let i = 0; i < before.length; i++) if (before[i] !== moved[i]) { changed = true; break; }
    pin.x = oldX; pin.y = oldY;
    rig.geo = apiPre.computeGeodesicSkinning(rig.grid, rig.w, rig.h, rig.pins);
    delete rig._presealedMlsLayers; delete rig._presealedTorsoGeo;
    const restored = new Uint8ClampedArray(apiPre.renderPresealedMlsFrame(rig, 'walk', 0, 8, 'presealed_mls'));
    let identical = before.length === restored.length;
    for (let i = 0; i < before.length && identical; i++) if (before[i] !== restored[i]) identical = false;
    if (!changed) errors.push('blank_4limb_quadruped: moving fl pin did not change pixels');
    if (!identical) errors.push('blank_4limb_quadruped: restoring pin coordinates was not byte-identical');
  }
}

// Artifact checks: contact sheets must be 4x integer-scaled over the dark checkerboard;
// the GIF must be 4x-scaled walk frames at 140 ms/frame.
const CHECK_A = [23, 27, 34], CHECK_B = [32, 38, 50];
const checkerAt = (x, y) => ((Math.floor(x / 16) + Math.floor(y / 16)) & 1) ? CHECK_B : CHECK_A;
function verifySheet(rel, annotated, rows, pad, head, labelW, scale) {
  if (!fs.existsSync(path.join(ROOT, rel))) throw Error('missing artifact ' + rel);
  const d = decodePngFile(rel);
  const cellW = Math.max(...rows.map((r) => r.w)), cellH = Math.max(...rows.map((r) => r.h));
  const expectedW = labelW + 8 * (cellW * scale + pad) + pad;
  const expectedH = head + rows.length * (cellH * scale + pad + 26) + pad;
  if (d.w !== expectedW || d.h !== expectedH) throw Error(rel + ' dimensions ' + d.w + 'x' + d.h + ' != ' + expectedW + 'x' + expectedH);
  const data = d.out;
  let checked = 0;
  for (let ri = 0; ri < rows.length; ri++) {
    const row = rows[ri];
    const y0 = head + ri * (cellH * scale + pad + 26);
    for (let pi = 0; pi < 8; pi++) {
      if (annotated && !(pi === 1 || pi === 2)) continue;
      const panel = row.panels[pi];
      const px = labelW + pi * (cellW * scale + pad), py = y0 + 26;
      for (let y = 0; y < row.h; y++) {
        for (let x = 0; x < row.w; x++) {
          const p = (y * row.w + x) * 4;
          const sx0 = px + x * scale, sy0 = py + y * scale;
          if (panel[p + 3] > 0) {
            const r = panel[p], g = panel[p + 1], b = panel[p + 2];
            for (let dy = 0; dy < scale; dy++) {
              for (let dx = 0; dx < scale; dx++) {
                const si = ((sy0 + dy) * expectedW + sx0 + dx) * 4;
                if (data[si] !== r || data[si + 1] !== g || data[si + 2] !== b || data[si + 3] !== 255) {
                  throw Error(rel + ' 4x pixel mismatch row ' + ri + ' panel ' + pi + ' at ' + x + ',' + y);
                }
              }
            }
            checked++;
          } else {
            const onPanelBorder = (sx, sy) => sx === px || sx === px + row.w * scale - 1 || sy === py || sy === py + row.h * scale - 1;
            for (let dy = 0; dy < scale; dy++) {
              for (let dx = 0; dx < scale; dx++) {
                const sx = sx0 + dx, sy = sy0 + dy, c = checkerAt(sx, sy);
                const si = (sy * expectedW + sx) * 4;
                const isBorder = onPanelBorder(sx, sy) && data[si] === 59 && data[si + 1] === 75 && data[si + 2] === 92 && data[si + 3] === 255;
                if (!isBorder && (data[si] !== c[0] || data[si + 1] !== c[1] || data[si + 2] !== c[2] || data[si + 3] !== 255)) {
                  throw Error(rel + ' checker mismatch at ' + sx + ',' + sy);
                }
              }
            }
          }
        }
      }
    }
    if (annotated) {
      const px = labelW, py = y0 + 26;
      const pin = row.pins && row.pins[0];
      if (pin) {
        const hex = parseInt((pin.color || '#e6b4ff').slice(1), 16);
        const pr = hex >> 16, pg = (hex >> 8) & 255, pb = hex & 255;
        const cx = Math.round(px + pin.x * scale), cy = Math.round(py + pin.y * scale);
        let found = false;
        for (let dy = -7; dy <= 7 && !found; dy++) {
          for (let dx = -7; dx <= 7; dx++) {
            const X = cx + dx, Y = cy + dy;
            if (X < 0 || Y < 0 || X >= expectedW || Y >= expectedH) continue;
            const si = (Y * expectedW + X) * 4;
            if (data[si] === pr && data[si + 1] === pg && data[si + 2] === pb) { found = true; break; }
          }
        }
        if (!found) throw Error(rel + ' annotated pin marker missing');
      }
      const bpx = labelW + 3 * (cellW * scale + pad), bpy = py + row.bbox.maxY * scale;
      let yellow = false;
      for (let dx = 0; dx < row.w * scale && !yellow; dx++) {
        for (let dy = -2; dy <= 2; dy++) {
          const X = bpx + dx, Y = bpy + dy;
          if (X < 0 || Y < 0 || X >= expectedW || Y >= expectedH) continue;
          const si = (Y * expectedW + X) * 4;
          if (data[si] > 200 && data[si + 1] > 150 && data[si + 2] < 120) { yellow = true; break; }
        }
      }
      if (!yellow) throw Error(rel + ' annotated baseline marker missing');
    }
  }
  return { w: d.w, h: d.h, checkedPixels: checked };
}
function verifyGif(rel, expectedW, expectedH) {
  if (!fs.existsSync(path.join(ROOT, rel))) throw Error('missing artifact ' + rel);
  const bytes = readBytes(rel);
  if (bytes.length < 13 || String.fromCharCode(bytes[0], bytes[1], bytes[2], bytes[3], bytes[4], bytes[5]) !== 'GIF89a') throw Error(rel + ' is not GIF89a');
  const w = bytes[6] | (bytes[7] << 8), h = bytes[8] | (bytes[9] << 8);
  if (w !== expectedW || h !== expectedH) throw Error(rel + ' dimensions ' + w + 'x' + h + ' != ' + expectedW + 'x' + expectedH);
  let p = 13;
  const packed = bytes[10];
  if (packed & 0x80) p += 3 * (1 << ((packed & 7) + 1));
  let frames = 0;
  const delays = [];
  while (p < bytes.length) {
    const b = bytes[p++];
    if (b === 0x3B) break;
    if (b === 0x21) {
      const label = bytes[p++];
      if (label === 0xF9) {
        const size = bytes[p++];
        const delay = bytes[p + 1] | (bytes[p + 2] << 8);
        delays.push(delay * 10);
        p += size;
        if (bytes[p] === 0) p++;
      } else {
        while (true) {
          const n = bytes[p++];
          if (!n) break;
          p += n;
        }
      }
    } else if (b === 0x2C) {
      frames++;
      const packedImg = bytes[p + 8];
      p += 9;
      if (packedImg & 0x80) p += 3 * (1 << ((packedImg & 7) + 1));
      p++;
      while (true) {
        const n = bytes[p++];
        if (!n) break;
        p += n;
      }
    } else {
      throw Error(rel + ' unexpected GIF block 0x' + b.toString(16));
    }
  }
  if (frames !== 8) throw Error(rel + ' frame count ' + frames + ' != 8');
  if (delays.length !== 8 || delays.some((d) => d !== 140)) throw Error(rel + ' delays ' + delays.join(',') + ' != 140ms');
  return { w, h, frames, delays };
}

let artifactChecks = null;
try {
  const rows = metricSubjectNames.map((name) => {
    const p = subjectPanels[name];
    return Object.assign({ name }, p, { panels: p ? [p.source, p.torso, p.limbs, p.idle, ...p.walk] : null });
  });
  if (rows.some((r) => !r.panels || !r.panels.every(Boolean))) throw Error('contact sheet panels missing');
  const pad = 14, head = 48, labelW = 220, scale = 4;
  const sheet = verifySheet('artifacts/presealed_mls_contact_sheet.png', false, rows, pad, head, labelW, scale);
  const annotated = verifySheet('artifacts/presealed_mls_contact_sheet_annotated.png', true, rows, pad, head, labelW, scale);
  const blank = rows.find((r) => r.name === 'blank_4limb_quadruped');
  const gif = verifyGif('artifacts/presealed_mls_preview.gif', blank.w * 4, blank.h * 4);
  artifactChecks = { contact_sheet: sheet, annotated_contact_sheet: annotated, preview_gif: gif, scale: 4, checker: [CHECK_A, CHECK_B], gif_delay_ms: 140 };
} catch (e) {
  errors.push('artifact: ' + (e.message || e));
}

const metrics = {
  candidate: 'Pre-Sealed Two-Layer Geodesic MLS',
  comparison: ['IMP-3', 'IMP-5'],
  pipeline: 'Rig Lab adapter: buildAutoRig(cleanBg=false), 8-frame strips, level-3 patch',
  table,
  validation: {
    holes: 0,
    novel_rgb: 0,
    blank_frames: 0,
    nonbinary_alpha_pixels: 0,
    transparent_rgb_errors: 0,
    within_strip_repeated_frames: 0,
    corner_alpha_zero: true,
    trapped_neutral_pockets: 0,
    foot_baseline_delta_px_max: 2,
    dark_bridge_smudges: 0,
    eye_outline_contrast: 'positive',
    pin_move_changes_pixels: true,
    restore_is_byte_identical: true,
    anti_smear_area_deviation_max: 0.15,
    torso_bleed_outside_silhouette: 0,
    torso_bleed_outside_cut_region: 0,
    artifact_checks: artifactChecks,
  },
  artifacts: {
    contact_sheet: 'artifacts/presealed_mls_contact_sheet.png',
    annotated_contact_sheet: 'artifacts/presealed_mls_contact_sheet_annotated.png',
    preview_gif: 'artifacts/presealed_mls_preview.gif',
    rig_compare_page: 'artifacts/rig_compare_page.png',
    fixture: 'docs/assets/test/blank_4limb.png',
  },
  generated_by: 'scripts/validate_presealed_mls_gate.mjs',
};
fs.mkdirSync(path.join(ROOT, 'artifacts'), { recursive: true });
fs.writeFileSync(path.join(ROOT, 'artifacts/presealed_mls_metrics.json'), JSON.stringify(metrics, null, 2) + '\n');
console.log(JSON.stringify({
  status: errors.length ? 'FAIL' : 'PASS',
  errors,
  rows: table.length,
  antiSmear: table.filter((r) => r.method === 'Pre-Sealed Two-Layer Geodesic MLS').map((r) => ({
    subject: r.subject,
    holes: r.holes,
    torso_holes: r.torso_holes,
    bleed_outside_silhouette: r.torso_bleed_outside_silhouette,
    bleed_outside_cut_region: r.torso_bleed_outside_cut_region,
    sealed_pixels: r.torso_sealed_pixels,
    area_deviation_max: r.area_deviation_max,
  })),
  artifacts: artifactChecks,
}, null, 2));
if (errors.length) console.error('GATE ERRORS: ' + errors.join(' | '));
if (errors.length) process.exit(1);
