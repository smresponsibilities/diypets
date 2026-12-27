import assert from 'node:assert/strict';
import { mkdir, readFile, stat, writeFile } from 'node:fs/promises';
import path from 'node:path';
import { gzipSync } from 'node:zlib';

const root = process.cwd();
const source = JSON.parse(await readFile(path.join(root, 'packs/pilot-3d/manifest.json'), 'utf8'));
const renderRoot = path.resolve(process.argv[2] ?? 'target/asset-factory/renders');
const outputRoot = path.resolve(process.argv[3] ?? 'target/asset-factory/pilot-3d');
const directions = Array.from({ length: source.render.views }, (_, index) => `view-${String(index).padStart(2, '0')}.png`);
const limitBytes = 450 * 1024;
const escapeXml = (value) => String(value).replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;').replaceAll('"', '&quot;');

await mkdir(outputRoot, { recursive: true });
const boot = {
  schema_version: 1,
  pack_id: source.pack_id,
  title: source.title,
  lazy: true,
  assets: source.assets.map(({ id, name, archetype }) => ({ id, name, archetype, manifest: `${id}/manifest.json` })),
};
const bootBytes = Buffer.from(`${JSON.stringify(boot, null, 2)}\n`);
const gzipBytes = gzipSync(bootBytes, { level: 9 }).byteLength;
assert.ok(gzipBytes <= limitBytes, `gzip boot index is ${gzipBytes} bytes, over ${limitBytes}`);
await writeFile(path.join(outputRoot, 'boot-manifest.json'), bootBytes);

for (const asset of source.assets) {
  const frameEntries = [];
  const assetRenderDir = path.join(renderRoot, asset.id);
  for (const file of directions) {
    const sourcePath = path.join(assetRenderDir, file);
    const bytes = await readFile(sourcePath);
    assert.deepEqual(bytes.subarray(0, 8), Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]), `${asset.id}/${file} is not PNG`);
    frameEntries.push({ direction: file.slice(5, 7), url: file, bytes: (await stat(sourcePath)).size });
  }
  const objectDir = path.join(outputRoot, asset.id);
  await mkdir(objectDir, { recursive: true });
  for (const file of directions) {
    await writeFile(path.join(objectDir, file), await readFile(path.join(assetRenderDir, file)));
  }
  const objectManifest = {
    schema_version: 1,
    id: asset.id,
    name: asset.name,
    archetype: asset.archetype,
    license: 'CC0-1.0',
    attribution: 'Quaternius',
    source_url: asset.source_url,
    source_page: asset.source_page,
    license_proof_url: asset.license_proof_url,
    source_sha256: asset.sha256,
    frames: frameEntries,
  };
  await writeFile(path.join(objectDir, 'manifest.json'), `${JSON.stringify(objectManifest, null, 2)}\n`);
}

const cellWidth = source.render.resolution;
const rowHeight = cellWidth + 28;
const width = cellWidth * source.render.views;
const height = rowHeight * source.assets.length;
const rows = source.assets.map((asset, row) => {
  const label = `<text x="8" y="${row * rowHeight + 20}" font-family="sans-serif" font-size="16" fill="#263238">${escapeXml(asset.name)} · ${escapeXml(asset.archetype)}</text>`;
  const images = directions.map((file, column) => {
    const x = column * cellWidth;
    const y = row * rowHeight + 24;
    return `<image x="${x}" y="${y}" width="${cellWidth}" height="${cellWidth}" href="${escapeXml(asset.id)}/${file}"/>`;
  }).join('\n');
  return `${label}\n${images}`;
});
const montage = `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}"><rect width="100%" height="100%" fill="#edf2f3"/>\n${rows.join('\n')}\n</svg>\n`;
await writeFile(path.join(outputRoot, 'montage.svg'), montage);
await writeFile(path.join(outputRoot, 'source-manifest.json'), `${JSON.stringify(source, null, 2)}\n`);
console.log(`Compiled ${source.assets.length} lazy assets; boot catalog gzip ${gzipBytes}/${limitBytes} bytes; montage ${path.join(outputRoot, 'montage.svg')}.`);
