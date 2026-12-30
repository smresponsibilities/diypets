import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';

const manifest = JSON.parse(await readFile('packs/pilot-3d/manifest.json', 'utf8'));
const expectedCount = 10;
const ids = new Set();
const sourceRef = manifest.source_commit;

assert.equal(manifest.schema_version, 1, 'unsupported manifest schema');
assert.equal(manifest.pack_id, 'pilot-3d');
assert.equal(manifest.license, 'CC0-1.0');
assert.equal(manifest.assets.length, expectedCount, `expected exactly ${expectedCount} pilot assets`);
assert.equal(manifest.render.engine, 'CYCLES');
assert.equal(manifest.render.device, 'CPU');
assert.equal(manifest.render.views, 8);
assert.match(sourceRef, /^[0-9a-f]{40}$/);
assert.match(manifest.license_proof_url, new RegExp(sourceRef));

for (const asset of manifest.assets) {
  assert.match(asset.id, /^[a-z0-9]+(?:-[a-z0-9]+)*$/, `invalid id: ${asset.id}`);
  assert.ok(!ids.has(asset.id), `duplicate asset id: ${asset.id}`);
  ids.add(asset.id);
  assert.ok(asset.name && asset.archetype && asset.source_pack && asset.source_page, `${asset.id}: missing catalog metadata`);
  assert.equal(asset.license, 'CC0-1.0');
  assert.equal(asset.license_proof_url, manifest.license_proof_url, `${asset.id}: license proof URL mismatch`);
  assert.match(asset.sha256, /^[a-f0-9]{64}$/, `${asset.id}: invalid SHA-256`);
  assert.match(asset.source_url, new RegExp(`/${sourceRef}/public/glb/${asset.source_file.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}$`), `${asset.id}: source URL is not pinned to its declared model file`);
  assert.match(asset.source_page, /^https:\/\/quaternius\.com\/packs\/[a-z0-9]+\.html$/);
}

console.log(`Pack manifest valid: ${manifest.assets.length} pinned CC0-1.0 models; ${manifest.render.views} views per model.`);
