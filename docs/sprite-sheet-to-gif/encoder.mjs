function lzwEncodeGif(indices, minCodeSize) {
  const clearCode = 1 << minCodeSize, eoiCode = clearCode + 1;
  let codeSize = minCodeSize + 1, nextCode = eoiCode + 1, dict = new Map();
  const out = [];
  let bitBuf = 0, bitCount = 0;
  function emit(code) {
    bitBuf |= (code << bitCount);
    bitCount += codeSize;
    while (bitCount >= 8) { out.push(bitBuf & 0xff); bitBuf >>= 8; bitCount -= 8; }
  }
  emit(clearCode);
  if (indices.length === 0) { emit(eoiCode); if (bitCount > 0) out.push(bitBuf & 0xff); return out; }
  let prefix = indices[0];
  for (let i = 1; i < indices.length; i++) {
    const k = indices[i], key = (prefix << 8) | k, hit = dict.get(key);
    if (hit !== undefined) { prefix = hit; }
    else {
      emit(prefix);
      if (nextCode < 4096) {
        dict.set(key, nextCode); nextCode++;
        if (nextCode > (1 << codeSize) && codeSize < 12) codeSize++;
      } else { emit(clearCode); dict.clear(); codeSize = minCodeSize + 1; nextCode = eoiCode + 1; }
      prefix = k;
    }
  }
  emit(prefix); emit(eoiCode);
  if (bitCount > 0) out.push(bitBuf & 0xff);
  return out;
}

// Perceptual Oklab color conversion (Björn Ottosson, 2020)
function rgbToOklab(r, g, b) {
  const sr = r / 255, sg = g / 255, sb = b / 255;
  const lr = sr <= 0.04045 ? sr / 12.92 : Math.pow((sr + 0.055) / 1.055, 2.4);
  const lg = sg <= 0.04045 ? sg / 12.92 : Math.pow((sg + 0.055) / 1.055, 2.4);
  const lb = sb <= 0.04045 ? sb / 12.92 : Math.pow((sb + 0.055) / 1.055, 2.4);
  const l = Math.cbrt(0.4122214708 * lr + 0.5363325363 * lg + 0.0514459929 * lb);
  const m = Math.cbrt(0.2119034982 * lr + 0.6806995451 * lg + 0.1073969566 * lb);
  const s = Math.cbrt(0.0883024619 * lr + 0.2817188376 * lg + 0.6299787005 * lb);
  return [
    0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s,
    1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s,
    0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s,
  ];
}

const BAYER_4X4 = [
  0, 8, 2, 10,
  12, 4, 14, 6,
  3, 11, 1, 9,
  15, 7, 13, 5,
];

