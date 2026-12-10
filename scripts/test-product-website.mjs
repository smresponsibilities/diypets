import { chromium, firefox, webkit } from 'playwright';
import assert from 'node:assert/strict';
import { mkdir, readFile } from 'node:fs/promises';
import { join } from 'node:path';

const base = process.env.DIYPETS_SITE_URL || 'http://127.0.0.1:8765/';
const output = 'website-evidence';
await mkdir(output, { recursive: true });
const engines = { chromium, firefox, webkit };
const engine = process.env.BROWSER || 'chromium';
const browser = await engines[engine].launch();
async function open(options = {}) {
  const page = await browser.newPage(options);
  const errors = [], missing = [];
  page.on('pageerror', e => errors.push(e.message));
  page.on('response', res => {
    if (res.url().startsWith(base) && res.status() >= 400) missing.push(res.url() + ' ' + res.status());
  });
  // Keep the page tests deterministic. The release asset check runs separately.
  await page.route('https://api.github.com/repos/smresponsibilities/diypets/releases/latest', route =>
    route.fulfill({ json: { tag_name: 'v0.4.3' } }));
  await page.goto(base, { waitUntil: 'load' });
  return { page, errors, missing };
}
try {
  for (const [width,height] of [[320,720],[390,844],[430,932],[768,1024],[1440,900],[1920,1080]]) {
    const {page,errors,missing} = await open({viewport:{width,height},hasTouch:width<500,reducedMotion:'reduce'});
    try {
      await page.waitForFunction(() => document.querySelectorAll('#roster-grid .pet-entry').length === 5);
      if(width<=780){
        const quick=page.locator('.mobile-quick-actions a[href="#install"]');
        assert.ok(await quick.isVisible(),'mobile download action hidden');
        const rect=await quick.boundingBox();
        assert.ok(rect&&rect.y>=0&&rect.y+rect.height<=height,'mobile download action below fold');
        assert.ok(await page.evaluate(()=>Number(getComputedStyle(document.querySelector('.printed-project')).zIndex)>Number(getComputedStyle(document.querySelector('#pet-stage')).zIndex)),'pets can overlap the mobile hero');
      }
      await page.screenshot({path:join(output,engine+'-'+width+'-hero.png')});
      assert.equal(await page.locator('link[rel=canonical]').getAttribute('href'),'https://shivammahajan.com/diypets/');
      assert.equal(await page.locator('.paper-links a[href="#install"]').count(),1);
      await page.locator(width<=780?'.mobile-quick-actions a[href="#install"]':'.paper-links a[href="#install"]').click();
      await page.waitForFunction(()=>{const section=document.querySelector('#install').getBoundingClientRect();const downloads=document.querySelector('#install .install-downloads').getBoundingClientRect();return section.top<innerHeight && section.bottom>0 && downloads.top<innerHeight && downloads.bottom>0;});
      assert.ok(await page.locator('#install .install-downloads').isVisible(),'download controls not rendered');
      assert.equal(new URL(page.url()).hash,'#install');
      assert.ok(await page.locator('#install .install-downloads').isVisible());
      await page.screenshot({path:join(output,engine+'-'+width+'-install.png')});
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth <= innerWidth+1),'horizontal overflow at '+width);
      assert.deepEqual(errors,[]);
      assert.deepEqual(missing,[]);
    } finally { await page.close(); }
  }
  const {page,errors,missing}=await open({viewport:{width:1440,height:900},acceptDownloads:true});
  try {
    await page.waitForFunction(()=>document.querySelectorAll('#roster-grid .pet-entry').length===5);
    await page.locator('#roster-grid .pbtn.add').first().click();
    assert.match(await page.locator('#herd-count').textContent(),/4 \/ 8/);
    await page.locator('#follow-btn').click();
    assert.match(await page.locator('#follow-btn').textContent(),/ON/);
    await page.locator('#climb-btn').click();
    assert.match(await page.locator('#climb-btn').textContent(),/OFF/);
    await page.getByRole('button',{name:'DROP BALL',exact:true}).click();
    await page.getByRole('button',{name:'HEADPAT ALL',exact:true}).click();
    await page.locator('#bubble-input').fill('CI test');
    await page.locator('#bubble-input').press('Enter');
    await page.getByRole('button',{name:'RESET',exact:true}).click();
    assert.match(await page.locator('#herd-count').textContent(),/3 \/ 8/);
    for (const tab of await page.locator('#install .itab').all()) {
      await tab.click();
      assert.equal(await tab.getAttribute('aria-pressed'),'true');
      assert.ok((await page.locator('#install-code').textContent()).trim());
    }
    await page.locator('#gif-pet-select').selectOption('dog');
    await page.locator('#gif-size-select').selectOption('64');
    await page.waitForFunction(()=>typeof exportMascotGif==='function' && document.querySelector('#gif-preview-canvas').getContext('2d').getImageData(0,0,192,192).data.some((v,i)=>i%4===3 && v>0));
    for (const [name,signature] of [['EXPORT .GIF','GIF89a'],['EXPORT .APNG','89504e470d0a1a0a'],['EXPORT SHEET (.PNG)','89504e470d0a1a0a'],['EXPORT .XML PACK','xml']]) {
      const pending=page.waitForEvent('download',{timeout:90000});
      await page.getByRole('button',{name,exact:true}).click();
      const download=await pending;
      const bytes=await readFile(await download.path());
      assert.ok(bytes.length>32,name);
      if(signature==='GIF89a') assert.equal(bytes.subarray(0,6).toString(),signature);
      else if(signature==='xml') assert.match(bytes.toString(),/<[a-zA-Z]/);
      else assert.equal(bytes.subarray(0,8).toString('hex'),signature);
      if(name==='EXPORT .APNG') assert.ok(bytes.includes(Buffer.from('acTL')),'missing APNG animation chunk');
    }
    await page.locator('#gif-maker').scrollIntoViewIfNeeded();
    await page.screenshot({path:join(output,engine+'-editor.png')});
    assert.deepEqual(errors,[]);
    assert.deepEqual(missing,[]);
  } finally {await page.close();}
  const overlay=await browser.newPage();
  try {
    await overlay.goto(base+'?overlay=1&pets=highland_cow,goat');
    assert.equal(await overlay.locator('html').getAttribute('data-overlay'),'1');
    assert.equal(await overlay.locator('main').isVisible(),false);
    assert.ok(await overlay.locator('#pet-stage').isVisible());
    await overlay.screenshot({path:join(output,engine+'-overlay.png')});
  } finally {await overlay.close();}
  const noJS=await browser.newPage({javaScriptEnabled:false,viewport:{width:390,height:844}});
  try {
    await noJS.goto(base);
    await noJS.locator('.paper-links a[href="#install"]').click();
    assert.ok(await noJS.locator('#install .install-downloads').isVisible());
    assert.ok(await noJS.locator('#install noscript').isVisible());
  } finally {await noJS.close();}
  console.log(engine+': responsive, herd, install, export, overlay and no-JS checks passed');
} finally {await browser.close();}
