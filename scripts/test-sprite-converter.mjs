import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync,writeFileSync} from 'node:fs';
import {splitGrid} from '../docs/sprite-sheet-to-gif/grid.mjs';
import {encodeGif89a} from '../docs/sprite-sheet-to-gif/encoder.mjs';
test('encoder stays identical to the existing mascot engine',()=>{const source=readFileSync(new URL('../docs/gif_maker.js',import.meta.url),'utf8');const actual=readFileSync(new URL('../docs/sprite-sheet-to-gif/encoder.mjs',import.meta.url),'utf8');assert.equal(actual,source.slice(source.indexOf('function lzwEncodeGif('),source.indexOf('// Pure-JS 24-bit APNG Assembler')).trim()+'\nexport { encodeGif89a };\n')});
test('regular grid, row order, input bounds',()=>{assert.deepEqual(splitGrid(128,64,4,2,2,5),{w:32,h:32,frames:[{x:32,y:0},{x:64,y:0},{x:96,y:0},{x:0,y:32}]});for(const args of [[127,64,4,2,1,8],[128,64,4,2,0,8],[128,64,4,2,1,9],[4096,4096,1,1,1,1]])assert.throws(()=>splitGrid(...args))});
test('encode two transparent frames',()=>{const bytes=encodeGif89a([new Uint8Array([255,0,0,255,0,0,0,0]),new Uint8Array([0,0,0,0,0,255,0,255])],2,1,10,true,{optimize:false});assert.equal(Buffer.from(bytes.slice(0,6)).toString(),'GIF89a');assert.equal(bytes.at(-1),59);if(process.env.GIF_TEST_PATH)writeFileSync(process.env.GIF_TEST_PATH,bytes)});