function buildGifPalette(framesRgba, transparent) {
  const uniqueMap = new Map(), counts = [];
  for (let f = 0; f < framesRgba.length; f++) {
    const rgba = framesRgba[f];
    for (let p = 0; p < rgba.length; p += 4) {
      if (transparent && rgba[p + 3] < 128) continue;
      const r = rgba[p], g = rgba[p + 1], b = rgba[p + 2], key = (r << 16) | (g << 8) | b;
      const idx = uniqueMap.get(key);
      if (idx === undefined) {
        const lab = rgbToOklab(r, g, b);
        uniqueMap.set(key, counts.length);
        counts.push([r, g, b, 1, lab[0], lab[1], lab[2]]);
      } else {
        counts[idx][3]++;
      }
    }
  }
  const palette = [[0, 0, 0]];
  if (counts.length <= 255) {
    for (let i = 0; i < counts.length; i++) palette.push([counts[i][0], counts[i][1], counts[i][2]]);
    return palette;
  }
  // Perceptual Oklab Median-Cut Quantization
  const boxes = [counts];
  while (boxes.length < 255) {
    let splitIdx = -1, bestRange = -1, splitChan = 4;
    for (let i = 0; i < boxes.length; i++) {
      const box = boxes[i];
      if (box.length < 2) continue;
      let minL = 2, maxL = -2, minA = 2, maxA = -2, minB = 2, maxB = -2;
      for (let j = 0; j < box.length; j++) {
        const c = box[j];
        if (c[4] < minL) minL = c[4]; if (c[4] > maxL) maxL = c[4];
        if (c[5] < minA) minA = c[5]; if (c[5] > maxA) maxA = c[5];
        if (c[6] < minB) minB = c[6]; if (c[6] > maxB) maxB = c[6];
      }
      const rL = (maxL - minL) * 1.15, rA = maxA - minA, rB = maxB - minB;
      const m = Math.max(rL, rA, rB);
      if (m > bestRange) { bestRange = m; splitIdx = i; splitChan = m === rL ? 4 : (m === rA ? 5 : 6); }
    }
    if (splitIdx === -1 || bestRange <= 1e-5) break;
    const box = boxes.splice(splitIdx, 1)[0];
    box.sort((a, b) => a[splitChan] - b[splitChan]);
    const mid = box.length >> 1;
    boxes.push(box.slice(0, mid), box.slice(mid));
  }
  for (let i = 0; i < boxes.length; i++) {
    const box = boxes[i];
    let sr = 0, sg = 0, sb = 0, sw = 0;
    for (let j = 0; j < box.length; j++) { const wt = box[j][3]; sr += box[j][0] * wt; sg += box[j][1] * wt; sb += box[j][2] * wt; sw += wt; }
    if (sw > 0) palette.push([Math.round(sr / sw), Math.round(sg / sw), Math.round(sb / sw)]);
  }
  return palette;
}

