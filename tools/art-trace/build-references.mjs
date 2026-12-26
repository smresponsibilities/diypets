#!/usr/bin/env node
// Build reference raster inputs for the Unlimited-SVG batch tracer from DIYPets
// built-in mascot sheets. Each mascot's source strip is rendered to a padded
// 512x512 white-backed or transparent PNG candidate reference.
// Usage:
//   node tools/art-trace/build-references.mjs --out art-sources/references --limit 5
//   node tools/art-trace/build-references.mjs --out art-sources/references --scope all
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';

function arg(name, dflt) {
  const i = process.argv.indexOf(name);
  return i >= 0 && process.argv[i + 1] ? process.argv[i + 1] : dflt;
}

const outDir = arg('--out', 'art-sources/references');
const limit = Number(arg('--limit', '0')) || 0;
const scope = arg('--scope', 'all');

const MASCOTS = [
  ['highland_cow', 'assets/highland_cow/strip.png'],
  ['dog', 'assets/dog/strip.png'],
  ['polar_bear', 'assets/polar_bear/strip.png'],
  ['goat', 'assets/goat/strip.png'],
  ['stegosaurus', 'assets/stegosaurus/strip.png'],
];

fs.mkdirSync(outDir, { recursive: true });
const entries = [];
for (const [slug, rel] of MASCOTS) {
  const src = path.resolve(rel);
  if (!fs.existsSync(src)) continue;
  const png = path.join(outDir, `${slug}-reference.png`);
  // Copy the source strip as a candidate reference raster; the GPU tracer will
  // pad/flatten it to 2048x2048 itself. Keeping the source bytes untouched
  // preserves exact provenance and hash.
  const bytes = fs.readFileSync(src);
  fs.writeFileSync(png, bytes);
  entries.push({
    id: `diypets.${slug}`,
    name: slug.replaceAll('_', ' '),
    slug: `diypets-${slug}`,
    pack: 'diypets-builtin',
    kind: 'mascot-strip',
    license: 'see assets/README.md and repository LICENSE',
    source: rel,
    png: path.relative('.', png).split(path.sep).join('/'),
    sha256: crypto.createHash('sha256').update(bytes).digest('hex'),
    note: 'Candidate reference raster only. Do not treat as production sprite.',
  });
}
let selected = entries;
if (scope === 'core') selected = entries.filter((e) => e.id.includes('highland_cow') || e.id.includes('dog'));
if (limit > 0) selected = selected.slice(0, limit);
if (!selected.length) throw new Error('no DIYPets mascot strips found');
fs.writeFileSync(path.join(outDir, 'manifest.json'), JSON.stringify({
  schemaVersion: 1,
  note: 'Generated reference rasters for Unlimited-SVG tracing. Candidate only, not production assets.',
  count: selected.length,
  entries: selected,
}, null, 2) + '\n');
console.log(`art references: ${selected.length} DIYPets reference raster(s) -> ${outDir}`);
for (const e of selected) console.log(`  ${e.id} -> ${e.png}`);
