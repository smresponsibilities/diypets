import { gzipSync } from 'node:zlib';
import { readFile } from 'node:fs/promises';

const limitBytes = 450 * 1024;
const file = process.argv[2] ?? 'packs/pilot-3d/manifest.json';
const manifestBytes = await readFile(file);
const compressedBytes = gzipSync(manifestBytes, { level: 9 }).byteLength;

if (compressedBytes > limitBytes) {
  throw new Error(`Pilot catalog gzip size ${compressedBytes} exceeds the ${limitBytes}-byte boot budget.`);
}

console.log(`${file} gzip: ${compressedBytes} / ${limitBytes} bytes. Rendered sprites remain lazy-loaded outside the boot catalog.`);