function encodeGif89a(framesRgba, w, h, delayCs, transparent, opts) {
  const useDither = Boolean(opts && opts.dither);
  const useDirtyRect = !(opts && opts.optimize === false);
  const palette = buildGifPalette(framesRgba, transparent);
  const palLab = palette.map((c) => rgbToOklab(c[0], c[1], c[2]));
  const lookup = new Map();
  for (let i = 1; i < palette.length; i++) {
    const c = palette[i];
    lookup.set((c[0] << 16) | (c[1] << 8) | c[2], i);
  }
  const nearestColor = (r, g, b) => {
    const key = (r << 16) | (g << 8) | b;
    let ci = lookup.get(key);
    if (ci !== undefined) return ci;
    const lab = rgbToOklab(r, g, b);
    let best = 1, bestD = 1e9;
    for (let j = 1; j < palLab.length; j++) {
      const dL = lab[0] - palLab[j][0], dA = lab[1] - palLab[j][1], dB = lab[2] - palLab[j][2];
      const d = dL * dL + dA * dA + dB * dB;
      if (d < bestD) { bestD = d; best = j; }
    }
    lookup.set(key, best);
    return best;
  };

  const indexedFrames = [];
  for (let f = 0; f < framesRgba.length; f++) {
    const rgba = framesRgba[f], idxBuf = new Uint8Array(w * h);
    for (let y = 0; y < h; y++) {
      for (let x = 0; x < w; x++) {
        const p = y * w + x;
        if (transparent && rgba[p * 4 + 3] < 128) { idxBuf[p] = 0; continue; }
        let r = rgba[p * 4], g = rgba[p * 4 + 1], b = rgba[p * 4 + 2];
        if (useDither && palette.length > 16) {
          const thr = (BAYER_4X4[(y & 3) * 4 + (x & 3)] / 16 - 0.5) * 14;
          r = Math.max(0, Math.min(255, Math.round(r + thr)));
          g = Math.max(0, Math.min(255, Math.round(g + thr)));
          b = Math.max(0, Math.min(255, Math.round(b + thr)));
        }
        idxBuf[p] = nearestColor(r, g, b);
      }
    }
    indexedFrames.push(idxBuf);
  }

  const bytes = [];
  const pushStr = (s) => { for (let i = 0; i < s.length; i++) bytes.push(s.charCodeAt(i)); };
  const pushU16 = (v) => { bytes.push(v & 0xff, (v >> 8) & 0xff); };
  pushStr("GIF89a"); pushU16(w); pushU16(h);
  bytes.push(0xF7, 0x00, 0x00);
  for (let i = 0; i < 256; i++) { const c = palette[i] || [0, 0, 0]; bytes.push(c[0], c[1], c[2]); }
  bytes.push(0x21, 0xFF, 0x0B); pushStr("NETSCAPE2.0"); bytes.push(0x03, 0x01, 0x00, 0x00, 0x00);

  for (let f = 0; f < indexedFrames.length; f++) {
    const cur = indexedFrames[f];
    let rx = 0, ry = 0, rw = w, rh = h;
    let frameData = cur;
    let gceFlags = transparent ? 0x09 : 0x04;

    if (useDirtyRect && !transparent && f > 0) {
      // Opaque-BG Dirty-Rect + Transparency Delta Optimization (disposal=Do Not Dispose, 0x05)
      const prev = indexedFrames[f - 1];
      let minX = w, minY = h, maxX = -1, maxY = -1;
      for (let y = 0; y < h; y++) {
        for (let x = 0; x < w; x++) {
          const p = y * w + x;
          if (cur[p] !== prev[p]) {
            if (x < minX) minX = x; if (x > maxX) maxX = x;
            if (y < minY) minY = y; if (y > maxY) maxY = y;
          }
        }
      }
      if (maxX >= minX) {
        rx = minX; ry = minY; rw = maxX - minX + 1; rh = maxY - minY + 1;
        frameData = new Uint8Array(rw * rh);
        for (let y = 0; y < rh; y++) {
          for (let x = 0; x < rw; x++) {
            const sp = (ry + y) * w + (rx + x);
            frameData[y * rw + x] = cur[sp] === prev[sp] ? 0 : cur[sp];
          }
        }
        gceFlags = 0x05; // disposal=1 (keep), transparent=1 (index 0 skips unchanged pixels)
      } else {
        rx = 0; ry = 0; rw = 1; rh = 1;
        frameData = new Uint8Array([0]);
        gceFlags = 0x05;
      }
    } else if (useDirtyRect && transparent) {
      // Transparent-BG tight bounding-box crop (disposal=2 restore to background, 0x09)
      let minX = w, minY = h, maxX = -1, maxY = -1;
      for (let y = 0; y < h; y++) {
        for (let x = 0; x < w; x++) {
          if (cur[y * w + x] !== 0) {
            if (x < minX) minX = x; if (x > maxX) maxX = x;
            if (y < minY) minY = y; if (y > maxY) maxY = y;
          }
        }
      }
      if (maxX >= minX) {
        rx = minX; ry = minY; rw = maxX - minX + 1; rh = maxY - minY + 1;
        frameData = new Uint8Array(rw * rh);
        for (let y = 0; y < rh; y++) {
          frameData.set(cur.subarray((ry + y) * w + rx, (ry + y) * w + rx + rw), y * rw);
        }
      }
    }

    bytes.push(0x21, 0xF9, 0x04, gceFlags);
    pushU16(delayCs); bytes.push(0x00, 0x00, 0x2C);
    pushU16(rx); pushU16(ry); pushU16(rw); pushU16(rh); bytes.push(0x00, 8);
    const lzw = lzwEncodeGif(frameData, 8);
    for (let i = 0; i < lzw.length; i += 255) {
      const len = Math.min(255, lzw.length - i);
      bytes.push(len);
      for (let j = 0; j < len; j++) bytes.push(lzw[i + j]);
    }
    bytes.push(0x00);
  }
  bytes.push(0x3B);
  return new Uint8Array(bytes);
}
export { encodeGif89a };
